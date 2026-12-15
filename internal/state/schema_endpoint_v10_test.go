package state

import (
	"bytes"
	"context"
	"database/sql"
	"errors"
	"fmt"
	"os"
	"path/filepath"
	"strings"
	"testing"

	"github.com/vanishs/boxweave/internal/endpoint"
)

func TestEndpointSchemaFreshAndFrozen(t *testing.T) {
	d, err := schemaDefinitionFor(SchemaVersion)
	if err != nil || d.fingerprint() != endpointSchemaV10Fingerprint {
		t.Fatal(d.version, err)
	}
	historical, err := schemaDefinitionFor(9)
	if err != nil || historical.fingerprint() != unknownSchemaV9Fingerprint {
		t.Fatal(err)
	}
	s := newStore(t)
	if err = s.validateExistingSchema(); err != nil {
		t.Fatal(err)
	}
	if v, err := s.Schema(context.Background()); err != nil || v != 10 {
		t.Fatal(v, err)
	}
	for _, v := range []int{8, 9} {
		for _, pair := range [][2]int{{v, SchemaVersion}, {SchemaVersion, v}, {v, 8}, {v, 9}, {8, v}, {9, v}} {
			if route, err := ForwardSchemaRoute(pair[0], pair[1]); err == nil {
				t.Fatal("pre-baseline route accepted", route)
			}
		}
	}
	if route, err := ForwardSchemaRoute(SchemaVersion, SchemaVersion); err != nil || len(route) != 0 {
		t.Fatal(route, err)
	}
}

func TestEndpointExactHistoricalRefusal(t *testing.T) {
	ctx := context.Background()
	for _, version := range []int{8, 9} {
		t.Run(fmt.Sprint(version), func(t *testing.T) {
			p := filepath.Join(t.TempDir(), "ledger.sqlite")
			if err := os.Chmod(filepath.Dir(p), 0700); err != nil {
				t.Fatal(err)
			}
			file, err := os.OpenFile(p, os.O_CREATE|os.O_EXCL|os.O_RDWR, 0600)
			if err != nil {
				t.Fatal(err)
			}
			if err = file.Close(); err != nil {
				t.Fatal(err)
			}
			d, err := schemaDefinitionFor(version)
			if err != nil {
				t.Fatal(err)
			}
			db, err := sql.Open("sqlite3", "file:"+p+"?mode=rw")
			if err != nil {
				t.Fatal(err)
			}
			for _, q := range append(d.ddl, d.indexes...) {
				if _, err = db.Exec(q); err != nil {
					t.Fatal(err)
				}
			}
			if _, err = db.Exec("INSERT INTO schema_version VALUES(?)", version); err != nil {
				t.Fatal(err)
			}
			if _, err = db.Exec("INSERT INTO cursor_secrets VALUES(1,zeroblob(32))"); err != nil {
				t.Fatal(err)
			}
			if err = db.Close(); err != nil {
				t.Fatal(err)
			}
			before, err := os.ReadFile(p)
			if err != nil {
				t.Fatal(err)
			}
			if snap, e := OpenForwardSchemaSnapshot(ctx, p, version); e == nil {
				snap.Close()
				t.Fatal("historical forward snapshot accepted")
			}
			if db, e := OpenForwardNetworkAuditReadOnly(p, version); e == nil {
				db.Close()
				t.Fatal("historical forward audit accepted")
			}
			for _, entry := range []struct {
				name string
				open func(string) (*Store, error)
			}{
				{"controller", Open}, {"recovery", OpenExistingRecovery}, {"root-audit", OpenNetworkAuditReadOnly},
			} {
				st, err := entry.open(p)
				if err == nil {
					st.Close()
					t.Fatal(entry.name, "accepted old ledger")
				}
				after, err := os.ReadFile(p)
				if err != nil || !bytes.Equal(before, after) {
					t.Fatal(entry.name, "changed old ledger", err)
				}
			}
			if snap, err := OpenDiagnosticSnapshot(ctx, p); err == nil {
				snap.Close()
				t.Fatal("diagnostic accepted old ledger")
			}
			after, err := os.ReadFile(p)
			if err != nil || !bytes.Equal(before, after) {
				t.Fatal("diagnostic changed old ledger", err)
			}
		})
	}
}

