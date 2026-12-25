package install

import (
	"errors"
	"github.com/lxc/incus/v7/shared/api"
	"github.com/vanishs/boxweave/internal/hostshares"
	"github.com/vanishs/boxweave/internal/peerscope"
	"github.com/vanishs/boxweave/internal/state"
	"reflect"
	"strings"
	"testing"
)

func TestOperatorSharePolicyPreservesPreparationHistory(t *testing.T) {
	before := api.ProjectPut{Config: api.ConfigMap{"restricted": "true", "features.networks": "false", "restricted.networks.access": "incusbr-1001", hostshares.DiskPathsKey: "/home/boxweave"}}
	baseline := nativePrepareProject(before)
	actual := freshSharesProject(before)
	if !hostshares.Enabled(actual.Config) || !reflect.DeepEqual(operationalProject(actual), actual) {
		t.Fatal("exact operator grant not recognized")
	}
	if hostshares.Enabled(nativePrepareProject(before).Config) || hostshares.Enabled(baseline.Config) {
		t.Fatal("historical policy changed")
	}
	if _, drift, unsafe := projectPolicySettingsFor(actual.Config, "incusbr-1001", operationalProjectPolicy(actual.Config)); drift || unsafe {
		t.Fatal("approved live policy reported as drift")
	}
	if _, drift, _ := projectPolicySettings(actual.Config, "incusbr-1001"); !drift {
		t.Fatal("ordinary Forward would silently adopt live policy")
	}
}

func TestShareRestoreRequiresOwnedCompletedCreate(t *testing.T) {
	const uuid = "03236547-9abc-4def-8234-0123456789ab"
	const original = "0123456789abcdef0123456789abcdef"
	r := nativePeerFreshJournalRecord{Project: "user-1001", Bridge: "incusbr-1001", HostSHA256: strings.Repeat("a", 64), GuardSHA256: strings.Repeat("b", 64)}
	acl, e := peerscope.ACLName(r.Project, r.Bridge, uuid)
	if e != nil {
		t.Fatal(e)
	}
	binding := state.VerifiedCreateBinding{Bridge: r.Bridge, ACL: acl, MAC: "00:16:3e:12:34:56", IPv4: "10.1.1.2", IPv6: "fd42::2"}
	box := state.NativeNetworkBox{UUID: uuid, Incarnation: uuid, Name: "share-fixture", OriginalID: original, OriginalState: "SUCCEEDED", OriginalResource: "box:share-fixture", OriginalCount: 1, OriginalProof: true, NameLineageOK: true, BindingCount: 1, BindingState: "PINNED", Bridge: r.Bridge, ACL: acl, MAC: binding.MAC, IPv4: binding.IPv4, IPv6: binding.IPv6, FenceCount: 2, FenceIPv4: 1, FenceIPv6: 1}
	receipt := scopedLifecycleRecord{Schema: 2, Kind: "CREATE", Status: "VERIFIED", OriginalID: original, NativeID: "synthetic-native", HostSHA256: r.HostSHA256, GuardSHA256: r.GuardSHA256, Project: r.Project, Name: box.Name, UUID: uuid, Binding: binding, PlanSHA256: strings.Repeat("c", 64), Shares: true}
	check := func(ledger state.NativeNetworkLedger, rec scopedLifecycleRecord, names []string, err error) error {
		return verifyShareLineage(r, ledger, names, func(id string) (scopedLifecycleRecord, error) {
			if id != original {
				return scopedLifecycleRecord{}, errors.New("wrong original")
			}
			return rec, err
		})
	}
	ledger := state.NativeNetworkLedger{Project: r.Project, Boxes: []state.NativeNetworkBox{box}}
	if e = check(ledger, receipt, []string{uuid}, nil); e != nil {
		t.Fatal(e)
	}
	if e = check(ledger, receipt, nil, nil); e == nil {
		t.Fatal("missing expected share accepted")
	}
	if e = check(ledger, receipt, []string{uuid, uuid}, nil); e == nil {
		t.Fatal("duplicate share accepted")
	}
	managed := receipt
	managed.Shares = false
	if e = check(ledger, managed, nil, nil); e != nil {
		t.Fatal("historical managed Create refused", e)
	}
	if e = check(ledger, receipt, []string{"13236547-9abc-4def-8234-0123456789ab"}, nil); e == nil {
		t.Fatal("orphan accepted")
	}
	if e = check(ledger, receipt, []string{uuid}, errors.New("missing receipt")); e == nil {
		t.Fatal("missing receipt accepted")
	}
	for _, mut := range []func(*scopedLifecycleRecord){
		func(r *scopedLifecycleRecord) { r.Shares = false },
		func(r *scopedLifecycleRecord) { r.Status = "ACL_VERIFIED" },
		func(r *scopedLifecycleRecord) { r.HostSHA256 = strings.Repeat("d", 64) },
		func(r *scopedLifecycleRecord) { r.Binding.MAC = "00:16:3e:12:34:57" },
	} {
		rec := receipt
		mut(&rec)
		if e = check(ledger, rec, []string{uuid}, nil); e == nil {
			t.Fatal("untrusted receipt accepted")
		}
	}
	ledger.Boxes[0].OriginalState = "FAILED"
	if e = check(ledger, receipt, []string{uuid}, nil); e != nil {
		t.Fatal("verified failed-start share ownership refused", e)
	}
	ledger.Boxes[0].OriginalProof = false
	if e = check(ledger, receipt, []string{uuid}, nil); e == nil {
		t.Fatal("unproved original accepted")
	}
}
