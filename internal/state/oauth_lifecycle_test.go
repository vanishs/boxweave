package state

import (
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"path/filepath"
	"strings"
	"sync"
	"testing"
	"time"
)

func TestOAuthRegistrationCapacityAtomic(t *testing.T) {
	ctx := context.Background()
	s := newStore(t)
	for i := 0; i < OAuthClientLimit-1; i++ {
		if _, err := s.db.ExecContext(ctx, "INSERT INTO oauth_clients(id,name,redirects,created_at) VALUES(?,?,?,0)", fmt.Sprintf("fixture-%03d", i), "fixture", "[]"); err != nil {
			t.Fatal(err)
		}
	}
	other, err := Open(filepath.Join(filepath.Dir(s.ExecArchiveDir()), "ledger.db"))
	if err != nil {
		t.Fatal(err)
	}
	defer other.Close()
	start := make(chan struct{})
	results := make(chan error, 12)
	var wg sync.WaitGroup
	for i := 0; i < 12; i++ {
		store := s
		if i%2 == 1 {
			store = other
		}
		wg.Add(1)
		go func() {
			defer wg.Done()
			<-start
			_, e := store.RegisterOAuthClient(ctx, "candidate", []string{testOAuthRedirect})
			results <- e
		}()
	}
	close(start)
	wg.Wait()
	close(results)
	var accepted, refused int
	for e := range results {
		switch {
		case e == nil:
			accepted++
		case errors.Is(e, ErrOAuthClientCapacity):
			refused++
		default:
			t.Fatalf("unexpected admission: %v", e)
		}
	}
	var count int
	if err := s.db.QueryRowContext(ctx, "SELECT COUNT(*) FROM oauth_clients").Scan(&count); err != nil || count != OAuthClientLimit || accepted != 1 || refused != 11 {
		t.Fatalf("count=%d accepted=%d refused=%d err=%v", count, accepted, refused, err)
	}
}

