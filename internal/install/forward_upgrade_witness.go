package install

import (
	"context"
	"crypto/sha256"
	"encoding/hex"
	"errors"
	"fmt"
	"github.com/vanishs/boxweave/internal/hostshares"
	"io"
	"maps"
	"net/http"
	"os"
	"path/filepath"
	"reflect"
	"regexp"
	"slices"
	"strconv"
	"strings"
	"syscall"
	"time"

	"github.com/lxc/incus/v7/shared/api"
	"github.com/vanishs/boxweave/internal/native"
	"github.com/vanishs/boxweave/internal/state"
	"golang.org/x/sys/unix"

	"github.com/vanishs/boxweave/internal/hostlayout"
)

func forwardLedger(ctx context.Context, p Plan, cold bool, review ForwardUpgradeReview) (state.MaintenanceLedger, string, error) {
	return forwardLedgerVersion(ctx, p, cold, review, review.Source.Build.StateSchema)
}

func forwardLedgerVersion(ctx context.Context, p Plan, cold bool, review ForwardUpgradeReview, version int) (state.MaintenanceLedger, string, error) {
	var zero state.MaintenanceLedger
	s, err := state.OpenForwardSchemaSnapshot(ctx, filepath.Join(p.StateDir, "ledger.sqlite"), version)
	if err != nil {
		return zero, "", err
	}
	defer s.Close()
	if cold && s.Capture != "SQLITE_EXCLUSIVE_COLD_COPY" {
		return zero, "", errors.New("UPGRADE_COLD_LEDGER_REQUIRED")
	}
	l, err := s.ReadScopedMaintenanceLedger(ctx, p.Project)
	// Claims are durable history, not a count of live locks. The exact
	// original states and claim lineage are verified by ForwardUpgradeDigest.
	retainable := forwardRetainableCreate(l, review.RetainedCreateID)
	if review.RetainedUpdateID != "" {
		retainable = review.RetainedCreateID == "" && forwardRetainableUpdate(l, review.RetainedUpdateID)
	}
	if len(review.RetainedLocal) != 0 {
		retainable = forwardLocalReviewValid(review)
	}
	if err != nil || !retainable || l.ForeignRows != 0 ||
		l.OrphanBindings != 0 || l.OrphanFences != 0 || len(l.LegacyPending) != 0 || len(l.LegacyCompactions) != 0 {
		return zero, "", errors.New("UPGRADE_LEDGER_UNSETTLED_OR_SCOPE_UNVERIFIED")
	}
	if len(review.SchemaRoute) != 0 {
		if len(review.SchemaRoute) != 1 || review.RetainedCreateID != "" || review.RetainedUpdateID != "" || len(forwardBlockingOriginals(l)) != len(review.RetainedLocal) {
			return zero, "", errors.New("UPGRADE_SCHEMA_MIGRATION_UNSETTLED_WORK")
		}
		var seals []state.LocalOriginalSeal
		if len(review.RetainedLocal) != 0 {
			actual, observed, e := forwardReadLocalSet(ctx, p, s, l)
			if e != nil {
				return zero, "", e
			}
			for i := range actual {
				actual[i].LedgerSHA256 = observed[i].SHA256
			}
			if !slices.Equal(actual, review.RetainedLocal) {
				return zero, "", errors.New("UPGRADE_LOCAL_ORIGINAL_EVIDENCE_CHANGED_OR_UNVERIFIED")
			}
			seals = observed
		}
		digest, e := s.ForwardMigrationDigest(ctx, review.SchemaRoute[0], version, seals...)
		return l, digest, e
	}
	if review.RetainedCreateID != "" {
		proof, bridge, e := forwardReadAbsentCreate(ctx, p, review.RetainedCreateID)
		if e != nil || proof != review.RetainedCreateSHA {
			return zero, "", errors.New("UPGRADE_RETAINED_CREATE_EVIDENCE_CHANGED_OR_UNVERIFIED")
		}
		digest, e := s.ForwardUpgradeDigestRetainingCreate(ctx, p.Project, bridge, review.RetainedCreateID, proof)
		return l, digest, e
	}
	if review.RetainedUpdateID != "" {
		proof, original, e := forwardReadRetainedUpdate(ctx, p, s, review.RetainedUpdateID)
		if e != nil || proof != review.RetainedUpdateSHA {
			return zero, "", errors.New("UPGRADE_RETAINED_UPDATE_EVIDENCE_CHANGED_OR_UNVERIFIED")
		}
		digest, e := s.ForwardUpgradeDigestRetainingUpdate(ctx, p.Project, review.RetainedUpdateID, original)
		return l, digest, e
	}
	if len(review.RetainedLocal) != 0 {
		actual, seals, e := forwardReadLocalSet(ctx, p, s, l)
		if e != nil || !slices.Equal(actual, review.RetainedLocal) {
			return zero, "", errors.New("UPGRADE_LOCAL_ORIGINAL_EVIDENCE_CHANGED_OR_UNVERIFIED")
		}
		digest, e := s.ForwardUpgradeDigestRetainingLocal(ctx, p.Project, seals)
		return l, digest, e
	}
	digest, err := s.ForwardUpgradeDigest(ctx)
	return l, digest, err
}

