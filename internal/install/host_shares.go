package install

import (
	"context"
	"errors"
	"slices"

	incus "github.com/lxc/incus/v7/client"
	"github.com/lxc/incus/v7/shared/api"
	"github.com/vanishs/boxweave/internal/hostshares"
	"github.com/vanishs/boxweave/internal/state"
)

// The fresh-install Shares contract is versioned separately from historical
// preparation. Existing managed installations are never switched by this helper.
const freshSharesDefaultContract = "fixed-generation-readonly-v1"

// The schema-2 fresh preimage and new baseline share this frozen policy.
// A future fresh-install policy needs a separate contract; changing this
// helper would reinterpret old immutable installation records.
func freshSharesProjectPolicy() projectPreparationPolicy {
	p := baselineProjectPreparationPolicy()
	p.capabilities[hostshares.DiskPolicyKey] = "allow"
	p.capabilities[hostshares.DiskPathsKey] = hostshares.ViewPrefix
	return p
}

func freshSharesProject(p api.ProjectPut) api.ProjectPut {
	return freshSharesProjectPolicy().prepare(p)
}

// Observe only the exact supported policy, retaining historical managed-only
// configuration. No runtime repair opts a historical installation in.
func operationalProjectPolicy(config api.ConfigMap) projectPreparationPolicy {
	p := currentProjectPreparationPolicy()
	if hostshares.Enabled(config) {
		p.capabilities[hostshares.DiskPolicyKey] = "allow"
		p.capabilities[hostshares.DiskPathsKey] = hostshares.ViewPrefix
	}
	return p
}
func operationalProject(p api.ProjectPut) api.ProjectPut {
	return operationalProjectPolicy(p.Config).prepare(p)
}

// The existing Root service is the only normal caller that creates views.
// A new installation records its default policy in its original fresh review.
// Historical managed-only installations remain distinct; no MCP request can
// set policy or supply a Host pathname.
func initializeHostShares(ctx context.Context, r nativePeerFreshJournalRecord) (bool, error) {
	project := r.Project
	c, err := prepareClient(ctx)
	if err != nil {
		return false, err
	}
	p, tag, err := c.UseProject(project).GetProject(project)
	if err != nil || p == nil || tag == "" || p.Name != project {
		return false, errors.New("SHARES_PROJECT_UNVERIFIED")
	}
	pre, err := scopedForwardPreimageRead(r)
	if err != nil {
		return false, err
	}
	if pre.defaultShares() != hostshares.Enabled(p.Config) {
		return false, errors.New("SHARES_DEFAULT_POLICY_UNVERIFIED")
	}
	if hostshares.Enabled(p.Config) {
		// Forward's sealed witness must not be changed at target startup.
		// Normal service restart can recover exact journaled child intents,
		// never recreate a missing root under a running native controller.
		if CheckForwardFence() != nil {
			return true, hostshares.VerifyRegisteredViews(shareLineageObserver(ctx, r))
		}
		return true, hostshares.RecoverRegisteredViews(shareLineageObserver(ctx, r))
	}
	// Existing managed-only installations do not create a Shares tree.
	// Do not block ordinary reviewed repair of unrelated Project drift.
	return false, nil
}

func prepareCreateShare(c incus.InstanceServer, project string, p scopedCreateNativeProof, inst *api.Instance) (map[string]string, error) {
	pr, tag, err := c.UseProject(project).GetProject(project)
	if err != nil || pr == nil || tag == "" || pr.Name != project || hostshares.Enabled(pr.Config) != p.Shares {
		return nil, errors.New("SHARES_PROJECT_CHANGED")
	}
	if !p.Shares {
		return nil, nil
	}
	if inst == nil || inst.Status != "Stopped" || inst.Config["volatile.uuid"] != p.UUID {
		return nil, errors.New("SHARES_CREATE_IDENTITY_UNVERIFIED")
	}
	has, err := hostshares.InstanceShape(inst)
	if err != nil || has {
		return nil, errors.New("SHARES_CREATE_DEVICE_CONFLICT")
	}
	v, err := hostshares.ForBox(p.UUID)
	if err != nil {
		return nil, err
	}
	// A new original may not adopt an existing generation or record.
	if err = v.RequireFresh(); err != nil {
		return nil, err
	}
	if err = v.Prepare(); err != nil {
		return nil, err
	}
	if err = v.Publish(); err != nil {
		return nil, err
	}
	return v.Device()
}

