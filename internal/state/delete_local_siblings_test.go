package state

import (
	"context"
	"encoding/json"
	"errors"
	"reflect"
	"testing"
)

func TestP33PinnedDeleteIndependentUnknowns(t *testing.T) {
	ctx := context.Background()
	for _, mode := range []string{"exact", "same-target", "active", "shared-update", "extra-claim", "wrong-pin", "target-forward", "missing-native-ack", "genuine-missing-ack", "missing-ack-no-dispatch-event", "new-work", "linked-child"} {
		t.Run(mode, func(t *testing.T) {
			s, first, token := n3ScopedOwnedFixture(t)
			second, e := s.OwnedBox(ctx, first.Project, "11111111-1111-4111-8111-000000000002")
			if e != nil {
				t.Fatal(e)
			}
			third, e := s.OwnedBox(ctx, first.Project, "11111111-1111-4111-8111-000000000003")
			if e != nil {
				t.Fatal(e)
			}
			target := third
			makeAdmission := func(b OwnedBox, action, key string) Admission {
				raw, _ := json.Marshal(map[string]string{"box_id": b.UUID})
				return Admission{Layer: b.Project, ActorID: token, TokenID: token, Key: "pr283-local-" + key, RequestID: key, Action: action, ResourceKey: "box:" + b.Name, BoxUUID: b.UUID, Incarnation: b.Incarnation, SafeIntent: raw}
			}
			must := func(e error) {
				t.Helper()
				if e != nil {
					t.Fatal(e)
				}
			}
			del := makeAdmission(target, "box_delete", "p33-pinned-delete")
			del.CleanupDependencies = true
			if mode == "target-forward" {
				b5ForwardFixture(t, s, del, 24106)
			}
			a := makeAdmission(first, "box_start", "p33-sibling-one")
			if mode == "same-target" {
				a = makeAdmission(target, "box_start", "p33-sibling-one")
			}
			if mode == "shared-update" {
				a.Action = "box_update"
				a.SafeIntent = []byte(`{"box_id":"` + first.UUID + `","changes":{"Internet":true}}`)
			}
			orig, e := s.AdmitScoped(ctx, a)
			must(e)
			must(s.Claim(ctx, orig.ID))
			if mode == "genuine-missing-ack" || mode == "missing-ack-no-dispatch-event" {
				must(s.Unknown(ctx, orig.ID, "DISPATCHING", "NO_NATIVE_OPERATION_RECEIPT"))
				if mode == "missing-ack-no-dispatch-event" {
					_, e = s.db.Exec("DELETE FROM operation_events WHERE operation_id=? AND state='DISPATCHING'", orig.ID)
					must(e)
				}
			} else {
				must(s.NativeAck(ctx, orig.ID, "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa"))
				if mode != "active" {
					must(s.Unknown(ctx, orig.ID, "VERIFYING", "POSTCONDITION_UNVERIFIED"))
				}
			}
			switch mode {
			case "extra-claim":
				_, e = s.db.Exec("INSERT INTO operation_resource_claims(operation_id,layer,resource_key) VALUES(?,?,?)", orig.ID, first.Project, "listener:tcp:127.0.0.1:12345")
				must(e)
			case "wrong-pin":
				_, e = s.db.Exec("UPDATE network_address_fences SET state='QUARANTINED' WHERE box_uuid=?", first.UUID)
				must(e)
			case "linked-child":
				_, e = s.db.Exec("INSERT INTO operation_resource_claims(operation_id,layer,resource_key) VALUES(?,?,?)", orig.ID, first.Project, "delete-parent:aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa")
				must(e)
			case "missing-native-ack":
				_, e = s.db.Exec("UPDATE operations SET native_operation_id='' WHERE id=?", orig.ID)
				must(e)
			}
			if mode != "exact" && mode != "new-work" && mode != "genuine-missing-ack" {
				if _, e = s.AdmitScoped(ctx, del); !errors.Is(e, ErrResourceLocked) {
					t.Fatal("unsafe cascade admitted", mode, e)
				}
				return
			}
			other, e := s.AdmitScoped(ctx, makeAdmission(second, "box_stop", "p33-sibling-two"))
			must(e)
			must(s.Claim(ctx, other.ID))
			must(s.NativeAck(ctx, other.ID, "bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb"))
			must(s.Unknown(ctx, other.ID, "VERIFYING", "POSTCONDITION_UNVERIFIED"))
			before := map[string]string{}
			for _, id := range []string{orig.ID, other.ID} {
				tx, e := s.db.BeginTx(ctx, nil)
				must(e)
				p, e := readLocalOriginalScopeTx(ctx, tx, first.Project, id, true)
				must(e)
				must(tx.Rollback())
				before[id] = p.Original.Digest
			}
			r, e := s.AdmitScoped(ctx, del)
			must(e)
			// Keep the original whole-Project exclusion, including the unknown sibling.
			if _, e = s.AdmitScoped(ctx, makeAdmission(second, "box_start", "p33-blocked-during-delete")); !errors.Is(e, ErrResourceLocked) {
				t.Fatal("project exclusion lost", e)
			}
			must(s.Claim(ctx, r.ID))
			siblings, e := s.ReadDeleteLocalSiblings(ctx, r.ID)
			must(e)
			if len(siblings) != 2 {
				t.Fatal(siblings)
			}
			if _, e = s.NextDeleteChild(ctx, r.ID, true); !errors.Is(e, ErrResourceLocked) {
				t.Fatal("stop child admitted", e)
			}
			if mode == "new-work" {
				// A stale worker/root preflight must refuse if the sibling evidence changes.
				_, e = s.db.Exec("UPDATE operations SET state='VERIFYING' WHERE id=?", orig.ID)
				must(e)
				if _, e = s.ReadDeleteLocalSiblings(ctx, r.ID); !errors.Is(e, ErrResourceLocked) {
					t.Fatal("new active work", e)
				}
				if e = s.AuthorizeCascadeFinal(ctx, r.ID); !errors.Is(e, ErrResourceLocked) {
					t.Fatal("stale final", e)
				}
				return
			}
			child, e := s.NextDeleteChild(ctx, r.ID, false)
			must(e)
			if child.Receipt.ID != "" {
				t.Fatal(child)
			}
			must(s.AuthorizeCascadeFinal(ctx, r.ID))
			must(s.NativeAck(ctx, r.ID, "cccccccc-cccc-4ccc-8ccc-cccccccccccc"))
			tx, e := s.db.BeginTx(ctx, nil)
			must(e)
			proof, e := readScopedDeleteOriginalTx(ctx, tx, r.ID, first.Project, "incusbr-1001")
			must(e)
			if !reflect.DeepEqual(proof.LocalSiblings, siblings) {
				t.Fatal("independent root proof changed")
			}
			must(tx.Rollback())
			// This fixture simulates the already verified root ACL receipt, not
			// installed-native authorization. Exercise the actual tombstone transaction.
			must(s.FinalizeVerifiedScopedDelete(ctx, r.ID, target))
			for id, digest := range before {
				tx, e := s.db.BeginTx(ctx, nil)
				must(e)
				p, e := readLocalOriginalScopeTx(ctx, tx, first.Project, id, true)
				must(e)
				must(tx.Rollback())
				if p.Original.Digest != digest || p.Original.Target.State != "UNKNOWN" || p.Original.Target.Released {
					t.Fatal("sibling changed", p)
				}
			}
			ledger, e := s.ReadCompleteScopedNetworkAuditLedger(ctx, first.Project, "incusbr-1001")
			must(e)
			if len(ledger.Boxes) != 2 || len(ledger.Retired) != 1 || ledger.Retired[0].UUID != target.UUID {
				t.Fatal(ledger)
			}
		})
	}
}
