package state

import (
	"context"
	"errors"
	"strings"
	"testing"
	"time"
)

func TestC2ResourceHistory(t *testing.T) {
	ctx := context.Background()
	s := newStore(t)
	_, a, e := s.IssueToken(ctx, time.Hour)
	if e != nil {
		t.Fatal(e)
	}
	box := "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa"
	other := "bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb"
	img := strings.Repeat("c", 32)
	add := func(layer, action, uuid, intent, key string) Receipt {
		// Seed the historical read fixture directly: this is not a mutation-admission test.
		id, e := newID()
		if e != nil {
			t.Fatal(e)
		}
		now := time.Now().UnixNano()
		_, e = s.db.ExecContext(ctx, `INSERT INTO operations(id,tracking_id,request_id,layer,actor_id,token_id,key_digest,action,intent_digest,safe_intent,box_uuid,incarnation,state,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)`, id, id, key, layer, a.ID, a.ID, digest(key), action, digest(intent), []byte(intent), uuid, uuid, "ADMITTED", now, now)
		r := Receipt{ID: id}
		if e != nil {
			t.Fatal(e)
		}
		return r
	}
	first := add("L0", "box_create", "", `{"clone_source_id":"`+box+`","clone_snapshot_id":"`+img+`"}`, "c2-typed-relation-001")
	second := add("L0", "box_exec", box, `{}`, "c2-typed-relation-002")
	add("L0", "test", other, `{"clone_source_id":"`+box+`","clone_snapshot_id":"`+img+`"}`, "c2-typed-relation-003")
	add("L1", "box_exec", box, `{}`, "c2-typed-relation-004")
	q := OperationQuery{Layer: "L0", Requester: a.ID, BoxID: box, Limit: 1}
	p, e := s.ListOperations(ctx, q)
	if e != nil || len(p.Operations) != 1 || p.Operations[0].ID != first.ID || p.NextCursor == "" {
		t.Fatalf("first %+v %v", p, e)
	}
	q.Cursor = p.NextCursor
	p, e = s.ListOperations(ctx, q)
	if e != nil || len(p.Operations) != 1 || p.Operations[0].ID != second.ID || p.NextCursor != "" {
		t.Fatalf("second %+v %v", p, e)
	}
	q.BoxID = other
	if _, e = s.ListOperations(ctx, q); !errors.Is(e, ErrInvalid) {
		t.Fatal("cross-filter cursor", e)
	}
	p, e = s.ListOperations(ctx, OperationQuery{Layer: "L0", Requester: a.ID, ResourceType: "snapshot", ResourceID: img})
	if e != nil || len(p.Operations) != 1 || p.Operations[0].ID != first.ID {
		t.Fatalf("snapshot %+v %v", p, e)
	}
	r, e := s.GetScopedOperation(ctx, "L0", a.ID, first.ID)
	if e != nil || len(r.Resources) != 2 {
		t.Fatalf("refs %+v %v", r, e)
	}
	for _, ref := range r.Resources {
		if ref.Role == "created" {
			t.Fatal("pending create presented as created")
		}
	}
}
