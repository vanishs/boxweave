package install

import (
	"context"
	"errors"
	"fmt"
	"github.com/vanishs/boxweave/internal/hostlayout"
	"os"
	"path/filepath"

	"github.com/blang/semver/v4"
	"github.com/vanishs/boxweave/internal/state"
)

// ForwardBaseline is the first explicitly supported clean-install lineage.
// Keep it unchanged only while the state schema, unit, privileged-helper
// protocol, root policy and persisted receipt formats remain compatible.
// Older RCs (even Schema 8) are not enrolled retrospectively.
const legacyForwardBaseline = "scoped-v2-schema8-forward-v2"

// The evolution foundation establishes a new clean-install compatibility
// lineage independent of the current SQLite schema or filesystem layout.
const ForwardBaseline = "scoped-evolution-v1"
const ForwardStateSchema = state.SchemaVersion

type ForwardUpgradeIdentity struct {
	Build  BuildIdentity `json:"build"`
	SHA256 string        `json:"sha256"`
}

type ForwardUpgradeReview struct {
	DeviceProjectSHA   string                           `json:"device_project_sha256,omitempty"`
	DeviceStructureSHA string                           `json:"device_structure_sha256,omitempty"`
	LANMigration       *nativeLANRecord                 `json:"lan_migration,omitempty"`
	LANSHA256          string                           `json:"lan_sha256,omitempty"`
	LayoutUpgrade      *ForwardLayoutReview             `json:"layout_upgrade,omitempty"`
	ProjectEvolution   *ForwardProjectEvolution         `json:"project_evolution,omitempty"`
	SchemaRoute        []state.ForwardSchemaStep        `json:"schema_route,omitempty"`
	Schema             int                              `json:"schema"`
	Baseline           string                           `json:"baseline"`
	HostSHA256         string                           `json:"host_sha256"`
	Project            string                           `json:"project"`
	Source             ForwardUpgradeIdentity           `json:"source"`
	Target             ForwardUpgradeIdentity           `json:"target"`
	DeliveryUnitSHA256 string                           `json:"delivery_unit_sha256,omitempty"`
	UnitSHA256         string                           `json:"unit_sha256"`
	UnitOverlaySHA256  string                           `json:"unit_overlay_sha256,omitempty"`
	ManifestSHA        string                           `json:"manifest_sha256"`
	Transition         string                           `json:"transition"`
	ReviewSHA256       string                           `json:"review_sha256"`
	Ready              bool                             `json:"ready"`
	Blockers           []string                         `json:"blockers"`
	OwnedBoxes         int                              `json:"owned_boxes"`
	Pending            int                              `json:"pending_originals"`
	PersistentBlockers []state.ForwardPersistentBlocker `json:"persistent_blockers,omitempty"`
	RetainedCreateID   string                           `json:"retained_create_id,omitempty"`
	RetainedCreateSHA  string                           `json:"retained_create_sha256,omitempty"`
	RetainedUpdateID   string                           `json:"retained_update_id,omitempty"`
	RetainedUpdateSHA  string                           `json:"retained_update_sha256,omitempty"`
	RetainedLocal      []ForwardLocalOriginal           `json:"retained_local,omitempty"`

	// Advisory only; omitted for an idle inventory and not part of the approval digest.
	NativeOperations *ForwardNativeOperationSummary `json:"native_operations,omitempty"`
}

// Software direction is independent of any schema/layout direction. The
// higher software endpoint owns maintenance, including same-schema reverse.
func forwardSoftwareDirection(from, to ForwardUpgradeIdentity) (string, error) {
	old, err := semver.Parse(from.Build.Version)
	if err != nil || old.Major != 1 {
		return "", errors.New("UPGRADE_INVALID_SOURCE_VERSION")
	}
	next, err := semver.Parse(to.Build.Version)
	if err != nil || next.Major != 1 {
		return "", errors.New("UPGRADE_INVALID_TARGET_VERSION")
	}
	if from == to {
		return "EXACT_NOOP", nil
	}
	if !next.GT(old) && !next.LT(old) {
		return "", errors.New("UPGRADE_EQUAL_VERSION_DIFFERENT_BUILD")
	}
	if from.SHA256 == to.SHA256 {
		return "", errors.New("UPGRADE_INCONSISTENT_BUILD_IDENTITY")
	}
	if next.LT(old) {
		return "DOWNGRADE", nil
	}
	return "FORWARD", nil
}