func boolShareCount(has bool) int {
	if has {
		return 1
	}
	return 0
}

// The fixed root-owned completed Create and current owned SQLite generation
// must agree before a registered view can be restored. The directory itself
// supplies no authority. Ordinary installations with no views do not open
// the ledger during early boot.
func shareLineageObserver(ctx context.Context, r nativePeerFreshJournalRecord) func([]string) error {
	return shareLineageObserverWithOpen(ctx, r, func() (*state.Store, error) {
		return state.OpenNetworkAuditReadOnly(nativePeerRootInstalledDB)
	})
}

// Only the verified Forward witness selects an exact source or target schema.
// Ordinary startup and Shares restoration retain their strict current-schema
// reader; no schema discovery or fallback is authorized here.
func forwardShareLineageObserver(ctx context.Context, r nativePeerFreshJournalRecord, version int) func([]string) error {
	return shareLineageObserverWithOpen(ctx, r, func() (*state.Store, error) {
		return state.OpenForwardNetworkAuditReadOnly(nativePeerRootInstalledDB, version)
	})
}

func shareLineageObserverWithOpen(ctx context.Context, r nativePeerFreshJournalRecord, open func() (*state.Store, error)) func([]string) error {
	return func(names []string) error {
		db, err := open()
		if err != nil {
			return err
		}
		defer db.Close()
		ledger, err := db.ReadNativeNetworkLedger(ctx, r.Project)
		if err != nil {
			return err
		}
		return verifyShareLineage(r, ledger, names, nativeScopedCreateReceipt)
	}
}

// Compare both directions: every registered view needs an exact Create
// receipt, and every owned generation whose receipt includes Shares must
// have a registered view. An absent view is not proof of withdrawal.
func verifyShareLineage(r nativePeerFreshJournalRecord, ledger state.NativeNetworkLedger, names []string, read func(string) (scopedLifecycleRecord, error)) error {
	if ledger.Project != r.Project || read == nil || ledger.OrphanBindings != 0 || ledger.OrphanFences != 0 {
		return errors.New("SHARES_VIEW_LINEAGE_UNVERIFIED")
	}
	owned := map[string]bool{}
	expected := []string{}
	for _, b := range ledger.Boxes {
		if owned[b.UUID] || b.Incarnation != b.UUID || !b.VerifiedCreateOwnership() || !b.CreateLineageCurrent() || b.BindingCount != 1 || b.BindingState != "PINNED" || b.Bridge != r.Bridge || b.FenceCount != 2 || b.FenceIPv4 != 1 || b.FenceIPv6 != 1 {
			return errors.New("SHARES_VIEW_LINEAGE_UNVERIFIED")
		}
		owned[b.UUID] = true
		rec, err := read(b.OriginalID)
		binding := state.VerifiedCreateBinding{Bridge: b.Bridge, ACL: b.ACL, MAC: b.MAC, IPv4: b.IPv4, IPv6: b.IPv6}
		if err != nil || !scopedLifecycleValid(rec) || rec.Kind != "CREATE" || rec.Status != "VERIFIED" || rec.OriginalID != b.OriginalID || rec.Project != r.Project || rec.HostSHA256 != r.HostSHA256 || rec.GuardSHA256 != r.GuardSHA256 || rec.Name != b.HistoricalCreateName() || rec.UUID != b.UUID || rec.Binding != binding {
			return errors.New("SHARES_VIEW_LINEAGE_UNVERIFIED")
		}
		if rec.Shares {
			if _, err = hostshares.ForBox(b.UUID); err != nil {
				return err
			}
			expected = append(expected, b.UUID)
		}
	}
	slices.Sort(expected)
	actual := slices.Clone(names)
	slices.Sort(actual)
	if !slices.Equal(expected, actual) {
		return errors.New("SHARES_VIEW_INVENTORY_MISMATCH")
	}
	return nil
}