// No broad UNKNOWN exception: the existing discard proof supports a single
// protected, acknowledged, plain pre-lifecycle Create. All other originals
// remain blockers, including an in-flight reviewed recovery.
// Keep reviewed releases visible in the complete ledger and native witness;
// this projection selects only work that still blocks replacement.
func forwardBlockingOriginals(l state.MaintenanceLedger) []state.MaintenanceOriginal {
	out := []state.MaintenanceOriginal{}
	for _, o := range l.Originals {
		if o.ReviewedProjectRepairHistory() || (o.State == "UNKNOWN" && o.ClaimProtection == "REVIEWED_RELEASED") {
			continue
		}
		out = append(out, o)
	}
	return out
}
func forwardRetainableCreate(l state.MaintenanceLedger, id string) bool {
	l.Originals = forwardBlockingOriginals(l)
	if id == "" {
		return len(l.Originals) == 0
	}
	if len(l.Originals) != 1 || !scopedLifecycleID.MatchString(id) {
		return false
	}
	o := l.Originals[0]
	return o.ID == id && o.Action == "box_create" && o.State == "UNKNOWN" &&
		o.NativeReceipt && o.Claims > 0 && o.ClaimProtection == "RETAINED"
}

// Classify the native name lookup for the existing absent-only contract.
// A matching present marker is diagnostic evidence, not verified ownership,
// containment, or permission to retain a present instance during upgrade.
func forwardRetainedCreateAbsenceError(inst *api.Instance, err error, original state.ScopedCreateOriginalProof) error {
	if inst == nil && api.StatusErrorCheck(err, http.StatusNotFound) {
		return nil
	}
	if err == nil && inst != nil && inst.Name == original.Intent.Name && inst.Project == original.Intent.Project {
		if inst.Config["user.boxweave.create_operation"] == original.OriginalID {
			return errors.New("UPGRADE_RETAINED_CREATE_NATIVE_PRESENT")
		}
		return errors.New("UPGRADE_RETAINED_CREATE_NATIVE_IDENTITY_UNVERIFIED")
	}
	return errors.New("UPGRADE_RETAINED_CREATE_ABSENCE_UNVERIFIED")
}

