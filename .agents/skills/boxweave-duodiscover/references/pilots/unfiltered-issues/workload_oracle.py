import json, os, pathlib, subprocess, sys, textwrap
root = pathlib.Path(os.environ["DUODISCOVER_WORKTREE"])
target = root / "internal/state/dd_unfiltered_oracle_test.go"
target.write_text(textwrap.dedent("""\
package state
import (
	"context"
	"fmt"
	"path/filepath"
	"strings"
	"testing"
	"time"
)
func TestDuoDiscoverUnfilteredIssues(t *testing.T) {
	ctx := context.Background()
	s := newStore(t)
	tok := activityTestToken(t, s)
	tx, err := s.db.BeginTx(ctx, nil)
	if err != nil { t.Fatal(err) }
	stmt, err := tx.PrepareContext(ctx, "INSERT INTO operations(id,tracking_id,request_id,layer,actor_id,token_id,key_digest,action,intent_digest,safe_intent,work_ref,agent_ref,resource_key,box_uuid,incarnation,state,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)")
	if err != nil { t.Fatal(err) }
	start := time.Now().Add(-time.Hour).UnixNano()
	for i := 0; i < 6; i++ {
		id := fmt.Sprintf("%032x", i+1)
		state := "SUCCEEDED"
		if i%2 == 1 { state = "UNKNOWN" }
		if i == 0 { state = "FAILED" }
		if _, err = stmt.ExecContext(ctx, id, id, id, "user-1001", tok.ID, tok.ID, "key-"+id, "box_exec", id, []byte("{}"), "", "", "box:synthetic", "synthetic-box", "synthetic-gen", state, start+int64(i), start+int64(i)); err != nil { t.Fatal(err) }
	}
	if err = stmt.Close(); err != nil { t.Fatal(err) }
	if err = tx.Commit(); err != nil { t.Fatal(err) }
	got, err := s.ReadActivity(ctx, ActivityQuery{Layer: "user-1001", Requester: tok.ID, View: "issues", Limit: 2})
	if err != nil { t.Fatal(err) }
	if len(got.Issues) != 2 || !got.Truncated || got.NextCursor == "" { t.Fatalf("unfiltered page: %+v", got) }
	seen := map[string]bool{}
	var order []string
	for _, issue := range got.Issues {
		if issue.State != "UNKNOWN" || issue.Reason != "UNRESOLVED_OPERATION" { t.Fatalf("lost UNKNOWN: %+v", issue) }
		if seen[issue.OperationID] { t.Fatal("duplicate unfiltered issue") }
		seen[issue.OperationID] = true
		order = append(order, issue.OperationID)
	}
	next, err := s.ReadActivity(ctx, ActivityQuery{Layer: "user-1001", Requester: tok.ID, View: "issues", Limit: 2, Cursor: got.NextCursor})
	if err != nil { t.Fatal(err) }
	for _, issue := range next.Issues {
		if seen[issue.OperationID] { t.Fatal("pagination duplicated an unfiltered issue") }
		seen[issue.OperationID] = true
	}
	if len(seen) < 3 { t.Fatalf("unfiltered UNKNOWN visibility: %v", seen) }
	foreign, err := s.ReadActivity(ctx, ActivityQuery{Layer: "foreign-layer", Requester: tok.ID, View: "issues", Limit: 2})
	if err != nil { t.Fatal(err) }
	if len(foreign.Issues) != 0 { t.Fatalf("isolation failed: %+v", foreign) }
	replay, err := s.ReadActivity(ctx, ActivityQuery{Layer: "user-1001", Requester: tok.ID, View: "issues", Limit: 2})
	if err != nil { t.Fatal(err) }
	if len(replay.Issues) != 2 || replay.Issues[0].OperationID != order[0] || replay.Issues[1].OperationID != order[1] {
		t.Fatalf("unstable unfiltered order: %+v", replay.Issues)
	}
	if len(got.History) == 0 { t.Fatal("missing History sample") }
	if got.History[0].State != "FAILED" { t.Fatalf("History sample lost FAILED: %+v", got.History) }
	orphan := "22222222-2222-4222-8222-000000000002"
	if _, err = s.db.ExecContext(ctx, "INSERT INTO network_bindings(project,box_uuid,incarnation,nic,bridge,acl,mac,ipv4,ipv6,state,observed_at) VALUES('user-1001',?,?,'eth0','bwbr0','bw-dd','02:16:3e:dd:00:01','10.24.18.201','fd43:18::c9','PINNED',1)", orphan, orphan); err != nil { t.Fatal(err) }
	orphanPage, err := s.ReadActivity(ctx, ActivityQuery{Layer: "user-1001", Requester: tok.ID, View: "issues", Limit: 50})
	if err != nil { t.Fatal(err) }
	foundOrphan := false
	for _, issue := range orphanPage.Issues {
		if issue.Reason == "NETWORK_ORPHAN_BINDING" && issue.BoxUUID == orphan { foundOrphan = true }
	}
	if !foundOrphan { t.Fatalf("missing NETWORK_ORPHAN_BINDING: %+v", orphanPage.Issues) }
	path := strings.TrimSuffix(s.ExecArchiveDir(), ".exec-archive")
	if path == "" || filepath.Base(path) != "ledger.db" { t.Fatal(path) }
	snap, err := OpenDiagnosticSnapshot(ctx, path)
	if err != nil { t.Fatal(err) }
	defer snap.Close()
	if _, err = snap.Schema(ctx); err != nil { t.Fatal("query-only diagnostic snapshot", err) }
}
"""))
try:
    proc = subprocess.run(
        ["go", "test", "-count=1", "./internal/state", "-run", "^TestDuoDiscoverUnfilteredIssues$", "-timeout", "180s"],
        cwd=root, env=dict(os.environ, CGO_ENABLED="1"), text=True, capture_output=True,
    )
finally:
    if target.exists():
        target.unlink()
ok = proc.returncode == 0
print(json.dumps({
    "correct": ok,
    "failure_kind": None if ok else "oracle",
    "exit": proc.returncode,
    "unfiltered_ok": ok,
    "query_only_ok": ok,
    "history_ok": ok,
    "network_ok": ok,
    "stdout_tail": (proc.stdout+proc.stderr)[-800:],
}))
sys.exit(0 if ok else 1)
