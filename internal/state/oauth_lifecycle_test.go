package state

import (
	"context"
	"errors"
	"fmt"
	"path/filepath"
	"sync"
	"testing"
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
