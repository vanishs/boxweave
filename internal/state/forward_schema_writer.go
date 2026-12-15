package state

import (
	"context"
	"database/sql"
	"errors"
	"net/url"
	"os"
	"path/filepath"
	"syscall"

	"github.com/vanishs/boxweave/internal/hostlayout"
)

// ApplyForwardSchemaMigration is the fixed existing-ledger writer for the
// reviewed service-identity worker. It is NOT an authorization endpoint.
// The installed coordinator must first verify its root-owned original,
// candidate identity, exclusive lifetime/request fence and sealed witness.
// There is no ordinary Store.Open or arbitrary SQL entrypoint here.
func ApplyForwardSchemaMigration(ctx context.Context, step ForwardSchemaStep, sealed string, retained ...LocalOriginalSeal) error {
	if os.Geteuid() == 0 {
		return ErrDiagnosticUnsafe
	}
	return applyForwardSchemaMigrationExisting(ctx, hostlayout.V2Ledger, os.Geteuid(), step, sealed, retained...)
}

func forwardMigrationOwnedFile(info os.FileInfo, uid int) bool {
	if info == nil || info.Mode().Perm()&0077 != 0 {
		return false
	}
	st, ok := info.Sys().(*syscall.Stat_t)
	return ok && st.Uid == uint32(uid) && (info.IsDir() || info.Mode().IsRegular() && st.Nlink == 1)
}

// Refuse unexpected sidecar identities rather than changing ownership,
// deleting journals, replacing the main database or repairing corruption.
func forwardMigrationSidecars(path string, uid int) error {
	for _, suffix := range []string{"-wal", "-shm", "-journal"} {
		info, err := os.Lstat(path + suffix)
		if errors.Is(err, os.ErrNotExist) {
			continue
		}
		if err != nil || suffix == "-journal" || !forwardMigrationOwnedFile(info, uid) || !info.Mode().IsRegular() {
			return ErrDiagnosticUnsafe
		}
	}
	return nil
}

func applyForwardSchemaMigrationExisting(ctx context.Context, path string, uid int, step ForwardSchemaStep, sealed string, retained ...LocalOriginalSeal) error {
	return productionSchemaCatalog().applyExisting(ctx, path, uid, step, sealed, retained...)
}

func (c schemaMigrationCatalog) applyExisting(ctx context.Context, path string, uid int, step ForwardSchemaStep, sealed string, retained ...LocalOriginalSeal) error {
	route, err := c.route(step.From, step.To)
	if err != nil || len(route) != 1 || route[0] != step || !scopedPeerSHA(sealed) {
		return ErrInvalid
	}
	if uid != os.Geteuid() {
		return ErrDiagnosticUnsafe
	}
	parent, file, err := inspectNetworkAuditIdentity(path)
	if err != nil || !forwardMigrationOwnedFile(parent, uid) || !forwardMigrationOwnedFile(file, uid) {
		return ErrDiagnosticUnsafe
	}
	if err := forwardMigrationSidecars(path, uid); err != nil {
		return err
	}
	// Reuse the inode-pinned existing-file connector. The URI is fixed and
	// mode=rw cannot create a new DB. BEGIN IMMEDIATE reserves the sole
	// writer; synchronous FULL and foreign keys are connection settings.
	uri := (&url.URL{Scheme: "file", Path: path, RawQuery: "mode=rw&_busy_timeout=5000&_foreign_keys=on&_synchronous=FULL&_txlock=immediate"}).String()
	connector, err := pinNetworkAuditConnector(path, uri, parent, file)
	if err != nil {
		return ErrDiagnosticUnsafe
	}
	defer connector.close()
	db := sql.OpenDB(connector)
	db.SetMaxOpenConns(1)
	defer db.Close()
	tx, err := db.BeginTx(ctx, nil)
	if err != nil {
		return err
	}
	defer tx.Rollback()
	var mode string
	var syncMode int
	if err := tx.QueryRowContext(ctx, "PRAGMA journal_mode").Scan(&mode); err != nil || mode != "wal" {
		return ErrDiagnosticInvalid
	}
	if err := tx.QueryRowContext(ctx, "PRAGMA synchronous").Scan(&syncMode); err != nil || syncMode != 2 {
		return ErrDiagnosticInvalid
	}
	if err := c.applyTx(ctx, tx, step, sealed, retained...); err != nil {
		return err
	}
	if err := connector.verifyIdentity(); err != nil {
		return ErrDiagnosticUnsafe
	}
	if err := tx.Commit(); err != nil {
		return err
	}
	if err := db.Close(); err != nil {
		return err
	}
	// A commit without acknowledgement is intentionally resumable; these
	// checks never try to roll the committed schema back to the old version.
	if err := connector.verifyIdentity(); err != nil {
		return ErrDiagnosticUnsafe
	}
	if err := forwardMigrationSidecars(path, uid); err != nil {
		return err
	}
	after, err := os.Lstat(filepath.Dir(path))
	if err != nil || !os.SameFile(parent, after) {
		return ErrDiagnosticUnsafe
	}
	return nil
}
