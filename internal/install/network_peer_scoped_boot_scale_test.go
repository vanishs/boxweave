package install

import (
	"context"
	"encoding/json"
	"fmt"
	"net/netip"
	"os"
	"path/filepath"
	"strings"
	"testing"
	"time"

	"github.com/vanishs/boxweave/internal/networklimits"
	"github.com/vanishs/boxweave/internal/state"
)

// Pure serialization and compilation cost only; no native effect or
// permission is derived from these synthetic members.
func TestP2BootPolicyScale(t *testing.T) {
	proof, nw, _ := pr178FourRootScopedFixture(t)
	nw.Config["ipv4.address"] = "10.64.0.1/16"
	nw.Config["ipv6.address"] = "fd64:1:2:3::1/64"
	r := nativePeerFreshJournalRecord{Schema: 1, Mode: nativePeerFreshMode, HostSHA256: strings.Repeat("b", 64), Project: proof.Intent.Project, Bridge: proof.Intent.Bridge, IPv4CIDR: nw.Config["ipv4.address"], IPv6CIDR: nw.Config["ipv6.address"]}
	initial, e := nativePeerFreshInitialGuard(pr178GuardTarget(), nw)
	if e != nil {
		t.Fatal(e)
	}
	h := strings.Repeat("a", 64)
	for _, count := range []int{2, 32, 256, networklimits.MaxProjectBoxes} {
		t.Run(fmt.Sprint(count), func(t *testing.T) {
			members := make([]NativePeerGuardMember, 0, count)
			for i := 0; i < count; i++ {
				n := i + 2
				members = append(members, NativePeerGuardMember{UUID: fmt.Sprintf("11111111-1111-4111-8111-%012d", n), MAC: fmt.Sprintf("02:16:3e:00:%02x:%02x", n/256, n%256), IPv4: fmt.Sprintf("10.64.%d.%d", n/256, n%256), IPv6: netip.MustParseAddr(fmt.Sprintf("fd64:1:2:3:1234:5678:9abc:%x", n)).String()})
			}
			a, b := members[0], members[1]
			pair := state.PeerGrantBinding{SourceUUID: a.UUID, SourceIncarnation: a.UUID, TargetUUID: b.UUID, TargetIncarnation: b.UUID, SourceIPv4: a.IPv4, TargetIPv4: b.IPv4, SourceIPv6: a.IPv6, TargetIPv6: b.IPv6}
			p := scopedPeerBootPolicy{Schema: 2, Sequence: 1, OriginalID: strings.Repeat("c", 32), HostSHA256: r.HostSHA256, Project: r.Project, Bridge: r.Bridge, SourceUUID: a.UUID, TargetUUID: b.UUID, Allow: true, PreviousSHA256: initial.DigestSHA256, BeforeSHA256: initial.DigestSHA256, AfterSHA256: h, ProofSHA256: h, PlanSHA256: h, FinalSHA256: h, Members: members, Active: []state.PeerGrantBinding{pair}}
			start := time.Now()
			for i := 0; i < 32; i++ {
				got, e := scopedPeerBootCompile(r, p)
				if e != nil {
					t.Fatal(e)
				}
				if e = nativePeerGuardValidateOneDirectionDelta(initial, got); e != nil {
					t.Fatal(e)
				}
			}
			elapsed := time.Since(start)
			raw, e := json.Marshal(p)
			if e != nil || len(raw)+1 > 262144 {
				t.Fatal("record bound", len(raw), e)
			}
			if count == networklimits.MaxProjectBoxes {
				full := p
				full.Active = nil
				for i := 0; i < networklimits.ScopedDirectionLimit; i++ {
					a, b := members[i*2], members[i*2+1]
					full.Active = append(full.Active, state.PeerGrantBinding{SourceUUID: a.UUID, SourceIncarnation: a.UUID, TargetUUID: b.UUID, TargetIncarnation: b.UUID, SourceIPv4: a.IPv4, TargetIPv4: b.IPv4, SourceIPv6: a.IPv6, TargetIPv6: b.IPv6})
				}
				compiled, e := scopedPeerBootCompile(r, full)
				if e != nil {
					t.Fatal("full direction compile", e)
				}
				full.AfterSHA256 = compiled.DigestSHA256
				data, e := json.Marshal(full)
				if e != nil || len(data)+1 > 262144 {
					t.Fatal("full projection record bound", len(data), e)
				}
				dir := t.TempDir()
				if e = os.Chmod(dir, 0700); e != nil {
					t.Fatal(e)
				}
				d, e := nativePeerFreshJournalOpenAt(dir, uint32(os.Getuid()))
				if e != nil {
					t.Fatal(e)
				}
				defer d.Close()
				if e = scopedPeerBootWrite(d, full); e != nil {
					t.Fatal(e)
				}
				_, digest, e := scopedPeerBootReadDigest(d, uint32(os.Getuid()), scopedPeerBootPolicyName(full.Sequence))
				if e != nil || digest != nativePrepareStateDigest("scoped-peer-boot-policy-v2", full) {
					t.Fatal("full record digest", e)
				}
				// Measure the exact same pure projections both ways; no speed
				// threshold on a shared runner and no inference about I/O.
				before := full
				before.Active = full.Active[:len(full.Active)-1]
				full.SourceUUID, full.TargetUUID = full.Active[len(full.Active)-1].SourceUUID, full.Active[len(full.Active)-1].TargetUUID
				uncached := time.Now()
				for n := 0; n < 128; n++ {
					q := full
					if n%2 == 0 {
						q = before
					}
					if _, e = scopedPeerBootCompile(r, q); e != nil {
						t.Fatal(e)
					}
				}
				un := time.Since(uncached)
				var cache scopedPeerBootCompileCache
				cached := time.Now()
				for n := 0; n < 128; n++ {
					q := full
					if n%2 == 0 {
						q = before
					}
					if _, e = cache.compile(r, q); e != nil {
						t.Fatal(e)
					}
				}
				ca := time.Since(cached)
				t.Logf("full_members=%d full_directions=%d record_bytes=%d compile_128_uncached=%s cached=%s", len(full.Members), len(full.Active), len(data)+1, un, ca)
			}

			t.Logf("members=%d record_bytes=%d compile_and_delta_32=%s extrapolated_8192_records_bytes=%d", count, len(raw)+1, elapsed, (len(raw)+1)*8192)
		})
	}
}