func forwardUpgradeTransition(from, to ForwardUpgradeIdentity) (string, error) {
	for _, v := range []ForwardUpgradeIdentity{from, to} {
		if !forwardKnownSchemaLineage(v.Build) ||
			!exactBuildCommit.MatchString(v.Build.Commit) || !validRetirementReviewSHA(v.SHA256) {
			return "", errors.New("UPGRADE_UNSUPPORTED_BASELINE: fresh compatible baseline required")
		}
		if v.Build.FilesystemLayout != hostlayout.LayoutV2 {
			return "", errors.New("UPGRADE_FILESYSTEM_LAYOUT_ROUTE_REQUIRED")
		}
	}
	if _, err := forwardSchemaRouteFor(from, to); err != nil {
		return "", err
	}
	return forwardSoftwareDirection(from, to)
}

func forwardDirectionApproved(transition string, reverse bool) error {
	if transition == "DOWNGRADE" && !reverse {
		return errors.New("UPGRADE_DOWNGRADE_EXPLICIT_REQUIRED")
	}
	if reverse && transition != "DOWNGRADE" {
		return errors.New("DOWNGRADE_DIRECTION_REQUIRED")
	}
	return nil
}

// Read the root-reviewed bytes and probe a private immutable temporary copy
// as the restricted service actor. No source path is executed as root. The
// exact digest is checked before the copy is made; no approval is inferred.
func forwardCandidate(p Plan) (ForwardUpgradeIdentity, error) {
	var zero ForwardUpgradeIdentity
	if !filepath.IsAbs(p.SourceBinary) || filepath.Clean(p.SourceBinary) != p.SourceBinary ||
		!validRetirementReviewSHA(p.ExpectedDigest) {
		return zero, errors.New("UPGRADE_EXACT_CANDIDATE_AND_SHA256_REQUIRED")
	}
	raw, _, err := diagnosticReadFile(p.SourceBinary, 0, false, 128<<20)
	if err != nil || diagnosticHash(raw) != p.ExpectedDigest {
		return zero, errors.New("UPGRADE_CANDIDATE_DIGEST_OR_IDENTITY_UNVERIFIED")
	}
	dir, err := os.MkdirTemp("/tmp", "boxweave-forward-review-")
	if err != nil {
		return zero, err
	}
	defer os.RemoveAll(dir)
	// Directory is root-owned and not writable to the service identity.
	if err = os.Chmod(dir, 0755); err != nil {
		return zero, err
	}
	candidate := filepath.Join(dir, "candidate")
	if err = writeForwardCandidate(candidate, raw); err != nil {
		return zero, err
	}
	build, err := verifiedSourceBuild(p, candidate)
	if err != nil {
		return zero, err
	}
	return ForwardUpgradeIdentity{Build: build, SHA256: p.ExpectedDigest}, nil
}

// The exact immutable copy must be executable by the restricted actor,
// even when the root installer runs with umask 0077. Keep creation
// exclusive and set the final mode only after all reviewed bytes are written.
func writeForwardCandidate(path string, raw []byte) error {
	f, err := os.OpenFile(path, os.O_WRONLY|os.O_CREATE|os.O_EXCL, 0600)
	if err != nil {
		return err
	}
	_, err = f.Write(raw)
	if err == nil {
		err = f.Chmod(0555)
	}
	ce := f.Close()
	if err != nil {
		return err
	}
	return ce
}

