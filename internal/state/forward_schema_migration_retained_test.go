package state

import (
	"database/sql"
	"strings"
	"testing"
)

func TestP4bMigrationRetainsExactLocalSet(t *testing.T) {
	ctx := t.Context()
	s, first, token := n3ScopedOwnedFixtureWithStore(t, newHistoricalSchema8Store(t))
	second, e := s.OwnedBox(ctx, first.Project, "11111111-1111-4111-8111-000000000002")
	mustUnknownTest(t, e)
	originals := []Admission{unknownPowerAdmission(first, token, "p4b-local-original-first"), unknownPowerAdmission(second, token, "p4b-local-original-second")}
	for _, a := range originals {
		r, e := s.AdmitScoped(ctx, a)
		mustUnknownTest(t, e)
		mustUnknownTest(t, s.Claim(ctx, r.ID))
		mustUnknownTest(t, s.Unknown(ctx, r.ID, "DISPATCHING", "NO_NATIVE_OPERATION_RECEIPT"))
	}
	route, e := historicalSchemaCatalog().route(8, 9)
	mustUnknownTest(t, e)
	var seals []LocalOriginalSeal
	mustUnknownTest(t, labelTx(t, s, func(tx *sql.Tx) error {
		local, create, e := readProjectRepairCandidatesTx(ctx, tx, first.Project, "")
		if e != nil {
			return e
		}
		if create != "" || len(local) != 2 {
			t.Fatal(local, create)
		}
		for _, p := range local {
			seals = append(seals, LocalOriginalSeal{p.Original.Target.ID, p.Original.Digest})
		}
		return nil
	}))
	snap := &DiagnosticSnapshot{store: s}
	if _, e = historicalSchemaCatalog().snapshotDigest(ctx, snap, route[0], 8); e == nil {
		t.Fatal("unreviewed migration accepted")
	}
	if _, e = historicalSchemaCatalog().snapshotDigest(ctx, snap, route[0], 8, seals[:1]...); e == nil {
		t.Fatal("incomplete seal set accepted")
	}
	forged := append([]LocalOriginalSeal(nil), seals...)
	forged[0].SHA256 = strings.Repeat("f", 64)
	if _, e = historicalSchemaCatalog().snapshotDigest(ctx, snap, route[0], 8, forged...); e == nil {
		t.Fatal("forged seal accepted")
	}
	third, e := s.OwnedBox(ctx, first.Project, "11111111-1111-4111-8111-000000000003")
	mustUnknownTest(t, e)
	shared := unknownPowerAdmission(third, token, "p4b-unreviewed-shared-original")
	shared.Action = "box_update"
	shared.SafeIntent = []byte(`{"box_id":"` + third.UUID + `","changes":{"Internet":true}}`)
	pending, e := s.AdmitScoped(ctx, shared)
	mustUnknownTest(t, e)
	if _, e = historicalSchemaCatalog().snapshotDigest(ctx, snap, route[0], 8, seals...); e == nil {
		t.Fatal("mixed live/shared work accepted")
	}
	mustUnknownTest(t, s.CancelQueued(ctx, first.Project, pending.ID))
	sealed, e := historicalSchemaCatalog().snapshotDigest(ctx, snap, route[0], 8, seals...)
	mustUnknownTest(t, e)
	if len(sealed) != 64 {
		t.Fatal(sealed)
	}
	mustUnknownTest(t, labelTx(t, s, func(tx *sql.Tx) error { return historicalSchemaCatalog().applyTx(ctx, tx, route[0], sealed, seals...) }))
	after, e := historicalSchemaCatalog().snapshotDigest(ctx, snap, route[0], 9, seals...)
	mustUnknownTest(t, e)
	if after != sealed {
		t.Fatal("migration changed sealed logical witness")
	}
	mustUnknownTest(t, labelTx(t, s, func(tx *sql.Tx) error { return historicalSchemaCatalog().applyTx(ctx, tx, route[0], sealed, seals...) }))
	// Reverse the exact product edge while retaining the same two legacy
	// originals and claims. No typed adjuncts are present.
	down, e := historicalSchemaCatalog().route(9, 8)
	mustUnknownTest(t, e)
	reverseSeal, e := historicalSchemaCatalog().snapshotDigest(ctx, snap, down[0], 9, seals...)
	mustUnknownTest(t, e)
	if reverseSeal != sealed {
		t.Fatal("reverse preservation witness changed")
	}
	mustUnknownTest(t, labelTx(t, s, func(tx *sql.Tx) error {
		return historicalSchemaCatalog().applyTx(ctx, tx, down[0], reverseSeal, seals...)
	}))
	mustUnknownTest(t, labelTx(t, s, func(tx *sql.Tx) error {
		return historicalSchemaCatalog().applyTx(ctx, tx, down[0], reverseSeal, seals...)
	}))
	for _, a := range originals {
		r, e := s.AdmitScoped(ctx, a)
		mustUnknownTest(t, e)
		if !r.Duplicate || r.State != "UNKNOWN" || r.NativeOperationID != "" {
			t.Fatal(r)
		}
		nav, e := s.ReadRecoveryNavigation(ctx, first.Project, r.ID)
		mustUnknownTest(t, e)
		if nav.ClaimProtection != "RETAINED" || nav.UnknownIncident == nil || nav.UnknownIncident.Source != "LEGACY_UNSPECIFIED" {
			t.Fatal(nav)
		}
		a.Key += "-new"
		if _, e = s.AdmitScoped(ctx, a); e == nil {
			t.Fatal("retained protection lifted")
		}
	}
}
