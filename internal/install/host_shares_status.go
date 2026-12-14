package install

import (
	"context"
	"errors"
	"os"
	"reflect"
	"slices"

	"github.com/lxc/incus/v7/shared/api"
	"github.com/vanishs/boxweave/internal/hostlayout"
	"github.com/vanishs/boxweave/internal/hostshares"
	"github.com/vanishs/boxweave/internal/state"
)

// HostSharesStatus is a read-only observation of the recorded default policy
// and exact current generations. It never authorizes a policy change.
type HostSharesStatus struct {
	Project                  string   `json:"project"`
	Policy                   string   `json:"policy"`
	ManagedBoxes             int      `json:"managed_boxes"`
	LegacyMountConflicts     []string `json:"legacy_mount_conflicts"`
	SharedGenerations        []string `json:"shared_generations"`
	Unsettled                int      `json:"unsettled"`
	DefaultForNewBoxes bool `json:"default_for_new_boxes"`
}

func sharesStatusInventory(project string, config api.ConfigMap, ledger state.NativeNetworkLedger, instances []api.Instance) (HostSharesStatus, error) {
	out := HostSharesStatus{Project: project, Policy: "managed", SharedGenerations: []string{}, LegacyMountConflicts: []string{}, Unsettled: ledger.Unsettled}
	if !hostshares.PolicySupported(config) {
		return HostSharesStatus{}, errors.New("SHARES_POLICY_UNSUPPORTED")
	}
	if hostshares.Enabled(config) {
		out.Policy = "shares"
		out.DefaultForNewBoxes = true
	}
	if ledger.Project != project || ledger.OrphanBindings != 0 || ledger.OrphanFences != 0 || len(ledger.Boxes) != len(instances) {
		return HostSharesStatus{}, errors.New("SHARES_INVENTORY_UNVERIFIED")
	}
	owned := map[string]state.NativeNetworkBox{}
	for _, b := range ledger.Boxes {
		if _, ok := owned[b.Name]; ok || b.UUID == "" || b.Incarnation != b.UUID || b.OriginalCount != 1 || !b.OriginalProof || b.OriginalState != "SUCCEEDED" {
			return HostSharesStatus{}, errors.New("SHARES_INVENTORY_UNVERIFIED")
		}
		owned[b.Name] = b
	}
	for _, i := range instances {
		b, ok := owned[i.Name]
		if !ok || i.Project != project || i.Config["volatile.uuid"] != b.UUID || i.Config["user.boxweave.create_operation"] != b.OriginalID {
			return HostSharesStatus{}, errors.New("SHARES_INVENTORY_UNVERIFIED")
		}
		delete(owned, i.Name)
		has, e := hostshares.InstanceShape(&i)
		if e != nil {
			return HostSharesStatus{}, e
		}
		if has {
			if out.Policy != "shares" {
				return HostSharesStatus{}, errors.New("SHARES_DEVICE_WITHOUT_POLICY")
			}
			out.SharedGenerations = append(out.SharedGenerations, b.UUID)
		} else {
			out.ManagedBoxes++
			if hostshares.GuestMountConflict(&i) {
				out.LegacyMountConflicts = append(out.LegacyMountConflicts, b.UUID)
			}
		}
	}
	slices.Sort(out.LegacyMountConflicts)
	slices.Sort(out.SharedGenerations)
	return out, nil
}

// NativeHostSharesStatus observes the exact installed root scope. It does
// not create the namespace, edit the Project, or issue any native operation.
func NativeHostSharesStatus(ctx context.Context, project string) (HostSharesStatus, error) {
	if os.Geteuid() != 0 || !state.SafeDiagnosticProject(project) {
		return HostSharesStatus{}, errors.New("SHARES_LOCAL_ROOT_AND_EXACT_PROJECT_REQUIRED")
	}
	if e := hostlayout.RequireV2Root(); e != nil {
		return HostSharesStatus{}, e
	}
	if e := CheckScopedRetirementFence(); e != nil {
		return HostSharesStatus{}, e
	}
	r, _, e := nativePeerFreshVerifiedPlan()
	if e != nil || r.Project != project {
		return HostSharesStatus{}, errors.New("SHARES_PROJECT_UNVERIFIED")
	}
	pre, e := scopedForwardPreimageRead(r)
	if e != nil {
		return HostSharesStatus{}, errors.New("SHARES_DEFAULT_POLICY_UNVERIFIED")
	}
	c, e := prepareClient(ctx)
	if e != nil {
		return HostSharesStatus{}, e
	}
	c = c.UseProject("default")
	_, p, nw, e := nativePeerFreshQuarantineRead(ctx, c, r, "")
	if e != nil {
		return HostSharesStatus{}, e
	}
	if pre.defaultShares() != hostshares.Enabled(p.Config) {
		return HostSharesStatus{}, errors.New("SHARES_DEFAULT_POLICY_UNVERIFIED")
	}
	db, e := state.OpenNetworkAuditReadOnly(nativePeerRootInstalledDB)
	if e != nil {
		return HostSharesStatus{}, e
	}
	defer db.Close()
	observe := func() (HostSharesStatus, error) {
		l, e := db.ReadNativeNetworkLedger(ctx, project)
		if e != nil {
			return HostSharesStatus{}, e
		}
		instances, _, e := nativeScopedInstances(c, project, nw)
		if e != nil {
			return HostSharesStatus{}, e
		}
		out, e := sharesStatusInventory(project, p.Config, l, instances)
		if e != nil {
			return HostSharesStatus{}, e
		}
		if e = nativeScopedLifecycleInventory(ctx, c, db, r, nw, "", "", ""); e != nil {
			return HostSharesStatus{}, e
		}
		if e = verifyShareLineage(r, l, out.SharedGenerations, nativeScopedCreateReceipt); e != nil {
			return HostSharesStatus{}, e
		}
		if !out.DefaultForNewBoxes {
			if e = hostshares.ViewsEmpty(); e != nil {
				return HostSharesStatus{}, e
			}
		} else {
			if e = hostshares.VerifyRegisteredViews(func(names []string) error {
				if !slices.Equal(names, out.SharedGenerations) {
					return errors.New("SHARES_VIEW_INVENTORY_MISMATCH")
				}
				return verifyShareLineage(r, l, names, nativeScopedCreateReceipt)
			}); e != nil {
				return HostSharesStatus{}, e
			}
		}
		return out, nil
	}
	first, e := observe()
	if e != nil {
		return HostSharesStatus{}, e
	}
	_, again, _, e := nativePeerFreshQuarantineRead(ctx, c, r, "")
	if e != nil || !reflect.DeepEqual(p.Writable(), again.Writable()) {
		return HostSharesStatus{}, errors.New("SHARES_PROJECT_CHANGED")
	}
	second, e := observe()
	if e != nil {
		return HostSharesStatus{}, e
	}
	if !reflect.DeepEqual(first, second) {
		return HostSharesStatus{}, errors.New("SHARES_INVENTORY_CHANGED")
	}
	return second, nil
}
