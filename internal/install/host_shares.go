package install

import (
	"context"
	"errors"
	"os"

	incus "github.com/lxc/incus/v7/client"
	"github.com/lxc/incus/v7/shared/api"
	"github.com/vanishs/boxweave/internal/hostshares"
	"github.com/vanishs/boxweave/internal/state"
)

// The opt-in pair is a root-native operator decision, not a change to the
// immutable installation or Forward preparation stages.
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
// The native Project is explicitly opted in by the local administrator;
// no MCP request can set the policy or supply a Host pathname.
func initializeHostShares(ctx context.Context, r nativePeerFreshJournalRecord) error {
	project := r.Project
	c, err := prepareClient(ctx)
	if err != nil {
		return err
	}
	p, tag, err := c.UseProject(project).GetProject(project)
	if err != nil || p == nil || tag == "" || p.Name != project {
		return errors.New("SHARES_PROJECT_UNVERIFIED")
	}
	if hostshares.Enabled(p.Config) {
		if err = hostshares.PrepareNamespace(); err != nil {
			return err
		}
		return hostshares.VerifyRegisteredViews(shareLineageObserver(ctx, r))
	}
	// Existing managed-only installations do not create a Shares tree.
	// Do not block ordinary reviewed repair of unrelated Project drift.
	return nil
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
	// A new original may not adopt an existing generation input/view.
	for _, path := range []string{v.Input(), v.Published()} {
		if _, e := os.Lstat(path); !errors.Is(e, os.ErrNotExist) {
			return nil, errors.New("SHARES_CREATE_GENERATION_CONFLICT")
		}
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
	return func(names []string) error {
		db, err := state.OpenNetworkAuditReadOnly(nativePeerRootInstalledDB)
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

func verifyShareLineage(r nativePeerFreshJournalRecord, ledger state.NativeNetworkLedger, names []string, read func(string) (scopedLifecycleRecord, error)) error {
	if ledger.Project != r.Project || read == nil {
		return errors.New("SHARES_VIEW_LINEAGE_UNVERIFIED")
	}
	owned := map[string]state.NativeNetworkBox{}
	for _, b := range ledger.Boxes {
		if _, ok := owned[b.UUID]; ok {
			return errors.New("SHARES_VIEW_LINEAGE_UNVERIFIED")
		}
		owned[b.UUID] = b
	}
	for _, name := range names {
		b, ok := owned[name]
		if !ok || b.Incarnation != name || b.OriginalCount != 1 || b.OriginalState != "SUCCEEDED" || !b.OriginalProof || b.OriginalResource != "box:"+b.Name || b.BindingCount != 1 || b.BindingState != "PINNED" || b.Bridge != r.Bridge || b.FenceCount != 2 || b.FenceIPv4 != 1 || b.FenceIPv6 != 1 {
			return errors.New("SHARES_VIEW_LINEAGE_UNVERIFIED")
		}
		rec, err := read(b.OriginalID)
		binding := state.VerifiedCreateBinding{Bridge: b.Bridge, ACL: b.ACL, MAC: b.MAC, IPv4: b.IPv4, IPv6: b.IPv6}
		if err != nil || !scopedLifecycleValid(rec) || rec.Kind != "CREATE" || rec.Status != "VERIFIED" || !rec.Shares || rec.OriginalID != b.OriginalID || rec.Project != r.Project || rec.HostSHA256 != r.HostSHA256 || rec.GuardSHA256 != r.GuardSHA256 || rec.Name != b.Name || rec.UUID != name || rec.Binding != binding {
			return errors.New("SHARES_VIEW_LINEAGE_UNVERIFIED")
		}
	}
	return nil
}
