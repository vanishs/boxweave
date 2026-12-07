package state

import (
	"context"
	"fmt"
	"reflect"
	"testing"
	"time"
)

func TestP4OAuthClientPageAggregate(t *testing.T) {
	s := newStore(t)
	ctx := context.Background()
	now := time.Now().Unix()
	must := func(query string, args ...any) {
		t.Helper()
		if _, err := s.db.ExecContext(ctx, query, args...); err != nil {
			t.Fatal(err)
		}
	}
	ids := make([]string, 4)
	for i := range ids {
		ids[i] = fmt.Sprintf("bwc_%064x", i+1)
		must("INSERT INTO oauth_clients(id,name,redirects,created_at) VALUES(?,?,?,?)", ids[i], "fixture", "[]", now)
	}
	for i := 0; i < 3; i++ {
		must("INSERT INTO oauth_grants(id,client_id,resource,epoch,created_at,revoked) VALUES(?,?,?,?,?,?)", fmt.Sprintf("%032x", i+1), ids[0], "https://fixture.invalid/mcp", 1, now, i%2)
	}
	for i, exp := range []int64{now + 3600, now - 3600, now + 3600} {
		must("INSERT INTO oauth_pending(digest,client_id,redirect_uri,challenge,resource,state,expires_at) VALUES(?,?,?,?,?,?,?)", fmt.Sprintf("pending-%d", i), ids[1], "https://fixture.invalid/callback", "fixture", "https://fixture.invalid/mcp", "fixture", exp)
		must("INSERT INTO oauth_codes(digest,client_id,redirect_uri,challenge,resource,expires_at) VALUES(?,?,?,?,?,?)", fmt.Sprintf("code-%d", i), ids[2], "https://fixture.invalid/callback", "fixture", "https://fixture.invalid/mcp", exp)
	}
	want := []OAuthClientInventory{
		{ID: ids[0], Name: "fixture", CreatedAt: now, GrantCount: 3},
		{ID: ids[1], Name: "fixture", CreatedAt: now, PendingCount: 2},
		{ID: ids[2], Name: "fixture", CreatedAt: now, CodeCount: 2},
		{ID: ids[3], Name: "fixture", CreatedAt: now, Removable: true},
	}
	for _, limit := range []int{1, 2, 3, 4, 100} {
		var got []OAuthClientInventory
		for after := ""; ; {
			page, err := s.ListOAuthClientsPage(ctx, limit, after)
			if err != nil {
				t.Fatal(err)
			}
			if page.RegisteredTotal != 4 || page.RegistrationLimit != OAuthClientLimit || len(page.Items) > limit {
				t.Fatal("invalid page envelope", page)
			}
			got = append(got, page.Items...)
			if page.NextAfter == "" {
				break
			}
			if page.NextAfter <= after || page.NextAfter != page.Items[len(page.Items)-1].ID {
				t.Fatal("invalid cursor", page)
			}
			after = page.NextAfter
		}
		if !reflect.DeepEqual(got, want) {
			t.Fatalf("limit %d: got %+v want %+v", limit, got, want)
		}
	}
	for table, want := range map[string]int{"oauth_clients": 4, "oauth_grants": 3, "oauth_pending": 3, "oauth_codes": 3} {
		var count int
		if err := s.db.QueryRowContext(ctx, "SELECT COUNT(*) FROM "+table).Scan(&count); err != nil || count != want {
			t.Fatal("inventory changed history", table, count, err)
		}
	}
}