// Read-only counterpart of the absent branch of observeDiscardCreate.
// The upgrade coordinator has its own exact source/target identity contract:
// this does not weaken currentProjectRepairScope or authorize a repair.
func forwardReadAbsentCreate(ctx context.Context, p Plan, id string) (string, string, error) {
	block := func() (string, string, error) {
		return "", "", errors.New("UPGRADE_RETAINED_CREATE_ABSENCE_UNVERIFIED")
	}
	if !scopedLifecycleID.MatchString(id) ||
		diagnosticUnitState(diagnosticSystemd(ctx, "incus.service", "LoadState", "ActiveState")) != "ACTIVE" {
		return block()
	}
	r, _, err := nativePeerFreshVerifiedPlan()
	if err != nil || r.Project != p.Project || nativePeerFreshQuarantineReceipt(r) != nil {
		return block()
	}
	if _, err = nativePeerFreshGuardCurrent(ctx, r.Project, r.Bridge); err != nil {
		return block()
	}
	path, err := scopedLifecyclePath(id)
	if err != nil {
		return block()
	}
	if _, err = os.Lstat(path); !errors.Is(err, os.ErrNotExist) {
		return block()
	}
	for _, stage := range []string{"intent", "delete-dispatch", "delete-native", "verified"} {
		if _, err = os.Lstat(discardJournalPath(id, stage)); !errors.Is(err, os.ErrNotExist) {
			return block()
		}
	}
	db, err := state.OpenNetworkAuditReadOnly(filepath.Join(p.StateDir, "ledger.sqlite"))
	if err != nil {
		return block()
	}
	defer db.Close()
	orig, err := db.ReadRootDiscardCreate(ctx, r.Project, r.Bridge, id, "")
	if err != nil {
		return "", "", errors.New("UPGRADE_RETAINED_CREATE_LEDGER_UNVERIFIED")
	}
	if _, err = native.DecodeRecordedInstanceOptionsV1(orig.Original.Intent.Options); err != nil {
		return "", "", errors.New("UPGRADE_RETAINED_CREATE_INTENT_UNREPRESENTABLE")
	}
	c, err := prepareClient(ctx)
	if err != nil {
		return block()
	}
	c = c.UseProject("default")
	own := c.UseProject(r.Project)
	if nativeScopedRecoveryIdle(ctx, own, orig.Original.NativeID) != nil {
		return block()
	}
	name := orig.Original.Intent.Name
	inst, _, err := own.GetInstance(name)
	if e := forwardRetainedCreateAbsenceError(inst, err, orig.Original); e != nil {
		return "", "", e
	}
	pf, _, nw, err := nativePeerFreshQuarantineRead(ctx, c, r, "")
	if err != nil || nativeScopedLifecycleInventory(ctx, c, db, r, nw, "", "", "") != nil {
		return block()
	}
	pool := pf.Devices["root"]["pool"]
	if pool == "" {
		return block()
	}
	for i := 0; i < 2; i++ {
		inst, _, err = own.GetInstance(name)
		if e := forwardRetainedCreateAbsenceError(inst, err, orig.Original); e != nil {
			return "", "", e
		}
		if _, _, err = own.GetStoragePoolVolume(pool, "container", name); !api.StatusErrorCheck(err, http.StatusNotFound) {
			return block()
		}
		if discardNativeReferences(c, r, orig.Original, "", false) != nil ||
			nativeScopedRecoveryIdle(ctx, own, orig.Original.NativeID) != nil {
			return block()
		}
	}
	last, err := db.ReadRootDiscardCreate(ctx, r.Project, r.Bridge, id, "")
	if err != nil || !reflect.DeepEqual(last, orig) {
		return block()
	}
	if _, err = nativePeerFreshGuardCurrent(ctx, r.Project, r.Bridge); err != nil {
		return block()
	}
	return orig.OriginalSHA256, r.Bridge, nil
}

// ForwardNativeWitness separates persistent scope from runtime continuity.
// The original is never rebased. A different kernel boot epoch may explain
// PID and known runtime-field changes, but never a changed structural digest.
type ForwardNativeWitness struct {
	BootSHA256       string `json:"boot_sha256"`
	StructureSHA256  string `json:"structure_sha256"`
	RuntimeSHA256    string `json:"runtime_sha256"`
	BootPowerMatches bool   `json:"boot_power_matches"`
}

var forwardBootIDPattern = regexp.MustCompile("^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$")

func forwardBootEpoch() (string, error) {
	raw, err := os.ReadFile("/proc/sys/kernel/random/boot_id")
	id := strings.TrimSpace(string(raw))
	if err != nil || !forwardBootIDPattern.MatchString(id) {
		return "", errors.New("UPGRADE_BOOT_EPOCH_UNVERIFIED")
	}
	return diagnosticHash([]byte(id)), nil
}

func (w ForwardNativeWitness) valid() bool {
	return validRetirementReviewSHA(w.BootSHA256) &&
		validRetirementReviewSHA(w.StructureSHA256) && validRetirementReviewSHA(w.RuntimeSHA256)
}

func forwardNativeMatches(before, now ForwardNativeWitness) bool {
	if !before.valid() || !now.valid() || before.StructureSHA256 != now.StructureSHA256 {
		return false
	}
	if before.BootSHA256 == now.BootSHA256 {
		return before == now
	}
	return now.BootPowerMatches
}

func forwardStructuralInstance(v api.Instance) api.Instance {
	v.Config = maps.Clone(v.Config)
	v.ExpandedConfig = maps.Clone(v.ExpandedConfig)
	for _, k := range []string{"volatile.last_state.power", "volatile.eth0.host_name"} {
		delete(v.Config, k)
		delete(v.ExpandedConfig, k)
	}
	v.LastUsedAt = time.Time{}
	v.Status, v.StatusCode = "", 0
	return v
}

func forwardExpectedBootPower(v api.Instance) bool {
	switch v.Config["boot.autostart"] {
	case "true":
		return v.Status == "Running"
	case "false":
		return v.Status == "Stopped"
	default:
		return false
	}
}