func forwardReviewDigest(r ForwardUpgradeReview) string {
	if r.DeviceProjectSHA != "" || r.DeviceStructureSHA != "" {
		project, structure := r.DeviceProjectSHA, r.DeviceStructureSHA
		r.DeviceProjectSHA, r.DeviceStructureSHA = "", ""
		return nativePrepareStateDigest("forward-device-review-v1", forwardReviewDigest(r), project, structure)
	}
	if r.LANMigration != nil {
		record := r.LANMigration
		r.LANMigration = nil
		return nativePrepareStateDigest("forward-lan-171-v1", forwardReviewDigest(r), record)
	}
	if r.LANSHA256 != "" {
		lan := r.LANSHA256
		r.LANSHA256 = ""
		return nativePrepareStateDigest("boxweave-forward-review-lan-v1", forwardReviewDigest(r), lan)
	}
	if r.LayoutUpgrade != nil {
		layout := r.LayoutUpgrade
		r.LayoutUpgrade = nil
		return nativePrepareStateDigest("boxweave-forward-review-layout-v1", forwardReviewDigest(r), layout)
	}
	if r.ProjectEvolution != nil {
		e := r.ProjectEvolution
		r.ProjectEvolution = nil
		return nativePrepareStateDigest("boxweave-forward-review-project-evolution-v1", forwardReviewDigest(r), e)
	}
	if len(r.SchemaRoute) != 0 {
		route := r.SchemaRoute
		r.SchemaRoute = nil
		return nativePrepareStateDigest("boxweave-forward-review-schema-route-v1", forwardReviewDigest(r), route)
	}
	if r.DeliveryUnitSHA256 != "" {
		target := r.DeliveryUnitSHA256
		r.DeliveryUnitSHA256 = ""
		return nativePrepareStateDigest("boxweave-forward-review-delivery-unit-v1", forwardReviewDigest(r), target)
	}

	if len(r.RetainedLocal) != 0 {
		local := r.RetainedLocal
		r.RetainedLocal = nil
		return nativePrepareStateDigest("boxweave-forward-review-local-v1", forwardReviewDigest(r), local)
	}

	// Bind exact installed identity and target, not a changing count or a
	// transient observation. The execution phase must re-observe quiescence.
	if r.RetainedUpdateID != "" || r.RetainedUpdateSHA != "" {
		return nativePrepareStateDigest("boxweave-forward-review-retained-update-v1", r.Schema, r.Baseline,
			r.HostSHA256, r.Project, r.Source, r.Target, r.UnitSHA256, r.ManifestSHA, r.Transition,
			r.UnitOverlaySHA256, r.RetainedUpdateID, r.RetainedUpdateSHA)
	}
	if r.RetainedCreateID != "" || r.RetainedCreateSHA != "" {
		return nativePrepareStateDigest("boxweave-forward-review-retained-create-v1", r.Schema, r.Baseline,
			r.HostSHA256, r.Project, r.Source, r.Target, r.UnitSHA256, r.ManifestSHA, r.Transition,
			r.UnitOverlaySHA256, r.RetainedCreateID, r.RetainedCreateSHA)
	}
	if r.UnitOverlaySHA256 != "" {
		return nativePrepareStateDigest("boxweave-forward-review-overlay-v1", r.Schema, r.Baseline, r.HostSHA256, r.Project, r.Source, r.Target, r.UnitSHA256, r.ManifestSHA, r.Transition, r.UnitOverlaySHA256)
	}
	return nativePrepareStateDigest("boxweave-forward-review-v1", r.Schema, r.Baseline,
		r.HostSHA256, r.Project, r.Source, r.Target, r.UnitSHA256, r.ManifestSHA, r.Transition)
}

// Bind the durable review, not transient ifindices. The live nft rules and
// interface markers are checked independently, including after host reboot.
func forwardLANIdentity(ctx context.Context, project string) (string, error) {
	origin, _, err := nativePeerFreshVerifiedPlan()
	if err != nil || origin.Project != project {
		return "", errors.New("UPGRADE_LAN_ORIGIN_UNVERIFIED")
	}
	lan, err := nativeLANLoad(project, origin.Bridge)
	if err != nil || lan.Boundary.Gateway4.String() != origin.IPv4CIDR || lan.Boundary.Gateway6.String() != origin.IPv6CIDR {
		return "", errors.New("UPGRADE_LAN_REVIEW_UNVERIFIED")
	}
	if _, err = lan.ready(ctx); err != nil {
		return "", fmt.Errorf("UPGRADE_LAN_GUARD_UNVERIFIED: %w", err)
	}
	return lan.Digest, nil
}

func forwardLANMatches(r ForwardUpgradeReview, digest string) error {
	if r.Source.Build.LANProtocol != LANProtocol || r.Target.Build.LANProtocol != LANProtocol ||
		!validRetirementReviewSHA(digest) || r.LANSHA256 != digest {
		return errors.New("UPGRADE_LAN_REVIEW_CHANGED_OR_UNSUPPORTED")
	}
	return nil
}

