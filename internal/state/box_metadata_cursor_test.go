package state

import (
	"context"
	"strings"
	"testing"
)

func TestLabelCursorScopeAndTamper(t *testing.T) {
	s := newStore(t)
	ctx := context.Background()
	scope := MetadataListScope{Layer: "user-1001", Actor: strings.Repeat("a", 32), Status: "Running", Filter: map[string]string{"topic": "ci.v1", "project": ""}}
	id := "10000000-0000-4000-8000-000000000001"
	c, e := s.EncodeMetadataListCursor(ctx, scope, id)
	if e != nil || c == "" || strings.Contains(c, "ci.v1") {
		t.Fatal(c, e)
	}
	if got, e := s.DecodeMetadataListCursor(ctx, scope, c); e != nil || got != id {
		t.Fatal(got, e)
	}
	for _, other := range []MetadataListScope{
		{Layer: "user-1002", Actor: scope.Actor, Status: scope.Status, Filter: scope.Filter},
		{Layer: scope.Layer, Actor: strings.Repeat("b", 32), Status: scope.Status, Filter: scope.Filter},
		{Layer: scope.Layer, Actor: scope.Actor, Status: "Stopped", Filter: scope.Filter},
		{Layer: scope.Layer, Actor: scope.Actor, Status: scope.Status, Filter: map[string]string{"topic": "ciXv1", "project": ""}},
	} {
		if _, e := s.DecodeMetadataListCursor(ctx, other, c); e == nil {
			t.Fatal("cross scope accepted")
		}
	}
	for _, bad := range []string{id, c + "A", c[:len(c)/2]} {
		if _, e := s.DecodeMetadataListCursor(ctx, scope, bad); e == nil {
			t.Fatal("bad cursor accepted")
		}
	}
}
