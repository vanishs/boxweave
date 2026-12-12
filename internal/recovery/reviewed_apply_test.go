package recovery

import (
	"context"
	"encoding/json"
	"github.com/vanishs/boxweave/internal/peerscope"
	"github.com/vanishs/boxweave/internal/state"
	"os"
	"path/filepath"
	"strings"
	"testing"
	"time"
)

func TestPR177D4ServiceReobservesAndRechecks(t *testing.T) {
	for _, fault := range []string{"complete", "native-drift", "authority-drift", "expired"} {
		t.Run(fault, func(t *testing.T) {
			ctx := context.Background()
			dir := t.TempDir()
			if e := os.Chmod(dir, 0700); e != nil {
				t.Fatal(e)
			}
			s, e := state.Open(filepath.Join(dir, "ledger.sqlite"))
			if e != nil {
				t.Fatal(e)
			}
			defer s.Close()
			_, tok, e := s.IssueToken(ctx, time.Hour)
			if e != nil {
				t.Fatal(e)
			}
			project := "user-1001"
			if e = s.RegisterOwnedBox(ctx, bu, project, "owned", bu); e != nil {
				t.Fatal(e)
			}
			rec, e := s.AdmitScoped(ctx, state.Admission{Layer: project, ActorID: tok.ID, TokenID: tok.ID, Key: "d4-original-native-operation", Action: "box_start", RequestID: "d4-fixture", ResourceKey: "box:owned", BoxUUID: bu, Incarnation: bu, SafeIntent: []byte("{}")})
			if e != nil {
				t.Fatal(e)
			}
			if e = s.Claim(ctx, rec.ID); e != nil {
				t.Fatal(e)
			}
			if e = s.NativeAck(ctx, rec.ID, nu); e != nil {
				t.Fatal(e)
			}
			if e = s.Unknown(ctx, rec.ID, "VERIFYING", "TEST_ORIGINAL_UNKNOWN"); e != nil {
				t.Fatal(e)
			}
			o, l, e := s.ReadReviewedRecoveryEvidence(ctx, project, rec.ID, "SCOPED_V2")
			if e != nil {
				t.Fatal(e)
			}
			w := known()
			w.box.Project = project
			svc := Service{Store: s, Native: w, Layer: project}
			_, p := svc.observe(ctx, o.Target, "")
			if p.Kind != state.RecoverySettle {
				t.Fatal(p)
			}
			r := state.RecoveryRequest{Layer: project, LocalReviewer: "d4-operator", OriginalID: rec.ID, Key: "d4-reviewed-service-key", Review: &state.ReviewedRecoveryBinding{ReviewSHA256: strings.Repeat("a", 64), OriginalSHA256: o.Digest, LedgerSHA256: l.ObservationDigest(), WitnessSHA256: state.RecoveryWitnessDigest(o.Target, p), Mode: "SCOPED_V2", Leaf: "MCP_SETTLE_ORIGINAL_NO_REPLAY", ExpiresNS: time.Now().Add(time.Minute).UnixNano()}}
			if fault == "native-drift" {
				w.box.NativeState = "Stopped"
				svc.Native = w
			}
			if fault == "expired" {
				r.Review.ExpiresNS = time.Now().Add(-time.Second).UnixNano()
			}
			checks := 0
			check := func(context.Context) error {
				checks++
				if fault == "authority-drift" {
					return state.ErrConflict
				}
				return nil
			}
			result, e := svc.ReconcileReviewed(ctx, r, check)
			if fault != "complete" {
				if e == nil {
					t.Fatal("unsafe repair", result)
				}
				current, e := s.Get(ctx, rec.ID)
				if e != nil || current.State != "UNKNOWN" {
					t.Fatal(current, e)
				}
				return
			}
			if e != nil || checks != 1 || result.Disposition != "SETTLED" {
				t.Fatal(result, e, checks)
			}
			// Unavailable native observer after the commit cannot cause a replay.
			w.box.UUID = "wrong"
			svc.Native = w
			again, e := svc.ReconcileReviewed(ctx, r, func(context.Context) error { t.Fatal("duplicate rechecked native/authority"); return nil })
			if e != nil || !again.Receipt.Duplicate || again.Receipt.ID != result.Receipt.ID {
				t.Fatal(again, e)
			}
		})
	}
	t.Log("D4_REOBSERVED_NATIVE_AND_AUTHORITY_BEFORE_COMMIT_PASS")
}