// ReviewForwardUpgrade is a bounded, non-mutating inspection. It deliberately
// does NOT authorize staging, stop services, acquire a mutation fence, change
// the ledger, or start recovery. An executor must revalidate this review and
// independently fence/verify every state writer and in-flight native effect.
func ReviewForwardUpgrade(ctx context.Context, p Plan) (ForwardUpgradeReview, error) {
	var r ForwardUpgradeReview
	if forwardLegacyInstallationPresent() || forwardLayoutOriginalPresent() {
		return r, errors.New("UPGRADE_UNSUPPORTED_BASELINE: fresh compatible baseline required")
	}
	if os.Geteuid() != 0 || !fixedMaintenancePlan(p, filepath.Join(p.StateDir, "ledger.sqlite")) ||
		state.SchemaVersion != ForwardStateSchema {
		return r, errors.New("UPGRADE_ROOT_FIXED_SCOPE_REQUIRED")
	}
	if err := safe(p); err != nil {
		return r, err
	}
	uid, _, err := ServiceIdentity(p)
	if err != nil || p.Project != fmt.Sprintf("user-%d", uid) {
		return r, errors.New("UPGRADE_SERVICE_IDENTITY_UNVERIFIED")
	}
	if err = CheckScopedRetirementFence(); err != nil {
		return r, err
	}
	if err = CheckForwardFence(); err != nil {
		return r, err
	}
	m, err := Status(p)
	if err != nil {
		return r, err
	}
	if m.ForwardBaseline != ForwardBaseline || m.ScopedPeerMode != nativePeerFreshMode || m.RestartRequired {
		return r, errors.New("UPGRADE_UNSUPPORTED_BASELINE: fresh compatible baseline required")
	}
	raw, _, err := diagnosticReadFile(p.BinaryPath, 0, false, 128<<20)
	if err != nil || diagnosticHash(raw) != m.BinarySHA256 {
		return r, errors.New("UPGRADE_INSTALLED_BINARY_UNVERIFIED")
	}
	source, err := verifiedSourceBuild(p, p.BinaryPath)
	if err != nil || source.Version != m.Version || source.Commit != m.BuildCommit || !forwardManifestSchemaMatches(m, source) {
		return r, errors.New("UPGRADE_INSTALLED_BUILD_UNVERIFIED")
	}
	target, err := forwardCandidate(p)
	if err != nil {
		return r, err
	}
	if !lanPairAllowed(source, target.Build) {
		return r, errors.New("UPGRADE_LAN_PROTOCOL_UNSUPPORTED")
	}
	if source.FilesystemLayout != hostlayout.LayoutV2 || target.Build.FilesystemLayout != hostlayout.LayoutV2 {
		return r, errors.New("UPGRADE_FILESYSTEM_LAYOUT_ROUTE_REQUIRED")
	}
	from := ForwardUpgradeIdentity{Build: source, SHA256: m.BinarySHA256}
	transition, err := forwardUpgradeTransition(from, target)
	if err != nil {
		return r, err
	}
	if err = forwardDirectionApproved(transition, p.AllowSchemaDowngrade); err != nil {
		return r, err
	}
	if _, e := os.Lstat(forwardDowngradeSourcePath); !errors.Is(e, os.ErrNotExist) {
		return r, errors.New("DOWNGRADE_SOURCE_COORDINATOR_ORIGINAL_PRESENT")
	}
	route, err := forwardSchemaRouteFor(from, target)
	if err != nil {
		return r, err
	}
	if len(route) != 0 && !forwardSchemaCoordinatorIntegrated {
		return r, errors.New("UPGRADE_SCHEMA_COORDINATOR_NOT_INTEGRATED")
	}
	self, e := sha("/proc/self/exe")
	if e != nil || self != forwardCoordinatorDigest(from, target) {
		return r, errors.New("UPGRADE_EXACT_COORDINATOR_REQUIRED")
	}
	host, err := migrationHostDigest()
	if err != nil {
		return r, err
	}
	manifest, _, err := diagnosticReadFile(manifestPath(p), uint32(uid), true, 65536)
	if err != nil {
		return r, err
	}
	// Re-read the exact manifest after collecting the binary identity.
	current, err := ReadManifest(p)
	if err != nil || current.Version != m.Version || current.BinarySHA256 != m.BinarySHA256 ||
		current.BuildCommit != m.BuildCommit || current.UnitSHA256 != m.UnitSHA256 ||
		!forwardManifestSchemaMatches(current, source) {
		return r, errors.New("UPGRADE_INSTALLED_IDENTITY_CHANGED")
	}
	r = ForwardUpgradeReview{Schema: forwardReviewSchemaFor(route), SchemaRoute: route, Baseline: source.ForwardBaseline, HostSHA256: host,
		Project: p.Project, Source: from, Target: target, UnitSHA256: m.UnitSHA256,
		ManifestSHA: diagnosticHash(manifest), Transition: transition, Blockers: []string{}}
	ctx, err = reviewLANTransition(ctx, p, &r)
	if err != nil {
		if is171(source) && errors.Is(err, errLANBridgeNotEmpty) {
			err = explainLANPreparation(ctx, p, source, err)
		}
		return r, err
	}
	if gate, gateErr := openForwardGate(false); gateErr != nil {
		r.Blockers = append(r.Blockers, "UPGRADE_COORDINATION_GATE_UNVERIFIED")
	} else {
		_ = gate.Close()
	}
	p.legacyLANProbe = is171(source)
	if !m.ServiceActive || observeInstalled(p, m) != nil || forwardHelperIdentity(ctx, m.BinarySHA256) != nil {
		r.Blockers = append(r.Blockers, "UPGRADE_INSTALLED_RUNTIME_UNVERIFIED")
	}
	var unitBlockers []string
	r.UnitOverlaySHA256, unitBlockers = forwardEffectiveUnits(ctx, p)
	r.Blockers = append(r.Blockers, unitBlockers...)
	if e := reviewDeliveryUnit(p, &r); e != nil {
		r.Blockers = append(r.Blockers, e.Error())
	}
	if r.Transition == "DOWNGRADE" && r.DeliveryUnitSHA256 != "" {
		r.Blockers = append(r.Blockers, "DOWNGRADE_UNIT_COMPATIBILITY_UNVERIFIED")
	}
	snapshot, err := state.OpenForwardSchemaSnapshot(ctx, filepath.Join(p.StateDir, "ledger.sqlite"), source.StateSchema)
	if err != nil {
		r.Blockers = append(r.Blockers, "UPGRADE_LEDGER_CAPTURE_UNVERIFIED")
	} else {
		ledger, readErr := snapshot.ReadScopedMaintenanceLedger(ctx, p.Project)
		var workErr error
		if r.Transition != "EXACT_NOOP" {
			r.PersistentBlockers, workErr = snapshot.ReviewForwardPersistentWork(ctx)
		}
		// Representability of changed schema formats belongs to the
		// registered edge. The historical Schema 9 -> 8 predicate is
		// not a same-schema downgrade restriction.
		closeErr := snapshot.Close()
		if workErr != nil {
			r.Blockers = append(r.Blockers, "UPGRADE_PERSISTENT_WORK_UNVERIFIED")
		}
		if readErr != nil || closeErr != nil || ledger.ForeignRows != 0 || ledger.OrphanBindings != 0 || ledger.OrphanFences != 0 {
			r.Blockers = append(r.Blockers, "UPGRADE_LEDGER_SCOPE_UNVERIFIED")
		} else {
			blockingOriginals := forwardBlockingOriginals(ledger)
			r.OwnedBoxes, r.Pending = len(ledger.Boxes), len(blockingOriginals)
			if r.Transition != "EXACT_NOOP" && (len(ledger.LegacyPending) != 0 || len(ledger.LegacyCompactions) != 0) {
				r.Blockers = append(r.Blockers, "UPGRADE_LEGACY_PERSISTENT_WORK_UNSETTLED")
			}
			if r.Pending != 0 && r.LANMigration != nil {
				r.Blockers = append(r.Blockers, "LAN_MIGRATION_REQUIRES_SETTLED_ORIGINALS")
			} else if r.Pending != 0 {
				// Only the exact new target coordinator understands this
				// receipt. Never let an older binary execute this exception.
				self, e := sha("/proc/self/exe")
				if r.Transition != "EXACT_NOOP" && len(r.Blockers) == 0 && e == nil && self == forwardCoordinatorDigest(r.Source, r.Target) {
					local, localErr := forwardReviewLocalSet(ctx, p, ledger, source.StateSchema, r.SchemaRoute)
					if localErr == nil && len(local) == r.Pending {
						r.RetainedLocal = local
						if len(r.PersistentBlockers) == 1 && r.PersistentBlockers[0].Domain == "operations" && r.PersistentBlockers[0].Count == len(local) {
							r.PersistentBlockers = nil
						}
					}
					id := blockingOriginals[0].ID
					switch {
					case len(r.RetainedLocal) != 0:
						// Full ledger/native/Project review follows below.

					case len(r.SchemaRoute) == 0 && forwardRetainableCreate(ledger, id):
						proof, _, e := forwardReadAbsentCreate(ctx, p, id)
						if e == nil {
							r.RetainedCreateID, r.RetainedCreateSHA = id, proof
						} else {
							r.Blockers = append(r.Blockers, e.Error())
						}
					case len(r.SchemaRoute) == 0 && forwardRetainableUpdate(ledger, id):
						s, e := state.OpenForwardSchemaSnapshot(ctx, filepath.Join(p.StateDir, "ledger.sqlite"), source.StateSchema)
						if e != nil {
							r.Blockers = append(r.Blockers, "UPGRADE_RETAINED_UPDATE_CAPTURE_UNVERIFIED")
						} else {
							proof, _, e := forwardReadRetainedUpdate(ctx, p, s, id)
							ce := s.Close()
							if e == nil && ce == nil {
								r.RetainedUpdateID, r.RetainedUpdateSHA = id, proof
							} else {
								r.Blockers = append(r.Blockers, "UPGRADE_RETAINED_UPDATE_CONTAINMENT_UNVERIFIED")
							}
						}
					}
					if r.RetainedCreateID != "" || r.RetainedUpdateID != "" {
						l, _, e := forwardLedger(ctx, p, false, r)
						if e == nil {
							_, e = forwardNativeObservedVersion(ctx, p, l, false, source.StateSchema)
						}
						if e != nil {
							r.Blockers = append(r.Blockers, e.Error())
						} else if len(r.PersistentBlockers) == 1 && r.PersistentBlockers[0].Domain == "operations" && r.PersistentBlockers[0].Count == 1 {
							r.PersistentBlockers = nil
						}
					}
				}
				if r.RetainedCreateID == "" && r.RetainedUpdateID == "" && len(r.RetainedLocal) == 0 {
					r.Blockers = append(r.Blockers, "UPGRADE_UNSETTLED_ORIGINALS: reconcile without replay; only exact reviewed retained-original routes are supported")
				}
			}
		}
	}
	for _, b := range r.PersistentBlockers {
		r.Blockers = append(r.Blockers, fmt.Sprintf("UPGRADE_UNSETTLED_PERSISTENT_WORK: %s (count=%d)", b.Domain, b.Count))
	}
	// Native operations can exist without a BoxWeave original (for example,
	// an interactive Incus terminal). Observe them before creating a fence;
	// the executor must still independently verify quiescence after fencing.
	if r.Transition != "EXACT_NOOP" {
		var nativeErr error
		r.NativeOperations, nativeErr = forwardReviewNativeOperations(ctx, p)
		if nativeErr != nil {
			r.Blockers = append(r.Blockers, nativeErr.Error())
		}
	}
	if r.Transition != "EXACT_NOOP" {
		if _, err := forwardFiles(ctx, p); err != nil {
			r.Blockers = append(r.Blockers, "UPGRADE_EXTERNAL_STATE_UNVERIFIED")
		}
		// Unchanged active Shares are independently witnessed in both
		// directions. A changed native policy still requires a reviewed
		// representable route; do not withdraw views just for downgrade.
		if len(r.Blockers) == 0 && r.RetainedCreateID == "" && r.RetainedUpdateID == "" {
			l, _, e := forwardLedger(ctx, p, false, r)
			if e == nil {
				r.ProjectEvolution, e = reviewForwardProjectPolicy(ctx, p, &r)
				if e == nil && (r.Transition == "DOWNGRADE" || r.LANMigration != nil) && r.ProjectEvolution != nil {
					e = errors.New("DOWNGRADE_NATIVE_POLICY_COMPATIBILITY_UNVERIFIED")
				}
				if r.ProjectEvolution != nil {
					r.Schema = forwardReviewSchemaFor(r.SchemaRoute, true)
					self, se := sha("/proc/self/exe")
					if e == nil && (se != nil || self != r.Target.SHA256) {
						e = errors.New("UPGRADE_PROJECT_TARGET_COORDINATOR_REQUIRED")
					}
				}
			}
			if e == nil {
				var witness ForwardNativeWitness
				witness, e = forwardNativeObservedProject(withForwardDeviceReview(ctx, r), p, l, true, source.StateSchema, r.ProjectEvolution, "source")
				if e == nil && r.DeviceProjectSHA != "" {
					r.DeviceStructureSHA = witness.StructureSHA256
				}
				if r.LANMigration != nil && errors.Is(e, errLANPowerRequired) {
					e = explainLANPreparation(ctx, p, source, e)
				}
			}
			if e != nil {
				r.Blockers = append(r.Blockers, e.Error())
			}
		}
	}
	r.ReviewSHA256 = forwardReviewDigest(r)
	r.Ready = len(r.Blockers) == 0
	return r, nil
}
