package recovery

import (
	"context"
	"errors"
	"net/http"
	"strings"
	"testing"

	"github.com/lxc/incus/v7/shared/api"
	"github.com/vanishs/boxweave/internal/state"
)

type containedUpdateWitness struct {
	witness
	fingerprint string
	err         error
}

func (w containedUpdateWitness) ObserveContainedUpdate(context.Context, string, string, string, string, string, string, string, string) (string, error) {
	return w.fingerprint, w.err
}

func TestContainedUpdateLocalOnlyObserver(t *testing.T) {
	target := original("box_update")
	target.LifecyclePinStatus = "PINNED"
	w := known()
	w.op = nil
	w.opErr = api.StatusErrorf(http.StatusNotFound, "expired")
	w.box.NativeState = "Stopped"
	s := Service{Layer: target.Layer, Native: containedUpdateWitness{witness: w, fingerprint: strings.Repeat("c", 64)}}
	v, p := s.observe(t.Context(), target, "")
	if p.Kind != state.RecoveryApproval || v.Reason != "ORIGINAL_NATIVE_RECEIPT_UNAVAILABLE" {
		t.Fatal(v, p)
	}
	v, p = s.observeLocalReviewed(t.Context(), target)
	if p.Kind != state.RecoveryReleaseUpdate || p.Reason != state.ContainedUpdateReleaseReason || p.UUID != target.UUID || p.NativeID != target.NativeID {
		t.Fatal(v, p)
	}
	for _, tc := range []struct {
		target state.RecoveryTarget
		w      containedUpdateWitness
	}{
		{target, containedUpdateWitness{witness: w, err: errors.New("not idle")}},
		{func() state.RecoveryTarget { x := target; x.LifecyclePinStatus = "MISSING"; return x }(), containedUpdateWitness{witness: w, fingerprint: strings.Repeat("c", 64)}},
		{func() state.RecoveryTarget { x := target; x.Action = "box_start"; return x }(), containedUpdateWitness{witness: w, fingerprint: strings.Repeat("c", 64)}},
	} {
		s.Native = tc.w
		_, p = s.observeLocalReviewed(t.Context(), tc.target)
		if p.Kind == state.RecoveryReleaseUpdate {
			t.Fatal("unproved release", p)
		}
	}
}
