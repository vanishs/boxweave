package state

import (
	"context"
	"encoding/json"
	"errors"
	"testing"
)

func TestRenameOwnedBoxAndNamePrefix(t *testing.T) {
	ctx := context.Background()
	s, box, token := n3ScopedOwnedFixture(t)
	if err := s.RenameOwnedBox(ctx, box, "n3-renamed"); err != nil {
		t.Fatal(err)
	}
	got, err := s.OwnedBox(ctx, box.Project, box.UUID)
	if err != nil || got.Name != "n3-renamed" || got.UUID != box.UUID || got.Incarnation != box.Incarnation {
		t.Fatal(got, err)
	}
	if _, err = s.OwnedByName(ctx, box.Project, box.Name); !errors.Is(err, ErrNotFound) {
		t.Fatal("old name still reserved", err)
	}
	if _, err = s.OwnedByName(ctx, box.Project, "n3-renamed"); err != nil {
		t.Fatal(err)
	}
	if err = s.RenameOwnedBox(ctx, box, "n3-again"); !errors.Is(err, ErrState) {
		t.Fatal("stale old name rewrite accepted", err)
	}

	intent, _ := json.Marshal(map[string]string{"box_id": box.UUID, "name": "n3-history-2"})
	if _, err = s.AdmitScoped(ctx, Admission{Layer: box.Project, ActorID: token, TokenID: token, Key: "rename-collision", RequestID: "rename", Action: "box_rename", ResourceKey: "box:n3-renamed", ResourceKeys: []string{"box:n3-history-2"}, BoxUUID: box.UUID, Incarnation: box.Incarnation, SafeIntent: intent}); !errors.Is(err, ErrOwnedName) {
		t.Fatal("rename onto live name accepted", err)
	}
	intent, _ = json.Marshal(map[string]string{"box_id": box.UUID, "name": "n3-fresh"})
	if _, err = s.AdmitScoped(ctx, Admission{Layer: box.Project, ActorID: token, TokenID: token, Key: "rename-missing-claim", RequestID: "rename", Action: "box_rename", ResourceKey: "box:n3-renamed", BoxUUID: box.UUID, Incarnation: box.Incarnation, SafeIntent: intent}); !errors.Is(err, ErrInvalid) {
		t.Fatal("rename without new-name claim accepted", err)
	}
	ok, err := s.AdmitScoped(ctx, Admission{Layer: box.Project, ActorID: token, TokenID: token, Key: "rename-fresh-original", RequestID: "rename", Action: "box_rename", ResourceKey: "box:n3-renamed", ResourceKeys: []string{"box:n3-fresh"}, BoxUUID: box.UUID, Incarnation: box.Incarnation, SafeIntent: intent})
	if err != nil || ok.Action != "box_rename" {
		t.Fatal(ok, err)
	}

	rows, next, err := s.ListOwnedBoxesFiltered(ctx, box.Project, "", 10, "", "n3-h")
	if err != nil || len(rows) != 2 || next != "" {
		t.Fatal(rows, next, err)
	}
	rows, _, err = s.ListOwnedBoxesFiltered(ctx, box.Project, "", 10, "", "n3-ren")
	if err != nil || len(rows) != 1 || rows[0].Name != "n3-renamed" {
		t.Fatal(rows, err)
	}
	if _, _, err = s.ListOwnedBoxesFiltered(ctx, box.Project, "", 10, "n3-renamed", "n3-"); !errors.Is(err, ErrInvalid) {
		t.Fatal("name and prefix combined", err)
	}
}

func TestRecoveryBoxResourceMatchesRename(t *testing.T) {
	uuid := rUUID
	intent := `{"box_id":"` + uuid + `","name":"after"}`
	old := RecoveryTarget{Action: "box_rename", Resource: "box:before", Name: "before", UUID: uuid, SafeIntent: intent}
	if !RecoveryBoxResourceMatches(old) {
		t.Fatal(old)
	}
	neu := old
	neu.Name = "after"
	if !RecoveryBoxResourceMatches(neu) {
		t.Fatal(neu)
	}
	bad := old
	bad.Name = "other"
	if RecoveryBoxResourceMatches(bad) {
		t.Fatal(bad)
	}
	plain := RecoveryTarget{Action: "box_stop", Resource: "box:before", Name: "after"}
	if RecoveryBoxResourceMatches(plain) {
		t.Fatal("non-rename still requires ledger name match")
	}
	plain.NameLineageOK = true
	if !RecoveryBoxResourceMatches(plain) {
		t.Fatal("verified rename chain should keep historical resource keys recoverable")
	}
}