func TestOAuthLocalInventoryPagination(t *testing.T) {
	ctx := context.Background()
	s, client, pending, verifier, _, redirect, password := oauthFixture(t)
	code, _, _, err := s.ApproveOAuth(ctx, pending, password)
	if err != nil {
		t.Fatal(err)
	}
	pair, err := s.ExchangeOAuth(ctx, client, redirect, code, verifier, testOAuthOrigin+"/mcp")
	if err != nil {
		t.Fatal(err)
	}
	now := time.Now().Unix()
	var epoch int
	if err = s.db.QueryRowContext(ctx, "SELECT epoch FROM oauth_config WHERE id=1").Scan(&epoch); err != nil {
		t.Fatal(err)
	}
	for i := 0; i < 101; i++ {
		if _, err = s.db.ExecContext(ctx, "INSERT INTO oauth_grants(id,client_id,resource,epoch,created_at) VALUES(?,?,?,?,?)", fmt.Sprintf("%032x", i), client, testOAuthOrigin+"/mcp", epoch, now-1000+int64(i)); err != nil {
			t.Fatal(err)
		}
	}
	raw, manual, err := s.IssueToken(ctx, time.Hour)
	if err != nil {
		t.Fatal(err)
	}
	_, expired, err := s.IssueToken(ctx, time.Hour)
	if err != nil {
		t.Fatal(err)
	}
	_, revoked, err := s.IssueToken(ctx, time.Hour)
	if err != nil {
		t.Fatal(err)
	}
	if _, err = s.db.ExecContext(ctx, "UPDATE credentials SET expires_at=? WHERE id=?", now-1, expired.ID); err != nil {
		t.Fatal(err)
	}
	if err = s.RevokeToken(ctx, revoked.ID); err != nil {
		t.Fatal(err)
	}
	seen := map[string]OAuthGrantInventory{}
	for after := ""; ; {
		p, e := s.ListOAuthGrantsPage(ctx, 20, after)
		if e != nil {
			t.Fatal(e)
		}
		for _, v := range p.Items {
			if _, exists := seen[v.ID]; exists {
				t.Fatal("duplicate inventory row")
			}
			seen[v.ID] = v
		}
		b, e := json.Marshal(p)
		if e != nil {
			t.Fatal(e)
		}
		for _, secret := range []string{raw, pair.Access, pair.Refresh, DigestToken(pair.Access), DigestToken(pair.Refresh)} {
			if strings.Contains(string(b), secret) {
				t.Fatal("secret in local grant inventory")
			}
		}
		if p.NextAfter == "" {
			break
		}
		if p.NextAfter <= after {
			t.Fatal("nonadvancing page")
		}
		after = p.NextAfter
	}
	if len(seen) != 102 || seen[pair.GrantID].Status != "ACCESS_VALID" || !seen[pair.GrantID].RefreshValid || seen[fmt.Sprintf("%032x", 0)].Status != "EXPIRED" {
		t.Fatal("incomplete or incorrect grant inventory")
	}
	if _, err = s.db.ExecContext(ctx, "UPDATE credentials SET expires_at=? WHERE id IN (SELECT token_id FROM oauth_access WHERE grant_id=?)", now-1, pair.GrantID); err != nil {
		t.Fatal(err)
	}
	p, e := s.ListOAuthGrantsPage(ctx, 100, "")
	if e != nil {
		t.Fatal(e)
	}
	// Query the actual grant explicitly by walking the small fixed fixture.
	for p.NextAfter != "" {
		p, e = s.ListOAuthGrantsPage(ctx, 100, p.NextAfter)
		if e != nil {
			t.Fatal(e)
		}
	}
	// Verify state transitions regardless of lexical position.
	check := func(want string) {
		t.Helper()
		for after := ""; ; {
			p, e := s.ListOAuthGrantsPage(ctx, 100, after)
			if e != nil {
				t.Fatal(e)
			}
			for _, v := range p.Items {
				if v.ID == pair.GrantID {
					if v.Status != want {
						t.Fatalf("want %s got %s", want, v.Status)
					}
					return
				}
			}
			if p.NextAfter == "" {
				t.Fatal("missing grant")
			}
			after = p.NextAfter
		}
	}
	check("REFRESH_ONLY")
	if err = s.RevokeOAuthGrant(ctx, pair.GrantID); err != nil {
		t.Fatal(err)
	}
	check("REVOKED")
	manuals := map[string]string{}
	for after := ""; ; {
		p, e := s.ListBearerPage(ctx, 1, after)
		if e != nil {
			t.Fatal(e)
		}
		for _, v := range p.Items {
			manuals[v.ID] = v.Status
		}
		if p.NextAfter == "" {
			break
		}
		after = p.NextAfter
	}
	if len(manuals) != 3 || manuals[manual.ID] != "ACCESS_VALID" || manuals[expired.ID] != "EXPIRED" || manuals[revoked.ID] != "REVOKED" {
		t.Fatal("incorrect bearer inventory")
	}
	if _, err = s.ListOAuthGrantsPage(ctx, 101, ""); !errors.Is(err, ErrOAuthInvalid) {
		t.Fatal("unbounded page accepted")
	}
	if _, err = s.ListBearerPage(ctx, 10, "invalid"); !errors.Is(err, ErrOAuthInvalid) {
		t.Fatal("malformed cursor accepted")
	}
}

