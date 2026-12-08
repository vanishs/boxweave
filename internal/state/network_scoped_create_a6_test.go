package state

import (
	"encoding/json"
	"errors"
	"strings"
	"testing"

	"github.com/vanishs/boxweave/internal/peerscope"
)

// A6: exercise the same protected ledger reader used by Root, then the
// atomic finalizer. Native witnesses here are synthetic, not installed proof.
func TestA6ScopedCreateAfterReviewedUpdate(t *testing.T) {
	for _, mode := range []string{"normal", "completed-recovery", "discard-review", "discard-legacy-release", "legacy-release", "unreleased", "damaged-receipt", "other-live"} {
		t.Run(mode, func(t *testing.T) {
			ctx := t.Context()
			s, box, a, old, target, proof := containedUnknownUpdateFixture(t)
			review, _ := d4Review(t, s, box.Project, old.ID, "SCOPED_V2", ReviewedUpdateReleaseLeaf, proof)
			released, err := s.CommitRecovery(ctx, review, target, proof)
			if err != nil || released.Disposition != "UPDATE_CLAIM_RELEASED" {
				t.Fatal(released, err)
			}
			const name = "a6-independent"
			in := ScopedCreateIntent{Schema: 2, Project: box.Project, Bridge: p1Bridge, Name: name, CPU: 1, MemoryMiB: 512, DiskGiB: 4, Options: json.RawMessage("{}")}
			raw, err := json.Marshal(in)
			if err != nil {
				t.Fatal(err)
			}
			create, err := s.AdmitScoped(ctx, Admission{Layer: box.Project, ActorID: a.ActorID, TokenID: a.TokenID, Key: "a6-independent-create", RequestID: name, Action: "box_create", ResourceKey: "box:" + name, SafeIntent: raw})
			if err != nil {
				t.Fatal("admission", err)
			}
			if err = s.Claim(ctx, create.ID); err != nil {
				t.Fatal(err)
			}
			pin := VerifiedCreateBinding{p1Bridge, peerscope.QuarantineACL, "02:16:3e:11:22:99", "10.43.18.99", "fd43:18::99"}
			if ok, e := s.StageCreateBinding(ctx, create.ID, box.Project, name, pin); e != nil || !ok {
				t.Fatal(ok, e)
			}
			if err = s.NativeAck(ctx, create.ID, "a6-native-create"); err != nil {
				t.Fatal(err)
			}
			// Deliberate corruption of a private test ledger after admission
			// models drift before Root verification. No installed DB is edited.
			switch mode {
			case "legacy-release", "discard-legacy-release":
				_, err = s.db.Exec("DELETE FROM recovery_audit WHERE operation_id=? AND decision='RECOVERY_UPDATE_CLAIM_RELEASED'", old.ID)
			case "unreleased":
				_, err = s.db.Exec("DELETE FROM recovery_audit WHERE operation_id=?", old.ID)
			case "damaged-receipt":
				_, err = s.db.Exec("UPDATE operation_events SET safe_detail='damaged' WHERE operation_id=? AND state='SUCCEEDED'", released.Receipt.ID)
			case "other-live":
				_, err = s.db.Exec("UPDATE operations SET state='RUNNING' WHERE action='box_create' AND box_uuid='11111111-1111-4111-8111-000000000002'")
			}
			if err != nil {
				t.Fatal(err)
			}
			ro, err := OpenNetworkAuditReadOnly(strings.TrimSuffix(s.ExecArchiveDir(), ".exec-archive"))
			if err != nil {
				t.Fatal(err)
			}
			defer ro.Close()
			final := pin
			final.ACL, err = peerscope.ACLName(box.Project, p1Bridge, p1UUID)
			if err != nil {
				t.Fatal(err)
			}
			if mode == "discard-review" || mode == "discard-legacy-release" {
				if err = s.Unknown(ctx, create.ID, "VERIFYING", "POSTCONDITION_UNVERIFIED"); err != nil {
					t.Fatal(err)
				}
				d, e := ro.ReadRootDiscardCreate(ctx, box.Project, p1Bridge, create.ID, p1UUID)
				if mode == "discard-legacy-release" {
					if !errors.Is(e, ErrResourceLocked) {
						t.Fatal("legacy history passed discard review", d, e)
					}
				} else if e != nil || d.Original.Quarantine != pin || d.Original.NativeID != "a6-native-create" {
					t.Fatal("discard ledger proof", d, e)
				}
				p1AssertOriginal(t, s, create.ID, "UNKNOWN", "a6-native-create")
				p1AssertOriginal(t, s, old.ID, "UNKNOWN", rNative)
				if _, e = s.OwnedBox(ctx, box.Project, p1UUID); !errors.Is(e, ErrNotFound) {
					t.Fatal("discard observation invented ownership", e)
				}
				return
			}
			if mode == "completed-recovery" {
				if err = s.Unknown(ctx, create.ID, "VERIFYING", "FINAL_COMMIT_LOST"); err != nil {
					t.Fatal(err)
				}
				original, e := ro.ReadRootScopedCreateUnknownOriginal(ctx, create.ID, box.Project, p1Bridge)
				if e != nil || original.Quarantine != pin {
					t.Fatal("Root completed recovery read", original, e)
				}
				req, ct := a4Request(t, s, create.ID)
				p := p1CompletedProof(t, ct, "CREATE", final, ScopedLifecycleOriginalSHA256(original))
				p.ScopedLifecycle.Record.Start = false
				p.ScopedLifecycle.Record.Internet = false
				p.ScopedLifecycle.Record.BootAutostart = false
				if e = s.CheckScopedLifecycleRecovery(ctx, ct, p); e != nil {
					t.Fatal(e)
				}
				a4SettleMode(t, s, req, ct, p, true)
			} else {
				root, e := ro.ReadRootScopedCreateOriginal(ctx, create.ID, box.Project, p1Bridge)
				if mode != "normal" {
					if !errors.Is(e, ErrResourceLocked) {
						t.Fatal("unsafe history passed Root", root, e)
					}
					if e = s.FinalizeVerifiedScopedCreate(ctx, create.ID, box.Project, name, p1UUID, final); !errors.Is(e, ErrResourceLocked) {
						t.Fatal("unsafe history passed finalizer", e)
					}
					p1AssertOriginal(t, s, create.ID, "VERIFYING", "a6-native-create")
					if _, e = s.OwnedBox(ctx, box.Project, p1UUID); !errors.Is(e, ErrNotFound) {
						t.Fatal("unverified ownership", e)
					}
					return
				}
				if e != nil || root.Quarantine != pin || root.NativeID != "a6-native-create" {
					t.Fatal("Root rejected admitted Create", root, e)
				}
				if e = s.FinalizeVerifiedScopedCreate(ctx, create.ID, box.Project, name, p1UUID, final); e != nil {
					t.Fatal("finalization", e)
				}
			}
			p1AssertOriginal(t, s, create.ID, "SUCCEEDED", "a6-native-create")
			p1AssertOriginal(t, s, old.ID, "UNKNOWN", rNative)
			if b, e := s.OwnedBox(ctx, box.Project, p1UUID); e != nil || b.Name != name || b.Incarnation != p1UUID {
				t.Fatal(b, e)
			}
			nav, e := s.ReadRecoveryNavigation(ctx, box.Project, old.ID)
			if e != nil || nav.ClaimProtection != "REVIEWED_RELEASED" {
				t.Fatal(nav, e)
			}
			ledger, e := s.ReadCompleteScopedNetworkAuditLedger(ctx, box.Project, p1Bridge)
			if e != nil || len(ledger.Boxes) != 4 {
				t.Fatal(ledger, e)
			}
		})
	}
}
