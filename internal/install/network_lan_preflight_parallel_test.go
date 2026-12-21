package install

import (
	"context"
	"errors"
	"testing"
	"time"
)

func TestLANPreflightJoinsBothReadbacks(t *testing.T) {
	fail := errors.New("readback refused")
	for _, side := range []string{"ok", "lan", "peer", "cancel", "nil"} {
		t.Run(side, func(t *testing.T) {
			ctx, cancel := context.WithTimeout(t.Context(), 5*time.Second)
			defer cancel()
			started := make(chan struct{})
			release := make(chan struct{})
			var stages lanGuardTiming
			joined := false
			got, err := stages.readBoth(ctx, func() (*nativeLANBoundary, error) {
				defer close(release)
				select {
				case <-started:
				case <-ctx.Done():
					return nil, ctx.Err()
				}
				switch side {
				case "lan":
					return nil, fail
				case "nil":
					return nil, nil
				case "cancel":
					cancel()
				}
				return &nativeLANBoundary{}, nil
			}, func() error {
				close(started)
				select {
				case <-release:
				case <-ctx.Done():
				}
				joined = true
				if side == "peer" {
					return fail
				}
				return nil
			})
			if !joined || (err == nil) != (side == "ok") || (got != nil) != (side == "ok") {
				t.Fatal("unverified or incomplete preflight", err)
			}
		})
	}
}

func TestPeerGuardGroupsDoNotTrustDigestAlone(t *testing.T) {
	proof, nw, obs := pr178FourRootScopedFixture(t)
	plan, err := NativePeerScopedRootTransitionFromEvidence(proof, nw, obs)
	if err != nil {
		t.Fatal(err)
	}
	var cache peerGuardGroupCache
	before, after := plan.GuardBefore, plan.GuardAfter
	if err = cache.validate(before, after); err != nil {
		t.Fatal(err)
	}
	if err = cache.validate(after, before); err != nil {
		t.Fatal(err)
	}
	bad := after
	bad.Replace += "unexpected command\n"
	if _, _, err = cache.groups(bad); err == nil {
		t.Fatal("changed batch reused a decoded projection")
	}
	bad = after
	bad.ExpectedKernelJSON = "["
	if _, _, err = cache.groups(bad); err == nil {
		t.Fatal("malformed projection reused an old digest")
	}
	if cache.validate(before, before) == nil {
		t.Fatal("unchanged transition accepted on a cache hit")
	}
}
