package state

import (
	"context"
	"encoding/json"
	"strings"
	"testing"
)

func TestMaintenanceLocalImpactIntent(t *testing.T) {
	const uuid = "11111111-1111-4111-8111-111111111111"
	for _, tc := range []struct {
		action, raw string
		want        MaintenanceImpact
	}{
		{"box_start", `{"box_id":"` + uuid + `"}`, ImpactBoxLocal},
		{"box_restart", `{"box_id":"` + uuid + `"}`, ImpactBoxLocal},
		{"box_stop", `{"box_id":"` + uuid + `","timeout_seconds":30}`, ImpactBoxLocal},
		{"box_stop", `{"box_id":"` + uuid + `","force":true}`, ImpactBoxLocal},
		{"box_stop", `{"box_id":"` + uuid + `","force":true,"timeout_seconds":30}`, ImpactUnproven},
		{"box_stop", `{"box_id":"` + uuid + `","force":false}`, ImpactUnproven},
		{"box_start", `{"box_id":"` + uuid + `","timeout_seconds":30}`, ImpactUnproven},
		{"box_stop", `{"box_id":"` + uuid + `","timeout_seconds":601}`, ImpactUnproven},
		{"box_start", `{"box_id":"` + uuid + `","force":true}`, ImpactUnproven},
		{"box_start", `{"box_id":"foreign"}`, ImpactUnproven},
		{"box_delete", `{"box_id":"` + uuid + `"}`, ImpactUnproven},
		{"box_update", `{"box_id":"` + uuid + `","changes":{"Description":"x","Description":"y"}}`, ImpactUnproven},
		{"box_peer_set", `{"box_id":"` + uuid + `"}`, ImpactUnproven},
		{"box_update", `{"box_id":"` + uuid + `","changes":{"Description":"local"}}`, ImpactBoxLocal},
		{"box_update", `{"box_id":"` + uuid + `","changes":{"UserMetadata":{"set":{"project":"bw"}}}}`, ImpactBoxLocal},
		{"box_update", `{"box_id":"` + uuid + `","changes":{"UserMetadata":{"set":{"boxweave.create_operation":"x"}}}}`, ImpactUnproven},
		{"box_update", `{"box_id":"` + uuid + `","changes":{"Options":{"boot.autostart":false}}}`, ImpactBoxLocal},
		{"box_update", `{"box_id":"` + uuid + `","changes":{"GPUDevices":[]}}`, ImpactUnproven},
		{"box_update", `{"box_id":"` + uuid + `","changes":{"Internet":true}}`, ImpactUnproven},
		{"box_update", `{"box_id":"` + uuid + `","changes":{"DiskGiB":50}}`, ImpactUnproven},
		{"box_update", `{"box_id":"` + uuid + `","changes":{"Options":{"security.privileged":true}}}`, ImpactUnproven},
		{"box_exec", `{"box_id":"` + uuid + `","guest_command_digest":"` + strings.Repeat("a", 64) + `","timeout_ms":0}`, ImpactBoxLocal},
		{"box_exec", `{"box_id":"` + uuid + `","guest_command_digest":"` + strings.Repeat("b", 64) + `","timeout_ms":5000,"mode":"attached"}`, ImpactBoxLocal},
		{"box_exec", `{"box_id":"` + uuid + `","guest_command_digest":"` + strings.Repeat("c", 64) + `","timeout_ms":5000,"mode":"recorded"}`, ImpactUnproven},
		{"box_exec", `{"box_id":"foreign","guest_command_digest":"` + strings.Repeat("d", 64) + `","timeout_ms":0}`, ImpactUnproven},
	} {
		if got := maintenanceLocalIntent(tc.action, []byte(tc.raw), uuid); got != tc.want {
			t.Errorf("%s %s: %s want %s", tc.action, tc.raw, got, tc.want)
		}
	}
}
func TestMaintenanceLocalOriginalLedgerProof(t *testing.T) {
	ctx := context.Background()
	for _, action := range []string{"box_start", "box_stop", "box_restart", "box_update", "box_delete"} {
		t.Run(action, func(t *testing.T) {
			s, b, token := n3ScopedOwnedFixture(t)
			var raw []byte
			if action == "box_update" {
				raw, _ = json.Marshal(map[string]any{"box_id": b.UUID, "changes": map[string]any{"Description": "local"}})
			} else {
				raw, _ = json.Marshal(map[string]string{"box_id": b.UUID})
			}
			orig, e := s.AdmitScoped(ctx, Admission{Layer: b.Project, ActorID: token, TokenID: token, Key: "local-impact-original", RequestID: "local", Action: action, ResourceKey: "box:" + b.Name, BoxUUID: b.UUID, Incarnation: b.Incarnation, SafeIntent: raw})
			if e != nil {
				t.Fatal(e)
			}
			if e = s.Claim(ctx, orig.ID); e != nil {
				t.Fatal(e)
			}
			if e = s.NativeAck(ctx, orig.ID, rNative); e != nil {
				t.Fatal(e)
			}
			if e = s.Unknown(ctx, orig.ID, "VERIFYING", "POSTCONDITION_UNVERIFIED"); e != nil {
				t.Fatal(e)
			}
			snap := &DiagnosticSnapshot{store: s}
			p, e := snap.ReadMaintenanceLocalOriginal(ctx, b.Project, orig.ID)
			if action == "box_delete" {
				if e == nil {
					t.Fatal("shared ownership mutation accepted")
				}
				return
			}
			if e != nil || p.Impact != ImpactBoxLocal {
				t.Fatal(p, e)
			}
			seal := LocalOriginalSeal{orig.ID, p.Original.Digest}
			if _, e = snap.ForwardUpgradeDigest(ctx); e == nil {
				t.Fatal("ordinary unreviewed digest accepted UNKNOWN")
			}
			before, e := snap.ForwardUpgradeDigestRetainingLocal(ctx, b.Project, []LocalOriginalSeal{seal})
			if e != nil || len(before) != 64 {
				t.Fatal(before, e)
			}
			if _, e = snap.ForwardUpgradeDigestRetainingLocal(ctx, b.Project, []LocalOriginalSeal{{orig.ID, strings.Repeat("a", 64)}}); e == nil {
				t.Fatal("stale review accepted")
			}
			if _, e = snap.ForwardUpgradeDigestRetainingLocal(ctx, b.Project, []LocalOriginalSeal{seal, seal}); e == nil {
				t.Fatal("duplicate review accepted")
			}
			after, e := snap.ForwardUpgradeDigestRetainingLocal(ctx, b.Project, []LocalOriginalSeal{seal})
			if e != nil || before != after {
				t.Fatal(after, e)
			}
			p, e = snap.ReadMaintenanceLocalOriginal(ctx, b.Project, orig.ID)
			if e != nil || p.Original.Digest != seal.SHA256 || p.Original.Target.State != "UNKNOWN" || len(p.Original.Claims) != 1 {
				t.Fatal("history changed", p, e)
			}
			// A second, conflicting native claim must not be filtered out.
			if _, e = s.db.Exec("UPDATE operation_resource_claims SET resource_key='delete-project:'||layer WHERE operation_id=?", orig.ID); e != nil {
				t.Fatal(e)
			}
			if _, e = snap.ReadMaintenanceLocalOriginal(ctx, b.Project, orig.ID); e == nil {
				t.Fatal("global claim accepted")
			}
		})
	}
}