func TestOAuthUnusedClientRetirement(t *testing.T) {
	ctx := context.Background()
	s, client, pending, verifier, _, redirect, password := oauthFixture(t)
	if err := s.RemoveUnusedOAuthClient(ctx, client); !errors.Is(err, ErrOAuthClientInUse) {
		t.Fatal("live pending removal was not refused", err)
	}
	code, _, _, err := s.ApproveOAuth(ctx, pending, password)
	if err != nil {
		t.Fatal(err)
	}
	if err = s.RemoveUnusedOAuthClient(ctx, client); !errors.Is(err, ErrOAuthClientInUse) {
		t.Fatal("live code removal was not refused", err)
	}
	pair, err := s.ExchangeOAuth(ctx, client, redirect, code, verifier, testOAuthOrigin+"/mcp")
	if err != nil {
		t.Fatal(err)
	}
	if err = s.RevokeOAuthGrant(ctx, pair.GrantID); err != nil {
		t.Fatal(err)
	}
	if err = s.RemoveUnusedOAuthClient(ctx, client); !errors.Is(err, ErrOAuthClientInUse) {
		t.Fatal("retained revoked grant removal was not refused", err)
	}
	unused, err := s.RegisterOAuthClient(ctx, "unused", []string{redirect})
	if err != nil {
		t.Fatal(err)
	}
	for i := 2; i < OAuthClientLimit; i++ {
		if _, err = s.db.ExecContext(ctx, "INSERT INTO oauth_clients(id,name,redirects,created_at) VALUES(?,?,?,0)", fmt.Sprintf("bwc_%064x", i), "fixture", "[]"); err != nil {
			t.Fatal(err)
		}
	}
	p, err := s.ListOAuthClientsPage(ctx, 100, "")
	if err != nil || p.RegisteredTotal != OAuthClientLimit || p.NextAfter == "" {
		t.Fatal("capacity inventory", err)
	}
	seen := map[string]OAuthClientInventory{}
	for {
		for _, v := range p.Items {
			seen[v.ID] = v
		}
		if p.NextAfter == "" {
			break
		}
		p, err = s.ListOAuthClientsPage(ctx, 100, p.NextAfter)
		if err != nil {
			t.Fatal(err)
		}
	}
	if len(seen) != OAuthClientLimit || !seen[unused].Removable || seen[client].Removable {
		t.Fatal("wrong client eligibility")
	}
	if _, err = s.RegisterOAuthClient(ctx, "full", []string{redirect}); !errors.Is(err, ErrOAuthClientCapacity) {
		t.Fatal("expected full capacity", err)
	}
	if _, err = s.db.ExecContext(ctx, "INSERT INTO oauth_pending(digest,client_id,redirect_uri,challenge,resource,state,expires_at) VALUES(?,?,?,?,?,?,?)", "expired-fixture", unused, redirect, "fixture", testOAuthOrigin+"/mcp", "fixture", time.Now().Unix()-1); err != nil {
		t.Fatal(err)
	}
	if err = s.RemoveUnusedOAuthClient(ctx, unused); err != nil {
		t.Fatal(err)
	}
	if err = s.RemoveUnusedOAuthClient(ctx, unused); !errors.Is(err, ErrNotFound) {
		t.Fatal("missing exact ID not refused", err)
	}
	if _, err = s.RegisterOAuthClient(ctx, "recovered", []string{redirect}); err != nil {
		t.Fatal("capacity not recovered", err)
	}
	var grants int
	if err = s.db.QueryRowContext(ctx, "SELECT COUNT(*) FROM oauth_grants WHERE id=?", pair.GrantID).Scan(&grants); err != nil || grants != 1 {
		t.Fatal("grant history lost", err)
	}
}

func TestOAuthRateRefusalsDoNotAccumulate(t *testing.T) {
	s := newStore(t)
	ctx := context.Background()
	for i := 0; i < 20; i++ {
		err := s.rateOAuth(ctx, "consent", 5)
		if i < 5 && err != nil || i >= 5 && !errors.Is(err, ErrOAuthRateLimited) {
			t.Fatalf("attempt %d: %v", i, err)
		}
	}
	var count int
	if err := s.db.QueryRowContext(ctx, "SELECT COUNT(*) FROM oauth_attempts").Scan(&count); err != nil || count != 5 {
		t.Fatalf("retained attempts=%d err=%v", count, err)
	}
}

func TestOAuthRefreshDoesNotRewriteRevokedAccessHistory(t *testing.T) {
	ctx := context.Background()
	s, client, pending, verifier, _, redirect, password := oauthFixture(t)
	code, _, _, err := s.ApproveOAuth(ctx, pending, password)
	if err != nil {
		t.Fatal(err)
	}
	first, err := s.ExchangeOAuth(ctx, client, redirect, code, verifier, testOAuthOrigin+"/mcp")
	if err != nil {
		t.Fatal(err)
	}
	second, err := s.RefreshOAuth(ctx, first.Refresh, client, testOAuthOrigin+"/mcp")
	if err != nil {
		t.Fatal(err)
	}
	if _, err = s.db.ExecContext(ctx, "CREATE TRIGGER refuse_rewrite_revoked BEFORE UPDATE ON credentials WHEN OLD.revoked!=0 BEGIN SELECT RAISE(ABORT,'historical row rewritten'); END"); err != nil {
		t.Fatal(err)
	}
	third, err := s.RefreshOAuth(ctx, second.Refresh, client, testOAuthOrigin+"/mcp")
	if err != nil {
		t.Fatal(err)
	}
	if third.GrantID != first.GrantID {
		t.Fatal("Actor changed")
	}
	if _, err = s.VerifyToken(ctx, third.Access); err != nil {
		t.Fatal(err)
	}
	if _, err = s.RefreshOAuth(ctx, first.Refresh, client, testOAuthOrigin+"/mcp"); !errors.Is(err, ErrOAuthInvalid) {
		t.Fatal("old refresh not rejected", err)
	}
	if _, err = s.VerifyToken(ctx, third.Access); !errors.Is(err, ErrRevoked) {
		t.Fatal("replay did not revoke successor", err)
	}
}