// Report only bounded counts and fixed reasons, never native operation metadata
// (which can contain WebSocket credentials, command arguments or environment).
func forwardActiveOperationsError(count int) error {
	if count == 0 {
		return nil
	}
	return fmt.Errorf("UPGRADE_NATIVE_OPERATIONS_ACTIVE: count=%d; inspect incus operation list for the reviewed Project; finish the operation and retry or resume the original", count)
}

func forwardOperationInventoryError(ops []api.Operation) error {
	if len(ops) > 8192 {
		return errors.New("UPGRADE_NATIVE_OPERATION_INVENTORY_UNVERIFIED")
	}
	count := 0
	for _, op := range ops {
		if !op.StatusCode.IsFinal() {
			count++
		}
	}
	return forwardActiveOperationsError(count)
}

// Review is advisory; do not start Incus through socket activation. Use only
// the exact already-verified Project. The fenced native witness remains final.
func forwardReviewNativeOperations(ctx context.Context, p Plan) (*ForwardNativeOperationSummary, error) {
	if diagnosticUnitState(diagnosticSystemd(ctx, "incus.service", "LoadState", "ActiveState")) != "ACTIVE" {
		return nil, errors.New("UPGRADE_NATIVE_OPERATION_INVENTORY_UNVERIFIED")
	}
	c, err := prepareClient(ctx)
	if err != nil {
		return nil, errors.New("UPGRADE_NATIVE_OPERATION_INVENTORY_UNVERIFIED")
	}
	ops, err := c.UseProject(p.Project).GetOperations()
	if err != nil {
		return nil, errors.New("UPGRADE_NATIVE_OPERATION_INVENTORY_UNVERIFIED")
	}
	return forwardNativeOperationSummary(ops, p.Project), forwardOperationInventoryError(ops)
}

func forwardNativeObservationError(n MaintenanceNative, owned int) error {
	if n.Evidence.State != "OBSERVED" || !validRetirementReviewSHA(n.forwardStructureSHA256) {
		return errors.New("UPGRADE_NATIVE_WITNESS_UNVERIFIED")
	}
	if err := forwardActiveOperationsError(n.ActiveOperations); err != nil {
		return err
	}
	if n.Unowned != 0 || len(n.OwnedUnverified) != 0 || len(n.OwnedMatched) != owned {
		return errors.New("UPGRADE_NATIVE_OWNERSHIP_UNVERIFIED")
	}
	if n.invalidUpgradeDevices {
		return errors.New("UPGRADE_DEVICE_ASSIGNMENT_UNVERIFIED: compare bwdev devices with Project grants and expanded devices")
	}
	if n.ProjectConfig != "AFTER" || n.ProfileConfig != "AFTER" ||
		n.BridgeConfig != "RECORDED_PREIMAGE_MATCH" || n.BridgeConsumers != "OWNED_REFERENCES_ONLY" ||
		n.BaseACLConfig != "RECORDED_PREIMAGE_MATCH" {
		return errors.New("UPGRADE_NATIVE_TOPOLOGY_UNVERIFIED")
	}
	if n.BoxACLReferences != "OBSERVED" || n.ForwardReferences != "OBSERVED" {
		return errors.New("UPGRADE_NATIVE_REFERENCES_UNVERIFIED")
	}
	return nil
}

// Independent native read: no guest exec, native write, restart or repair.
// Existing full scoped lifecycle verifier proves exact owner and ACL policy;
// maintenance observation double-reads native topology and Forward references.
func forwardNative(ctx context.Context, p Plan, l state.MaintenanceLedger) (ForwardNativeWitness, error) {
	return forwardNativeObserved(ctx, p, l, false)
}

// The online plan may identify an exact historical default-only preimage.
// Even a fully verified predecessor is a blocker, never an upgrade witness.
func forwardNativeObserved(ctx context.Context, p Plan, l state.MaintenanceLedger, advisePreparation bool) (ForwardNativeWitness, error) {
	return forwardNativeObservedVersion(ctx, p, l, advisePreparation, state.SchemaVersion)
}

func forwardNativeObservedVersion(ctx context.Context, p Plan, l state.MaintenanceLedger, advisePreparation bool, version int) (ForwardNativeWitness, error) {
	return forwardNativeObservedProject(ctx, p, l, advisePreparation, version, nil, "target")
}

type forwardDeviceReviewKey struct{}

func withForwardDeviceReview(ctx context.Context, r ForwardUpgradeReview) context.Context {
	if r.DeviceProjectSHA == "" {
		return ctx
	}
	return context.WithValue(ctx, forwardDeviceReviewKey{}, r.DeviceProjectSHA)
}

