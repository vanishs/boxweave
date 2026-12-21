package install

import (
	"context"
	"errors"
	"fmt"
	"slices"
	"strings"
	"testing"

	"github.com/vanishs/boxweave/internal/native"
	"github.com/vanishs/boxweave/internal/state"
)

func TestLANDisableOriginal(t *testing.T) {
	action := state.RecoveryTarget{Action: "box_update", State: "VERIFYING", NativeID: "task", UUID: "a", Incarnation: "a",
		OwnedState: "OWNED", Name: "owned", Resource: "box:owned", SafeIntent: `{"box_id":"a","changes":{"Internet":false}}`}
	if !lanDisableOriginal(action) {
		t.Fatal("verified disable refused")
	}
	for _, change := range []func(*state.RecoveryTarget){
		func(t *state.RecoveryTarget) { t.Action = "box_start" },
		func(t *state.RecoveryTarget) { t.State = "UNKNOWN" },
		func(t *state.RecoveryTarget) { t.State = "DISPATCHING" },
		func(t *state.RecoveryTarget) { t.NativeID = "" },
		func(t *state.RecoveryTarget) { t.Incarnation = "b" },
		func(t *state.RecoveryTarget) { t.Released = true },
		func(t *state.RecoveryTarget) { t.SafeIntent = `{"box_id":"a","changes":{"Internet":true}}` },
		func(t *state.RecoveryTarget) { t.SafeIntent = `{"box_id":"b","changes":{"Internet":false}}` },
		func(t *state.RecoveryTarget) { t.SafeIntent = `{"box_id":"a","changes":{}}` },
	} {
		bad := action
		change(&bad)
		if lanDisableOriginal(bad) {
			t.Fatal("accepted unrelated original", bad)
		}
	}
	id := strings.Repeat("a", 32)
	req := NativePeerRootRequest{OperationID: id, ReviewMode: lanDisableFlows}
	if nativePeerRootValidateRequest(req) != nil {
		t.Fatal("exact request refused")
	}
	req.ReconcileApproved = true
	if nativePeerRootValidateRequest(req) == nil {
		t.Fatal("recovery selector allowed a write")
	}
}

func TestLANDisableFlowScope(t *testing.T) {
	b := lanTestBoundary()
	peer := native.PeerACLBox{IPv4: "10.83.0.2", IPv6: "fd83::2"}
	summary := func(n int) string {
		return fmt.Sprintf("conntrack v1.4.8 (conntrack-tools): %d flow entries have been shown.\n", n)
	}
	v4 := "tcp 6 24 ESTABLISHED src=10.83.0.2 dst=192.168.254.2 sport=5000 dport=443 src=192.168.254.2 dst=10.0.0.1\n"
	v6 := "udp 17 20 src=fd83::2 dst=2001:db8::2 sport=4567 dport=123 src=2001:db8::2 dst=fd83::2\n"
	for _, mode := range []string{"success", "overlap", "wrong-source", "missing-summary", "truncated", "drift", "delete-error", "remaining", "empty"} {
		t.Run(mode, func(t *testing.T) {
			checks, deletes := 0, 0
			verify := func() error {
				checks++
				if mode == "drift" && checks > 1 {
					return errLANFlows
				}
				return nil
			}
			exclusive := func() error {
				if mode == "overlap" {
					return errLANFlows
				}
				return nil
			}
			run := func(ctx context.Context, args ...string) ([]byte, error) {
				if args[0] == "-D" {
					want := [][]string{
						{"-D", "-f", "ipv4", "-s", peer.IPv4, "-d", "192.168.254.2"},
						{"-D", "-f", "ipv6", "-s", peer.IPv6, "-d", "2001:db8::2"},
					}
					if deletes >= len(want) || !slices.Equal(args, want[deletes]) {
						t.Fatal("wrong direction, repeated or overbroad delete", args)
					}
					deletes++
					if mode == "delete-error" {
						return nil, errors.New("uncertain")
					}
					return nil, nil
				}
				if args[0] != "-L" || len(args) != 5 || args[3] != "-s" {
					t.Fatal(args)
				}
				if mode == "empty" || deletes > 0 && mode != "remaining" {
					return []byte(summary(0)), nil
				}
				if args[2] == "ipv6" {
					return []byte(v6 + summary(1)), nil
				}
				switch mode {
				case "wrong-source":
					return []byte(strings.Replace(v4, peer.IPv4, "10.83.0.3", 1) + summary(1)), nil
				case "missing-summary":
					return []byte(v4), nil
				case "truncated":
					return []byte(v4 + summary(2)), nil
				}
				// Same destination twice, another Box and gateway.
				return []byte(v4 + v4 + "udp src=10.83.0.2 dst=10.83.0.3\nudp src=10.83.0.2 dst=10.83.0.1\n" + summary(4)), nil
			}
			err := b.drainLANFlows(t.Context(), peer, run, verify, exclusive)
			want := map[string]int{"success": 2, "remaining": 2, "delete-error": 1}[mode]
			if (err == nil) != (mode == "success" || mode == "empty") || deletes != want {
				t.Fatal(err, deletes)
			}
		})
	}
}
