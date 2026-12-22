package recovery

import (
	"context"
	"encoding/json"
	"errors"
	"testing"

	"github.com/vanishs/boxweave/internal/endpoint"
	"github.com/vanishs/boxweave/internal/native"
	"github.com/vanishs/boxweave/internal/state"
)

type lifecyclePinWitness struct {
	witness
	err error
}

func (w lifecyclePinWitness) VerifyPinnedDeleteNIC(_ context.Context, name, uuid, bridge, acl, mac, v4, v6 string) error {
	if name != "owned" || uuid != bu || bridge != "bwbr0" || acl != "bw-peer" || mac != "02:16:3e:11:22:33" || v4 != "10.24.18.11" || v6 != "fd43:18::11" {
		return errors.New("wrong pin passed to observer")
	}
	return w.err
}

func TestN3LifecycleNativePinMatrix(t *testing.T) {
	for _, tc := range []struct {
		name, ledger, reason string
		err                  error
	}{
		{"match", "PINNED", "ORIGINAL_TERMINAL_POSTSTATE_VERIFIED", nil},
		{"missing", "MISSING", "LIFECYCLE_STATIC_LEDGER_MISSING", nil},
		{"conflict", "CONFLICT", "LIFECYCLE_STATIC_LEDGER_MISMATCH", nil},
		{"native drift", "PINNED", "NATIVE_PINNED_NIC_DRIFT", native.ErrUnsafeNetwork},
		{"native unavailable", "PINNED", "NATIVE_PINNED_NIC_UNVERIFIED", errors.New("read failure")},
	} {
		t.Run(tc.name, func(t *testing.T) {
			target := original("box_start")
			target.LifecyclePinStatus = tc.ledger
			pin := state.VerifiedCreateBinding{Bridge: "bwbr0", ACL: "bw-peer", MAC: "02:16:3e:11:22:33", IPv4: "10.24.18.11", IPv6: "fd43:18::11"}
			target.LifecycleBinding = pin
			w := lifecyclePinWitness{witness: known(), err: tc.err}
			v, p := (Service{Native: w, Layer: "layer"}).observe(context.Background(), target, "")
			if p.Reason != tc.reason || v.ClaimProtection != "RETAINED" {
				t.Fatal(v, p)
			}
			if tc.name == "match" {
				if p.Kind != state.RecoverySettle || p.LifecycleBinding != pin {
					t.Fatal(p)
				}
			} else if p.Kind != state.RecoveryBlocked {
				t.Fatal(p)
			}
		})
	}
}

type powerProxyWitness struct {
	lifecyclePinWitness
	drift bool
}

func (w powerProxyWitness) VerifyPowerForwards(_ context.Context, name, uuid string, specs []native.ForwardSpec) error {
	if w.drift || name != "owned" || uuid != bu || len(specs) != 1 || specs[0].Validate() != nil ||
		specs[0].Endpoints.Listen.Port != 24113 || specs[0].ExternalAcknowledged {
		return native.ErrNativeDependents
	}
	return nil
}

func TestRetainedPowerRecoveryNeedsExactProxy(t *testing.T) {
	target := original("box_start")
	target.LifecyclePinStatus = "PINNED"
	target.LifecycleBinding = state.VerifiedCreateBinding{Bridge: "bwbr0", ACL: "bw-peer", MAC: "02:16:3e:11:22:33", IPv4: "10.24.18.11", IPv6: "fd43:18::11"}
	const id = "0123456789abcdef0123456789abcdef"
	data, err := json.Marshal([]state.ForwardClaim{{
		ForwardID: id, NativeDevice: "bwpf-" + id[:16], Endpoints: endpoint.NetworkPair("tcp", "127.0.0.1", 24113, 80),
	}})
	if err != nil {
		t.Fatal(err)
	}
	target.PowerForwardJSON = string(data)
	w := lifecyclePinWitness{witness: known()}
	for _, tc := range []struct {
		native Observer
		want   string
	}{
		{w, "POWER_FORWARD_OBSERVER_UNAVAILABLE"},
		{powerProxyWitness{w, true}, "POWER_FORWARD_DEVICE_UNVERIFIED"},
		{powerProxyWitness{w, false}, "ORIGINAL_TERMINAL_POSTSTATE_VERIFIED"},
	} {
		_, p := (Service{Native: tc.native, Layer: "layer"}).observe(t.Context(), target, "")
		if p.Reason != tc.want || (p.Kind == state.RecoverySettle) != (p.PowerForwardDigest != "") {
			t.Fatal(tc.want, p.Kind, p.Reason)
		}
	}
}

type unexpectedProxyWitness struct{ witness }

func (w unexpectedProxyWitness) GetExactBox(ctx context.Context, name, uuid string) (native.BoxState, string, error) {
	box, tag, err := w.witness.GetExactBox(ctx, name, uuid)
	box.HasProxy = true
	return box, tag, err
}

func TestUnclaimedPowerProxyCannotSettle(t *testing.T) {
	w := unexpectedProxyWitness{known()}
	for _, action := range []string{"box_start", "box_restart"} {
		_, p := (Service{Native: w, Layer: "layer"}).observe(t.Context(), original(action), "")
		if p.Kind != state.RecoveryBlocked || p.Reason != "POWER_FORWARD_DEVICE_UNVERIFIED" {
			t.Fatal(action, p.Kind, p.Reason)
		}
	}
}