func forwardNativeObservedProject(ctx context.Context, p Plan, l state.MaintenanceLedger, advisePreparation bool, version int, evolution *ForwardProjectEvolution, required string) (ForwardNativeWitness, error) {
	return forwardNativeObservedLayout(ctx, p, l, advisePreparation, version, evolution, required, hostlayout.LayoutV2)
}

// This is a read-only path adapter. Layout selection comes from the exact
// original build and phase, never from an arbitrary guest or CLI path.
func forwardNativeObservedLayout(ctx context.Context, p Plan, l state.MaintenanceLedger, advisePreparation bool, version int, evolution *ForwardProjectEvolution, required string, layout int) (ForwardNativeWitness, error) {
	return forwardNativeObservedLayoutWithShares(ctx, p, l, advisePreparation, version, evolution, nil, required, layout)
}

func forwardNativeObservedLayoutWithShares(ctx context.Context, p Plan, l state.MaintenanceLedger, advisePreparation bool, version int, evolution *ForwardProjectEvolution, layoutShares *ForwardLayoutSharesDefault, required string, layout int) (ForwardNativeWitness, error) {
	dir, err := forwardLayoutObservationDir(p, layout)
	if err != nil {
		return ForwardNativeWitness{}, err
	}
	var zero ForwardNativeWitness
	boot, err := forwardBootEpoch()
	if err != nil {
		return zero, err
	}
	incus := diagnosticSystemd(ctx, "incus.service", "LoadState", "ActiveState", "MainPID")
	guard := diagnosticSystemd(ctx, scopedGuardUnitName, "LoadState", "ActiveState", "ActiveEnterTimestampMonotonic")
	if diagnosticUnitState(incus) != "ACTIVE" || diagnosticUnitState(guard) != "ACTIVE" || incus["MainPID"] == "0" ||
		incus["MainPID"] == "" || guard["ActiveEnterTimestampMonotonic"] == "" {
		return zero, errors.New("UPGRADE_NATIVE_OR_GUARD_INACTIVE")
	}
	r, _, err := nativePeerFreshVerifiedPlanAt(dir)
	if err != nil || r.Project != p.Project || nativePeerFreshQuarantineReceiptAt(dir, r) != nil {
		return zero, errors.New("UPGRADE_NATIVE_ROOT_SCOPE_UNVERIFIED")
	}
	migration := lanConversion(ctx)
	if migration != nil {
		migration.acls = make(map[string]lanACLChange)
	}
	if _, _, err = readScopedGuard(ctx, dir, r.Project, r.Bridge, migration == nil); err != nil {
		return zero, errors.New("UPGRADE_NATIVE_GUARD_UNVERIFIED")
	}
	pre, err := scopedForwardPreimageReadAt(dir, r)
	if err != nil {
		return zero, errors.New("UPGRADE_NATIVE_RECORDED_PREIMAGE_UNVERIFIED")
	}
	c, err := prepareClient(ctx)
	if err != nil {
		return zero, errors.New("UPGRADE_NATIVE_CLIENT_UNVERIFIED")
	}
	c = c.UseProject("default")
	afterProject := pre.installedProject()
	historical := false
	var shares hostshares.Continuity
	checkDevices := layoutShares == nil && evolution == nil && migration == nil && layout == hostlayout.LayoutV2 && pre.defaultShares()
	read := nativePeerFreshQuarantineRead
	if expected, _ := ctx.Value(forwardDeviceReviewKey{}).(string); expected != "" {
		pr, tag, e := c.UseProject(p.Project).GetProject(p.Project)
		if e != nil || pr == nil || pr.Name != p.Project || tag == "" {
			return zero, errors.New("UPGRADE_PROJECT_ENDPOINT_UNVERIFIED")
		}
		if !checkDevices || forwardProjectSHA(pr.Writable()) != expected {
			return zero, errors.New("UPGRADE_DEVICE_PROJECT_CHANGED")
		}
		if e := forwardDeviceProject(afterProject, pr.Writable(), r.Bridge); e != nil {
			return zero, e
		}
		if native.DeviceOptIn(pr.Config) {
			read = nativePeerFreshQuarantineReadRuntime
			afterProject = pr.Writable()
		}
	}
	_, observedProject, nw, err := read(ctx, c, r, "")
	if layoutShares == nil && layout == hostlayout.LayoutV2 {
		if observedProject != nil && hostshares.Enabled(observedProject.Config) && !pre.defaultShares() {
			return zero, errors.New("UPGRADE_SHARES_REQUIRE_WITHDRAWAL")
		}
		if pre.defaultShares() && (observedProject == nil || !reflect.DeepEqual(observedProject.Writable(), afterProject)) {
			return zero, errors.New("UPGRADE_SHARES_PROJECT_CHANGED")
		}
		if pre.defaultShares() {
			// The exact default Shares policy is recorded in the fresh
			// preparation or completed historical migration. Do not detach
			// active views or rewrite native devices during Forward.
			var e error
			shares, e = hostshares.ObserveContinuity(forwardShareLineageObserver(ctx, r, version))
			if e != nil {
				return zero, e
			}
		} else if e := hostshares.ViewsEmpty(); e != nil {
			return zero, e
		}
	}
	var projectTarget *api.ProjectPut
	if layoutShares != nil {
		if evolution != nil {
			return zero, errors.New("UPGRADE_SHARES_TRANSITION_INVALID")
		}
		pr, tag, e := c.UseProject(p.Project).GetProject(p.Project)
		if e != nil || pr == nil || pr.Name != p.Project || tag == "" {
			return zero, errors.New("UPGRADE_SHARES_HISTORICAL_PROJECT_UNVERIFIED")
		}
		actual := pr.Writable()
		target, e := layoutSharesDefaultObservation(pre, layoutShares, actual, required, layout)
		if e != nil {
			return zero, e
		}
		pf, _, bridge, e := nativePeerFreshQuarantineReadPolicy(ctx, c, r, "", &actual)
		if e != nil || !reflect.DeepEqual(pf.Writable(), pre.AfterProfile) || !reflect.DeepEqual(bridge.Writable(), pre.Bridge) {
			return zero, errors.New("UPGRADE_SHARES_PROJECT_TOPOLOGY_UNVERIFIED")
		}
		nw, err, afterProject, projectTarget = bridge, nil, actual, &target
	}
	if evolution != nil {
		pr, tag, e := c.UseProject(p.Project).GetProject(p.Project)
		if e != nil || pr == nil || pr.Name != p.Project || tag == "" {
			return zero, errors.New("UPGRADE_PROJECT_ENDPOINT_UNVERIFIED")
		}
		actual := pr.Writable()
		target, _, e := evolution.endpoint(pre, actual, r.Bridge, required)
		if e != nil {
			return zero, e
		}
		pf, _, bridge, e := nativePeerFreshQuarantineReadPolicy(ctx, c, r, "", &actual)
		if e != nil || !reflect.DeepEqual(pf.Writable(), pre.AfterProfile) || !reflect.DeepEqual(bridge.Writable(), pre.Bridge) {
			return zero, errors.New("UPGRADE_PROJECT_TOPOLOGY_UNVERIFIED")
		}
		nw, err, afterProject, projectTarget = bridge, nil, actual, &target
	}
	if err != nil && evolution == nil && layoutShares == nil && advisePreparation && len(forwardBlockingOriginals(l)) == 0 {
		pr, tag, e := c.UseProject(p.Project).GetProject(p.Project)
		if e == nil && pr != nil && tag != "" && historicalProjectDefaultsOnly(pre, pr.Writable(), r.Bridge) {
			actual := pr.Writable()
			pf, _, historicalBridge, e := nativePeerFreshQuarantineReadPolicy(ctx, c, r, "", &actual)
			if e == nil && reflect.DeepEqual(pf.Writable(), pre.AfterProfile) &&
				reflect.DeepEqual(historicalBridge.Writable(), pre.Bridge) {
				nw, err, afterProject, historical = historicalBridge, nil, actual, true
			}
		}
	}
	if err != nil {
		return zero, errors.New("UPGRADE_NATIVE_QUARANTINE_UNVERIFIED")
	}
	db, err := state.OpenForwardNetworkAuditReadOnly(filepath.Join(p.StateDir, "ledger.sqlite"), version)
	if err != nil {
		return zero, errors.New("UPGRADE_NATIVE_NETWORK_LEDGER_UNVERIFIED")
	}
	err = nativeScopedLifecycleInventoryAt(ctx, dir, c, db, r, nw, "", "", "")
	ce := db.Close()
	if err != nil && migration != nil {
		return zero, fmt.Errorf("LAN_MIGRATION_INVENTORY: %w", err)
	}
	if err != nil || ce != nil {
		return zero, errors.New("UPGRADE_NATIVE_LIFECYCLE_INVENTORY_UNVERIFIED")
	}
	i := MaintenanceInstallation{Adapter: "EXACT_RUNNING_OBSERVER_BINARY", Mode: "SCOPED_V2", Preimage: me("OBSERVED", ""),
		bridge: r.Bridge, acl: pre.Quarantine.Name, beforeProject: pre.BeforeProject, afterProject: afterProject,
		beforeProfile: pre.BeforeProfile, afterProfile: pre.AfterProfile, bridgePut: &pre.Bridge}
	i.forwardProjectTarget = projectTarget
	i.checkUpgradeDevices = checkDevices
	q := pre.Quarantine.NetworkACLPut
	i.aclPut = &q
	n := observeMaintenanceNative(ctx, p, i, &l, layout)
	if err := forwardNativeObservationError(n, len(l.Boxes)); err != nil {
		return zero, err
	}
	// Identity continuity for already-running guests, not merely names.
	pids := map[string]int64{}
	for _, b := range l.Boxes {
		s, _, e := c.UseProject(p.Project).GetInstanceState(b.Name)
		if e != nil || s == nil || s.Status != n.OwnedPower[b.UUID] {
			return zero, errors.New("UPGRADE_INSTANCE_STATE_UNVERIFIED")
		}
		pids[b.UUID] = s.Pid
	}
	after, err := forwardBootEpoch()
	if err != nil || boot != after ||
		!reflect.DeepEqual(incus, diagnosticSystemd(ctx, "incus.service", "LoadState", "ActiveState", "MainPID")) ||
		!reflect.DeepEqual(guard, diagnosticSystemd(ctx, scopedGuardUnitName, "LoadState", "ActiveState", "ActiveEnterTimestampMonotonic")) {
		return zero, errors.New("UPGRADE_NATIVE_EPOCH_CHANGED")
	}
	if historical {
		return zero, errors.New("UPGRADE_HISTORICAL_PROJECT_PREPARATION_REQUIRED")
	}
	runtimeSHA := n.Evidence.SHA256
	if projectTarget != nil || migration != nil {
		if !validRetirementReviewSHA(n.forwardRuntimeSHA256) {
			return zero, errors.New("UPGRADE_PROJECT_CONTINUITY_UNVERIFIED")
		}
		runtimeSHA = n.forwardRuntimeSHA256
	}
	structureSHA := n.forwardStructureSHA256
	if layoutShares == nil && layout == hostlayout.LayoutV2 && pre.defaultShares() {
		again, e := hostshares.ObserveContinuity(forwardShareLineageObserver(ctx, r, version))
		if e != nil || again != shares {
			return zero, errors.New("UPGRADE_SHARES_CONTINUITY_CHANGED")
		}
		if shares.Count != 0 {
			structureSHA = nativePrepareStateDigest("forward-shares-structure-v1", structureSHA, shares.StructureSHA256)
			runtimeSHA = nativePrepareStateDigest("forward-shares-runtime-v1", runtimeSHA, shares.RuntimeSHA256)
		}
	}
	return ForwardNativeWitness{BootSHA256: boot, StructureSHA256: structureSHA,
		RuntimeSHA256: nativePrepareStateDigest("forward-native-v2", runtimeSHA, incus["MainPID"],
			guard["ActiveEnterTimestampMonotonic"], pids), BootPowerMatches: n.forwardBootPowerMatches}, nil
}

