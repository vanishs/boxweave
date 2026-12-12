package state

import (
	"errors"
	"testing"
)

// All writes below are confined to the source fixture's temporary database.
func TestP51UnknownFixtureCreateLineage(t *testing.T) {
	for _, mode := range []string{"valid", "wrong-create", "wrong-actor", "wrong-token", "other-store", "missing-create-event", "missing-create-claim", "foreign-fence", "missing-native-receipt"} {
		t.Run(mode, func(t *testing.T) {
			ctx := t.Context()
			s, box, token := n3ScopedOwnedFixtureWithStore(t, newHistoricalSchema8Store(t))
			migrateUnknownFixture(t, s)
			a := unknownPowerAdmission(box, token, "p51-fixture-enrollment-test")
			p := unknownSourceFixturePermit(t, s, a)
			switch mode {
			case "wrong-create":
				p.createID = "11111111111111111111111111111111"
			case "wrong-actor":
				p.actorID = "11111111111111111111111111111111"
			case "wrong-token":
				p.tokenID = "11111111111111111111111111111111"
			case "other-store":
				p.store = newStore(t)
			case "missing-create-event":
				_, e := s.db.Exec("DELETE FROM operation_events WHERE operation_id=? AND state='SUCCEEDED'", p.createID)
				mustUnknownTest(t, e)
			case "missing-create-claim":
				_, e := s.db.Exec("DELETE FROM operation_resource_claims WHERE operation_id=? AND resource_key LIKE 'create-pin:%'", p.createID)
				mustUnknownTest(t, e)
			case "foreign-fence":
				_, e := s.db.Exec("UPDATE network_address_fences SET operation_id=(SELECT id FROM operations WHERE action='box_create' AND id!=? LIMIT 1) WHERE operation_id=?", p.createID, p.createID)
				mustUnknownTest(t, e)
			case "missing-native-receipt":
				_, e := s.db.Exec("UPDATE operations SET native_operation_id='' WHERE id=?", p.createID)
				mustUnknownTest(t, e)
			}
			r, e := s.injectCLIUnknown(ctx, a, p, "TEST_ENROLLMENT")
			if mode == "valid" {
				mustUnknownTest(t, e)
				if r.State != "UNKNOWN" || r.NativeOperationID != "" {
					t.Fatal(r)
				}
				return
			}
			if !errors.Is(e, ErrResourceLocked) && !errors.Is(e, ErrInvalid) {
				t.Fatal("unexpected admission", r, e)
			}
			var count int
			mustUnknownTest(t, s.db.QueryRow("SELECT count(*) FROM operations WHERE key_digest=?", digest(a.Key)).Scan(&count))
			if count != 0 {
				t.Fatal("refused admission created an original")
			}
		})
	}
}
