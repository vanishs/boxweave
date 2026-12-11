package state

import (
	"context"
	"crypto/rand"
	"database/sql"
	"os"
	"path/filepath"
	"testing"
)

func historicalSchema8Fixture(t *testing.T, path string, create bool) (*Store, error) {
	t.Helper()
	if create {
		f, err := os.OpenFile(path, os.O_CREATE|os.O_EXCL|os.O_WRONLY, 0600)
		if err != nil {
			return nil, err
		}
		if err := f.Close(); err != nil {
			return nil, err
		}
	}
	db, err := sql.Open("sqlite3", "file:"+path+"?mode=rw&_foreign_keys=on&_journal_mode=WAL&_synchronous=FULL")
	if err != nil {
		return nil, err
	}
	db.SetMaxOpenConns(1)
	s := &Store{db: db}
	ok := false
	defer func() {
		if !ok {
			db.Close()
		}
	}()
	ddl, indexes := schemaV8()
	if create {
		tx, err := db.Begin()
		if err != nil {
			return nil, err
		}
		defer tx.Rollback()
		for _, q := range append(ddl, indexes...) {
			if _, err := tx.Exec(q); err != nil {
				return nil, err
			}
		}
		if _, err := tx.Exec("INSERT INTO schema_version(version) VALUES (8)"); err != nil {
			return nil, err
		}
		secret := make([]byte, 32)
		if _, err := rand.Read(secret); err != nil {
			return nil, err
		}
		if _, err := tx.Exec("INSERT INTO cursor_secrets(id,secret) VALUES(1,?)", secret); err != nil {
			return nil, err
		}
		if _, err := tx.Exec("INSERT INTO oauth_config(id,public_origin,password_hash,epoch) VALUES(1,'','',1)"); err != nil {
			return nil, err
		}
		if err := tx.Commit(); err != nil {
			return nil, err
		}
	}
	if err := validateHistoricalSchema8(s); err != nil {
		return nil, err
	}
	ok = true
	return s, nil
}

func validateHistoricalSchema8(s *Store) error {
	ddl, indexes := schemaV8()
	return validateExactSchemaContext(context.Background(), s.db, 8, ddl, indexes)
}

func newHistoricalSchema8Store(t *testing.T) *Store {
	t.Helper()
	dir := t.TempDir()
	if err := os.Chmod(dir, 0700); err != nil {
		t.Fatal(err)
	}
	s, err := historicalSchema8Fixture(t, filepath.Join(dir, "ledger.sqlite"), true)
	if err != nil {
		t.Fatal(err)
	}
	t.Cleanup(func() { s.Close() })
	return s
}