// Preserve actual private external files, inode identity and root originals.
// SQLite main/WAL are represented by the logical validated snapshot instead;
// shm is transient, and the manifest is separately bound by the receipt.
func forwardFiles(ctx context.Context, p Plan) (string, error) {
	uid, _, err := ServiceIdentity(p)
	if err != nil {
		return "", err
	}
	return forwardFilesAt(ctx, []forwardFileRoot{
		{path: p.StateDir, witnessPath: p.StateDir, uid: uint32(uid), state: true},
		{path: nativePeerFreshJournalDir, witnessPath: nativePeerFreshJournalDir, uid: 0},
	})
}

// A layout transition changes the physical path, not the approved inode
// or the source witness label. Never derive that label from the target
// tree, or compute a new seal after the rename.
type forwardFileRoot struct {
	path, witnessPath string
	uid               uint32
	state             bool
}

func forwardLayoutFileRoots(observed, sealed int, uid uint32) ([]forwardFileRoot, error) {
	paths := func(layout int) (string, string, error) {
		switch layout {
		case hostlayout.LayoutV1:
			return hostlayout.V1StateDir, hostlayout.V1ScopedDir, nil
		case hostlayout.LayoutV2:
			return hostlayout.V2StateDir, hostlayout.V2ScopedDir, nil
		default:
			return "", "", errors.New("UPGRADE_FILESYSTEM_LAYOUT_UNVERIFIED")
		}
	}
	statePath, scopedPath, err := paths(observed)
	if err != nil {
		return nil, err
	}
	stateLabel, scopedLabel, err := paths(sealed)
	if err != nil {
		return nil, err
	}
	return []forwardFileRoot{
		{path: statePath, witnessPath: stateLabel, uid: uid, state: true},
		{path: scopedPath, witnessPath: scopedLabel, uid: 0},
	}, nil
}