func TestEndpointClaimTypedRoundTripAndConflict(t *testing.T) {
	ctx := context.Background()
	s := newStore(t)
	for i, kind := range []endpoint.Kind{endpoint.TCP, endpoint.UDP, endpoint.Unix} {
		for j, target := range []endpoint.Kind{endpoint.TCP, endpoint.UDP, endpoint.Unix} {
			id := fmt.Sprintf("%016x%016x", 10+i*3+j, 1)
			l := endpoint.Endpoint{Type: kind, Address: "127.0.0.1", Port: 24000 + i*3 + j}
			if kind == endpoint.Unix {
				l, _ = endpoint.ManagedUnixListener(id)
			}
			c := endpoint.Endpoint{Type: target, Address: "127.0.0.1", Port: 8080}
			if target == endpoint.Unix {
				c = endpoint.Endpoint{Type: target, Path: "@app"}
			}
			pair := endpoint.Pair{Listen: l, Connect: c}
			tx, err := s.db.BeginTx(ctx, nil)
			if err != nil {
				t.Fatal(err)
			}
			err = reserveEndpointForwardTx(ctx, tx, id, "layer", "box", "incarnation", pair)
			if kind == endpoint.UDP && target != endpoint.UDP {
				_ = tx.Rollback()
				if !errors.Is(err, ErrInvalid) {
					t.Fatal("unsupported pair admitted", err)
				}
				continue
			}
			if err != nil {
				tx.Rollback()
				t.Fatal(err)
			}
			if err = tx.Commit(); err != nil {
				t.Fatal(err)
			}
			claim, err := s.GetForward(ctx, "layer", id)
			if err != nil || claim.Endpoints != pair || claim.State != "PENDING" {
				t.Fatal(claim, err)
			}

		}
	}
	// Distinct full IDs sharing a reserved native device prefix cannot
	// coexist on the same Box, even with different listeners.
	conflictID := fmt.Sprintf("%016x%016x", 10, 2)
	tx, err := s.db.BeginTx(ctx, nil)
	if err != nil {
		t.Fatal(err)
	}
	err = reserveEndpointForwardTx(ctx, tx, conflictID, "layer", "box", "incarnation", endpoint.NetworkPair("tcp", "127.0.0.1", 24999, 80))
	_ = tx.Rollback()
	if !errors.Is(err, ErrResourceLocked) {
		t.Fatal("native name collision was not reserved", err)
	}
	// A TCP wildcard conflicts with any address holding the port, even
	// if the connect protocol differs; an unrelated UDP listener does not.
	p := endpoint.NetworkPair("tcp", "0.0.0.0", 24000, 80)
	tx, err = s.db.BeginTx(ctx, nil)
	if err != nil {
		t.Fatal(err)
	}
	err = reserveEndpointForwardTx(ctx, tx, strings.Repeat("a", 32), "other", "box", "inc", p)
	_ = tx.Rollback()
	if !errors.Is(err, ErrResourceLocked) {
		t.Fatal("wildcard was not reserved", err)
	}
}

func TestEndpointSchemaRejectsInvalidSQLShapes(t *testing.T) {
	s := newStore(t)
	const sqlInsert = "INSERT INTO forward_claims(forward_id,project,box_uuid,incarnation,native_device,listen_type,listen_address,listen_port,listen_path,connect_type,connect_address,connect_port,connect_path,state) VALUES(?,'layer','box','inc','dev',?,?,?,?,?,?,?,?,'PENDING')"
	id := strings.Repeat("b", 32)
	for _, v := range [][]any{
		{"tcp", "127.0.0.1", 0, "", "tcp", "127.0.0.1", 80, ""},
		{"tcp", "127.0.0.1", 1, "/tmp/sock", "tcp", "127.0.0.1", 80, ""},
		{"unix", "", 0, "/tmp/foreign.sock", "tcp", "127.0.0.1", 80, ""},
		{"udp", "127.0.0.1", 1, "", "tcp", "127.0.0.1", 80, ""},
		{"tcp", "127.0.0.1", 1, "", "tcp", "10.0.0.2", 80, ""},
		{"tcp", "127.0.0.1", 1, "", "unix", "", 0, "relative"},
		{"tcp", "127.0.0.1", 1, "", "unix", "", 0, "/" + strings.Repeat("x", 107)},
		{"tcp", "127.0.0.1", 1, "", "unix", "", 0, "/bad\x00path"},
	} {
		if _, err := s.db.Exec(sqlInsert, append([]any{id}, v...)...); err == nil {
			t.Fatal("invalid SQL row admitted", v)
		}
	}
}
