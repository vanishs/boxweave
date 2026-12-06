package state

import (
	"context"
	"errors"
	"fmt"
	"testing"
	"time"
)

func TestP1ReviewedExecGCAllowsUnrelatedOriginal(t *testing.T) {
	for _, observation := range []string{"NATIVE_PRESENT", "NATIVE_MISSING"} {
		t.Run(observation, func(t *testing.T) {
			ctx := context.Background()
			s, original, actor, uuid, nativeID := setupS2ExecGCTest(t)
			now := time.Now()
			const name = "bw-s2-retention-test"
			add := func(key, box, boxName, native string) string {
				t.Helper()
				r, e := s.AdmitScoped(ctx, Admission{Layer: "L0", ActorID: actor, TokenID: actor, Key: key, Action: "box_exec", SafeIntent: []byte("{}"), RequestID: key, BoxUUID: box, Incarnation: box, ResourceKey: "box:" + boxName})
				if e != nil {
					t.Fatal(e)
				}
				if e = s.Claim(ctx, r.ID); e != nil {
					t.Fatal(e)
				}
				if e = s.NativeAck(ctx, r.ID, native); e != nil {
					t.Fatal(e)
				}
				exit := 0
				p := fmt.Sprintf("/1.0/instances/%s/logs/exec-output/exec_%s", boxName, native)
				if e = s.SaveExecOutput(ctx, r.ID, p+".stdout", p+".stderr", &exit); e != nil {
					t.Fatal(e)
				}
				if e = s.Verified(ctx, r.ID); e != nil {
					t.Fatal(e)
				}
				return r.ID
			}
			next := add("p1-gc-unrelated-original-01", uuid, name, "d0000000-0000-4000-8000-000000000104")
			alias := add("p1-gc-shared-native-original", uuid, name, nativeID)
			const otherBox = "c0000000-0000-4000-8000-000000000105"
			if e := s.RegisterOwnedBox(ctx, otherBox, "L0", "bw-p1-other", otherBox); e != nil {
				t.Fatal(e)
			}
			other := add("p1-gc-other-box-original", otherBox, "bw-p1-other", "d0000000-0000-4000-8000-000000000106")
			if _, e := s.db.Exec("UPDATE exec_outputs SET observed_at=?", now.Add(-8*24*time.Hour).UnixNano()); e != nil {
				t.Fatal(e)
			}
			has := func(id string, want bool) {
				t.Helper()
				ids, e := s.ExecGCCandidates(ctx, now, 16)
				if e != nil {
					t.Fatal(e)
				}
				found := false
				for _, x := range ids {
					if x == id {
						found = true
					}
				}
				if found != want {
					t.Fatalf("candidate %s want %t got %v", id, want, ids)
				}
			}
			blocked := func(id, stream string) {
				t.Helper()
				if _, e := s.PrepareExecGC(ctx, id, stream, now); !errors.Is(e, ErrResourceLocked) && !errors.Is(e, ErrState) {
					t.Fatalf("protected original/stream admitted: %s %s %v", id, stream, e)
				}
			}
			if _, e := s.PrepareExecGC(ctx, original, "stdout", now); e != nil {
				t.Fatal(e)
			}
			has(next, false)
			has(other, true)
			blocked(next, "stdout")
			if e := s.FinishExecGC(ctx, original, "stdout", "REVIEW_REQUIRED"); e != nil {
				t.Fatal(e)
			}
			has(next, false)
			has(other, true)
			blocked(next, "stderr")
			review, e := s.ExecGCReviewInspect(ctx, original, "stdout")
			if e != nil {
				t.Fatal(e)
			}
			challenge, e := s.IssueExecGCReviewChallenge(ctx, review, "p1-reviewer", observation)
			if e != nil {
				t.Fatal(e)
			}
			if e = s.ReleaseExecGCReview(ctx, review, "p1-reviewer", challenge, uuid, "Reviewed exact original retained output; no native retry", observation, true); e != nil {
				t.Fatal(e)
			}
			has(original, false)
			has(alias, false)
			has(other, true)
			has(next, true)
			blocked(original, "stdout")
			blocked(original, "stderr")
			blocked(alias, "stderr")
			if _, e = s.PrepareExecGC(ctx, next, "stdout", now); e != nil {
				t.Fatal(e)
			}
			if e = s.FinishExecGC(ctx, next, "stdout", "EXPIRED"); e != nil {
				t.Fatal(e)
			}
			if _, e = s.PrepareExecGC(ctx, next, "stderr", now); e != nil {
				t.Fatal(e)
			}
			if e = s.FinishExecGC(ctx, next, "stderr", "EXPIRED"); e != nil {
				t.Fatal(e)
			}
			for _, p := range []struct{ id, stream, want string }{{original, "stdout", "REVIEWED_RELEASED"}, {original, "stderr", ""}, {alias, "stderr", ""}, {next, "stdout", "EXPIRED"}, {next, "stderr", "EXPIRED"}} {
				got, e := s.ExecGCStreamState(ctx, p.id, p.stream)
				if e != nil || got != p.want {
					t.Fatal(p, got, e)
				}
			}
			has(original, false)
			has(alias, false)
			has(next, false)
			has(other, true)
		})
	}
}