func TestMaintenanceLocalMultipleOriginals(t *testing.T) {
	ctx := context.Background()
	s, first, token := n3ScopedOwnedFixture(t)
	second, err := s.OwnedBox(ctx, first.Project, "11111111-1111-4111-8111-000000000002")
	if err != nil {
		t.Fatal(err)
	}
	third, err := s.OwnedBox(ctx, first.Project, "11111111-1111-4111-8111-000000000003")
	if err != nil {
		t.Fatal(err)
	}
	admit := func(b OwnedBox, action, nativeID string) (Receipt, Admission) {
		t.Helper()
		raw, _ := json.Marshal(map[string]string{"box_id": b.UUID})
		a := Admission{Layer: b.Project, ActorID: token, TokenID: token, Key: "multiple-" + b.Name, RequestID: "multiple-" + b.Name, Action: action, ResourceKey: "box:" + b.Name, BoxUUID: b.UUID, Incarnation: b.Incarnation, SafeIntent: raw}
		rec, e := s.AdmitScoped(ctx, a)
		if e != nil {
			t.Fatal(e)
		}
		if e = s.Claim(ctx, rec.ID); e != nil {
			t.Fatal(e)
		}
		if e = s.NativeAck(ctx, rec.ID, nativeID); e != nil {
			t.Fatal(e)
		}
		if e = s.Unknown(ctx, rec.ID, "VERIFYING", "POSTCONDITION_UNVERIFIED"); e != nil {
			t.Fatal(e)
		}
		return rec, a
	}
	a, original := admit(first, "box_start", "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa")
	b, _ := admit(second, "box_restart", "bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb")
	snap := &DiagnosticSnapshot{store: s}
	seals := []LocalOriginalSeal{}
	for _, r := range []Receipt{a, b} {
		p, e := snap.ReadMaintenanceLocalOriginal(ctx, first.Project, r.ID)
		if e != nil || p.Impact != ImpactBoxLocal {
			t.Fatal(p, e)
		}
		seals = append(seals, LocalOriginalSeal{r.ID, p.Original.Digest})
	}
	before, e := snap.ForwardUpgradeDigestRetainingLocal(ctx, first.Project, seals)
	if e != nil || len(before) != 64 {
		t.Fatal(before, e)
	}
	for _, subset := range [][]LocalOriginalSeal{seals[:1], seals[1:]} {
		if _, e := snap.ForwardUpgradeDigestRetainingLocal(ctx, first.Project, subset); e == nil {
			t.Fatal("incomplete set accepted")
		}
	}
	reversed := []LocalOriginalSeal{seals[1], seals[0]}
	after, e := snap.ForwardUpgradeDigestRetainingLocal(ctx, first.Project, reversed)
	if e != nil || after != before {
		t.Fatal("set order changed ledger digest", after, e)
	}
	replay, e := s.AdmitScoped(ctx, original)
	if e != nil || replay.ID != a.ID {
		t.Fatal("original replay changed", replay, e)
	}
	// A third owned Box is independent; an unproven operation on it remains
	// a maintenance blocker, even when the first two seals are exact.
	_, _ = admit(third, "box_delete", "cccccccc-cccc-4ccc-8ccc-cccccccccccc")
	if _, e = snap.ForwardUpgradeDigestRetainingLocal(ctx, first.Project, seals); e == nil {
		t.Fatal("unreviewed destructive original ignored")
	}
	for _, seal := range seals {
		p, e := snap.ReadMaintenanceLocalOriginal(ctx, first.Project, seal.ID)
		if e != nil || p.Original.Digest != seal.SHA256 || p.Original.Target.State != "UNKNOWN" || len(p.Original.Claims) != 1 {
			t.Fatal("original changed", p, e)
		}
	}
}