// This exercises the actual reviewed service, read-only plan, and durable
// writer with a native-observation fixture. Installed native acceptance
// is separate; the test does not call an Incus mutation.
func TestContainedLocalReviewedServiceRoundTrip(t *testing.T) {
	for _, mode := range []string{"complete", "native-drift", "authority-drift", "expired"} {
		t.Run(mode, func(t *testing.T) {
			ctx := t.Context()
			dir := t.TempDir()
			must := func(e error) {
				t.Helper()
				if e != nil {
					t.Fatal(e)
				}
			}
			must(os.Chmod(dir, 0700))
			path := filepath.Join(dir, "ledger.sqlite")
			s, e := state.Open(path)
			must(e)
			defer s.Close()
			_, tok, e := s.IssueToken(ctx, time.Hour)
			must(e)
			const project = "user-1001"
			const bridge = "incusbr-1001"
			intent, _ := json.Marshal(state.ScopedCreateIntent{Schema: 2, Project: project, Bridge: bridge, Name: "owned", CPU: 1, MemoryMiB: 256, DiskGiB: 2, Options: json.RawMessage("{}")})
			create, e := s.AdmitScoped(ctx, state.Admission{Layer: project, ActorID: tok.ID, TokenID: tok.ID, Key: "p3-fixture-create-owned", RequestID: "fixture-create", Action: "box_create", ResourceKey: "box:owned", SafeIntent: intent})
			must(e)
			must(s.Claim(ctx, create.ID))
			b := state.VerifiedCreateBinding{Bridge: bridge, ACL: peerscope.QuarantineACL, MAC: "02:16:3e:11:22:01", IPv4: "10.43.18.11", IPv6: "fd43:18::11"}
			ok, e := s.StageCreateBinding(ctx, create.ID, project, "owned", b)
			must(e)
			if !ok {
				t.Fatal("fixture reservation")
			}
			must(s.NativeAck(ctx, create.ID, "native-create-fixture"))
			b.ACL, e = peerscope.ACLName(project, bridge, bu)
			must(e)
			must(s.FinalizeVerifiedScopedCreate(ctx, create.ID, project, "owned", bu, b))
			a := state.Admission{Layer: project, ActorID: tok.ID, TokenID: tok.ID, Key: "p3-fixture-local-power", RequestID: "fixture-original", Action: "box_start", ResourceKey: "box:owned", BoxUUID: bu, Incarnation: bu, SafeIntent: []byte(`{"box_id":"` + bu + `"}`)}
			rec, e := s.AdmitScoped(ctx, a)
			must(e)
			must(s.Claim(ctx, rec.ID))
			must(s.Unknown(ctx, rec.ID, "DISPATCHING", "NO_NATIVE_OPERATION_RECEIPT"))
			w := known()
			w.box.Project = project
			w.box.NativeState = "Stopped"
			n := containedLocalWitness{witness: w, digest: strings.Repeat("c", 64)}
			svc := Service{Store: s, Native: n, Layer: project}
			inspect, e := svc.Inspect(ctx, rec.ID, "")
			must(e)
			if inspect.View.Disposition != state.RecoveryApproval || inspect.View.UnknownIncident == nil || inspect.View.UnknownIncident.Source != "SYSTEM" || inspect.View.UnknownIncident.Reason != "NO_NATIVE_OPERATION_RECEIPT" || inspect.View.UnknownIncident.Synthetic == nil || *inspect.View.UnknownIncident.Synthetic || inspect.Recovery != nil {
				t.Fatal(inspect)
			}
			o, l, e := s.ReadReviewedRecoveryEvidence(ctx, project, rec.ID, "SCOPED_V2")
			must(e)
			snap, e := state.OpenDiagnosticSnapshot(ctx, path)
			must(e)
			plan := Service{ReadStore: snap, Native: n, Layer: project}
			witness, e := plan.InspectPlan(ctx, o.Target)
			must(e)
			must(snap.Close())
			if witness.Kind != state.RecoveryCloseLocal || witness.ProofSHA256 == "" {
				t.Fatal(witness)
			}
			r := state.RecoveryRequest{Layer: project, LocalReviewer: "p3-operator", OriginalID: rec.ID, Key: "p3-local-reviewed-service-key", Review: &state.ReviewedRecoveryBinding{ReviewSHA256: strings.Repeat("a", 64), OriginalSHA256: o.Digest, LedgerSHA256: l.ObservationDigest(), WitnessSHA256: witness.ProofSHA256, Mode: "SCOPED_V2", Leaf: state.ReviewedLocalClosureLeaf, ExpiresNS: time.Now().Add(time.Minute).UnixNano()}}
			if _, e = svc.Reconcile(ctx, r); e == nil {
				t.Fatal("ordinary reconcile accepted local approval")
			}
			next := a
			next.Key = "p3-fresh-after-contained-closure"
			if _, e = s.AdmitScoped(ctx, next); e == nil {
				t.Fatal("original not protected")
			}
			if mode == "native-drift" {
				n.digest = strings.Repeat("d", 64)
				svc.Native = n
			}
			if mode == "expired" {
				r.Review.ExpiresNS = time.Now().Add(-time.Second).UnixNano()
			}
			check := func(context.Context) error {
				if mode == "authority-drift" {
					return state.ErrConflict
				}
				return nil
			}
			result, e := svc.ReconcileReviewed(ctx, r, check)
			if mode != "complete" {
				if e == nil {
					t.Fatal("unsafe closure", result)
				}
				if _, e = s.AdmitScoped(ctx, next); e == nil {
					t.Fatal("refused closure released original")
				}
				return
			}
			must(e)
			if result.Disposition != "LOCAL_CLAIM_CLOSED" || result.Receipt.ID == rec.ID {
				t.Fatal(result)
			}
			post, e := s.ReadReviewedRecoveryPostcheck(ctx, r, result)
			must(e)
			if post.State != "DURABLE_ORIGINAL_POSTSTATE_VERIFIED" || post.OriginalState != "UNKNOWN" {
				t.Fatal(post)
			}
			again, e := svc.ReconcileReviewed(ctx, r, func(context.Context) error { t.Fatal("replay reobserved authority"); return nil })
			must(e)
			if !again.Receipt.Duplicate || again.Receipt.ID != result.Receipt.ID {
				t.Fatal(again)
			}
			inspect, e = svc.Inspect(ctx, rec.ID, "")
			must(e)
			if inspect.View.OriginalState != "UNKNOWN" || inspect.View.ClaimProtection != "REVIEWED_RELEASED" {
				t.Fatal(inspect)
			}
			fresh, e := s.AdmitScoped(ctx, next)
			must(e)
			if fresh.ID == rec.ID {
				t.Fatal(fresh)
			}
			old, e := s.AdmitScoped(ctx, a)
			must(e)
			if !old.Duplicate || old.ID != rec.ID || old.State != "UNKNOWN" {
				t.Fatal(old)
			}
		})
	}
}
