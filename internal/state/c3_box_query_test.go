package state

import (
	"context"
	"testing"
)

func TestC3BoxNameAndPeerScopedPages(t *testing.T) {
	ctx := context.Background()
	s := newStore(t)
	const project = "user-1001"
	ids := []string{"10000000-0000-4000-8000-000000000001", "10000000-0000-4000-8000-000000000002", "10000000-0000-4000-8000-000000000003"}
	for i, id := range ids {
		if e := s.RegisterOwnedBox(ctx, id, project, []string{"alpha", "beta", "gamma"}[i], id); e != nil {
			t.Fatal(e)
		}
	}
	foreign := "10000000-0000-4000-8000-000000000004"
	if e := s.RegisterOwnedBox(ctx, foreign, "foreign", "beta", foreign); e != nil {
		t.Fatal(e)
	}
	rows, next, e := s.ListOwnedBoxesNamed(ctx, project, "", 1, "beta")
	if e != nil || len(rows) != 1 || rows[0].UUID != ids[1] || next != "" {
		t.Fatal(rows, next, e)
	}
	// Synthetic ledger-only direction fixture, not native ACL proof.
	for _, target := range ids[1:] {
		if _, e = s.db.ExecContext(ctx, `INSERT INTO peer_grants(project,source_uuid,source_incarnation,target_uuid,target_incarnation,desired,status) VALUES(?,?,?,?,?,1,'CONFIRMED')`, project, ids[0], ids[0], target, target); e != nil {
			t.Fatal(e)
		}
	}
	peers, cursor, e := s.ListBoxPeerDirections(ctx, project, ids[0], "", 1)
	if e != nil || len(peers) != 1 || peers[0].TargetBoxID != ids[1] || cursor == "" {
		t.Fatal(peers, cursor, e)
	}
	peers, cursor, e = s.ListBoxPeerDirections(ctx, project, ids[0], cursor, 1)
	if e != nil || len(peers) != 1 || peers[0].TargetBoxID != ids[2] || cursor != "" {
		t.Fatal(peers, cursor, e)
	}
	peers, cursor, e = s.ListBoxPeerDirections(ctx, project, ids[1], "", 1)
	if e != nil || len(peers) != 1 || peers[0].SourceBoxID != ids[0] || cursor != "" {
		t.Fatal(peers, cursor, e)
	}
	peers, cursor, e = s.ListBoxPeerDirections(ctx, "foreign", ids[0], "", 1)
	if e != nil || len(peers) != 0 || cursor != "" {
		t.Fatal(peers, cursor, e)
	}
}
