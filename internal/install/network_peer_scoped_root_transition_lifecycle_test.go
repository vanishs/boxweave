package install

import (
	"context"
	"path/filepath"
	"reflect"
	"testing"

	"github.com/lxc/incus/v7/shared/api"
	"github.com/vanishs/boxweave/internal/state"
)

func TestPR304P25LifecycleTransitionMatchesHistoricalAbsent(t *testing.T) {
	proof, network, evidence := pr178FourRootScopedFixture(t)
	want, err := NativePeerScopedRootTransitionFromEvidence(proof, network, evidence)
	if err != nil {
		t.Fatal(err)
	}
	got, err := nativePeerScopedRootTransitionWithACL(proof, network, evidence,
		func(target NativePrepareTarget, network *api.Network,
			active, revoked []state.PeerGrantBinding, subject NativePeerACLSubject) (api.NetworkACLsPost, error) {
			id, policy, inv, e := nativeLANLifecycleReadyAt(context.Background(), filepath.Join(t.TempDir(), "absent"), 0)
			if e != nil || id != nativeEgressPolicyLegacyBlockedRangesV1 || policy != nil || inv != nil {
				t.Fatalf("expected absent legacy ready: id=%v policy=%v inv=%v err=%v", id, policy, inv, e)
			}
			return NativePeerScopedACLFromPolicySnapshot(target, network, active, revoked, subject)
		})
	if err != nil {
		t.Fatal(err)
	}
	if !reflect.DeepEqual(got, want) {
		t.Fatal("lifecycle transition with absent topology diverged from historical compiler")
	}
}
