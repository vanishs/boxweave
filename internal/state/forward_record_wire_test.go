package state

import (
	"context"
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"strings"
	"testing"
)

func TestEvolutionBaselineCreateIntentRecord(t *testing.T) {
	ctx := context.Background()
	s, r, in, pin := p1CreateFixture(t, true)
	const golden = `{"schema":2,"project":"user-1001","bridge":"incusbr-1001","name":"alpha","start":true,"internet":true,"boot_autostart":true,"cpu":1,"memory_mib":1024,"disk_gib":10,"nesting":false,"instance_options":{}}`
	var raw string
	if err := s.db.QueryRow("SELECT safe_intent FROM operations WHERE id=?", r.ID).Scan(&raw); err != nil || raw != golden {
		t.Fatal("Create intent bytes changed", err)
	}
	if err := s.Unknown(ctx, r.ID, "VERIFYING", "FINAL_COMMIT_LOST"); err != nil {
		t.Fatal(err)
	}
	tx, err := s.db.BeginTx(ctx, nil)
	if err != nil {
		t.Fatal(err)
	}
	defer tx.Rollback()
	p, err := readScopedCreateOriginalTxPhase(ctx, tx, r.ID, in.Project, in.Bridge, "UNKNOWN")
	if err != nil || p.OriginalID != r.ID || p.Quarantine != pin {
		t.Fatal("original refused", err)
	}
	body, err := json.Marshal(p)
	if err != nil {
		t.Fatal(err)
	}
	digest := sha256.Sum256(append([]byte("boxweave/scoped-lifecycle-recovery/v2\n"), body...))
	if ScopedLifecycleOriginalSHA256(p) != hex.EncodeToString(digest[:]) {
		t.Fatal("recovery digest framing changed")
	}
	if _, err = readScopedCreateOriginalTx(ctx, tx, r.ID, in.Project, in.Bridge); err == nil {
		t.Fatal("UNKNOWN gained dispatch authority")
	}
}

func TestEvolutionBaselineEndpointIntentRecord(t *testing.T) {
	ctx := context.Background()
	for _, unixListener := range []bool{false, true} {
		s, a, r := typedEndpointFixture(t, unixListener)
		listen := `{"type":"tcp","address":"127.0.0.1","port":24106}`
		if unixListener {
			listen = `{"type":"unix"}`
		}
		golden := `{"box_id":"` + a.BoxUUID + `","endpoints":{"listen":` + listen + `,"connect":{"type":"unix","path":"@app"}},"confirm_external_exposure":false}`
		var got string
		if err := s.db.QueryRow("SELECT safe_intent FROM operations WHERE id=?", r.ID).Scan(&got); err != nil || got != golden || string(a.SafeIntent) != golden {
			t.Fatal("endpoint record changed", err)
		}
		f, err := s.GetForward(ctx, a.Layer, r.ID)
		if err != nil || !matchesForwardCreateIntent(golden, f) {
			t.Fatal("baseline intent refused", err)
		}
		for _, bad := range []string{strings.Replace(golden, `"confirm_external_exposure":false`, `"confirm_external_exposure":false,"future":true`, 1), strings.Replace(golden, `"confirm_external_exposure":false`, `"confirm_external_exposure":true,"confirm_external_exposure":false`, 1)} {
			if matchesForwardCreateIntent(bad, f) {
				t.Fatal("ambiguous endpoint intent accepted")
			}
		}
	}
}