// Exercise the real reader and protected journal format with synthetic
// callbacks. No kernel or Incus effect is executed by this fixture.
func TestP2BootPolicyChainScale(t *testing.T) {
	ctx := context.Background()
	proof, nw, obs := pr178FourRootScopedFixture(t)
	grant := proof.After[1:]
	proof.Before = nil
	proof.After = grant
	r := nativePeerFreshJournalRecord{Schema: 1, Mode: nativePeerFreshMode, HostSHA256: strings.Repeat("b", 64), Project: proof.Intent.Project, Bridge: proof.Intent.Bridge, IPv4CIDR: nw.Config["ipv4.address"], IPv6CIDR: nw.Config["ipv6.address"]}
	initial, e := nativePeerFreshInitialGuard(pr178GuardTarget(), nw)
	if e != nil {
		t.Fatal(e)
	}
	dir := t.TempDir()
	if e = os.Chmod(dir, 0700); e != nil {
		t.Fatal(e)
	}
	uid := uint32(os.Getuid())
	start := time.Now()
	for i := 1; i <= 32; i++ {
		p := proof
		p.OriginalID = fmt.Sprintf("%032x", i)
		p.Intent.Allow = i%2 == 1
		if !p.Intent.Allow {
			p.Before, p.After, p.RevokedAfter = grant, nil, grant
		} else if i > 1 {
			p.Regrant = true
			p.RevokedBefore = grant
		}
		plan, e := NativePeerScopedRootTransitionFromEvidence(p, nw, obs)
		if e != nil {
			t.Fatal(i, e)
		}
		scope := scopedPeerEffectJournalScope{HostSHA256: r.HostSHA256, LedgerSHA256: state.ScopedPeerProofSHA256(p), NativeSHA256: strings.Repeat("c", 64)}
		rec, e := nativeScopedPeerEffectsOnce(ctx, dir, uid, plan, scope, func(_ context.Context, n int) (string, error) {
			return nativePrepareStateDigest("fixture-prefix", n), nil
		}, func(context.Context, nativePeerScopedEffectStep) error { return nil })
		if e != nil {
			t.Fatal(i, e)
		}
		receipt := state.ScopedPeerRootReceipt{OriginalID: p.OriginalID, Project: r.Project, Bridge: r.Bridge, Status: rec.Status, ProofSHA256: scope.LedgerSHA256, PlanSHA256: rec.PlanSHA256, FinalSHA256: rec.FinalSHA256, VerifiedSteps: rec.VerifiedSteps}
		e = scopedPeerBootPublish(ctx, dir, uid, r, initial, p, receipt, func(_ context.Context, g NativePeerGuardPlan) error {
			if g != plan.GuardAfter {
				t.Fatal("unexpected guard")
			}
			return nil
		})
		if e != nil {
			t.Fatal(i, e)
		}
		if i == 8 || i == 16 || i == 32 {
			at := time.Now()
			got, last, e := scopedPeerBootCurrent(dir, uid, r, initial, "")
			if e != nil || last.Sequence != i || got != plan.GuardAfter {
				t.Fatal(i, e)
			}
			t.Logf("events=%d full_scan=%s cumulative_fixture_publish=%s", i, time.Since(at), time.Since(start))
		}
	}
	// Tamper with the oldest stage: a validated latest policy is insufficient.
	path := filepath.Join(dir, "peer-"+fmt.Sprintf("%032x", 1), "step-01-verified.json")
	if e = os.Remove(path); e != nil {
		t.Fatal(e)
	}
	if _, _, e = scopedPeerBootCurrent(dir, uid, r, initial, ""); e == nil {
		t.Fatal("old missing stage ignored")
	}
}