func forwardFilesAt(ctx context.Context, roots []forwardFileRoot) (string, error) {
	h := sha256.New()
	for _, root := range roots {
		err := filepath.WalkDir(root.path, func(path string, entry os.DirEntry, e error) error {
			if e != nil {
				return e
			}
			if ctx.Err() != nil {
				return ctx.Err()
			}
			rel, e := filepath.Rel(root.path, path)
			if e != nil {
				return e
			}
			if root.path == nativePeerFreshJournalDir && rel == lanRecordTmpName {
				return lanJournalTmpSeal(ctx, root.path)
			}
			if lanConversion(ctx) != nil && root.path == nativePeerFreshJournalDir && rel == lanRecordName {
				return nil // Independently bound by the migration review.
			}
			if root.state && (rel == "install-manifest.json" || rel == "ledger.sqlite-wal" ||
				rel == "ledger.sqlite-shm" || rel == "ledger.sqlite.serve.lock") {
				return nil
			}
			info, e := entry.Info()
			if e != nil {
				return e
			}
			st, ok := info.Sys().(*syscall.Stat_t)
			if !ok || st.Uid != root.uid || info.Mode()&0077 != 0 ||
				!info.IsDir() && (!info.Mode().IsRegular() || st.Nlink != 1) {
				return errors.New("UPGRADE_EXTERNAL_STATE_UNVERIFIED")
			}
			fmt.Fprintf(h, "%s\x00%s\x00%d/%d/%d/%d/%d\n", root.witnessPath, rel, st.Dev, st.Ino, st.Uid, st.Gid, st.Mode)
			if info.IsDir() || root.state && rel == "ledger.sqlite" {
				return nil
			}
			fd, e := unix.Open(path, unix.O_RDONLY|unix.O_CLOEXEC|unix.O_NOFOLLOW|unix.O_NONBLOCK, 0)
			if e != nil {
				return e
			}
			f := os.NewFile(uintptr(fd), path)
			defer f.Close()
			a, e := f.Stat()
			if e != nil || !os.SameFile(info, a) {
				return errors.New("UPGRADE_EXTERNAL_STATE_CHANGED")
			}
			fmt.Fprintln(h, a.Size())
			if _, e = io.Copy(h, f); e != nil {
				return e
			}
			b, e := f.Stat()
			after, ae := os.Lstat(path)
			if e != nil || ae != nil || !os.SameFile(a, b) || !os.SameFile(a, after) ||
				a.Size() != b.Size() || !a.ModTime().Equal(b.ModTime()) || a.Mode() != b.Mode() {
				return errors.New("UPGRADE_EXTERNAL_STATE_CHANGED")
			}
			fmt.Fprintln(h)
			return nil
		})
		if err != nil {
			return "", err
		}
	}
	return hex.EncodeToString(h.Sum(nil)), nil
}

func forwardHelperIdentity(ctx context.Context, digest string) error {
	p := diagnosticSystemd(ctx, scopedLifecycleUnitName, "LoadState", "ActiveState", "MainPID")
	n, err := strconv.Atoi(p["MainPID"])
	if err != nil || n < 2 || diagnosticUnitState(p) != "ACTIVE" {
		return errors.New("UPGRADE_HELPER_INACTIVE")
	}
	path := filepath.Join("/proc", strconv.Itoa(n))
	st, err := os.Stat(path)
	if err != nil {
		return err
	}
	owner, ok := st.Sys().(*syscall.Stat_t)
	hash, err := sha(filepath.Join(path, "exe"))
	if !ok || owner.Uid != 0 || err != nil || hash != digest {
		return errors.New("UPGRADE_HELPER_IDENTITY_MISMATCH")
	}
	return WaitScopedLifecycleSocketReady(15 * time.Second)
}
