import json, os, pathlib, re, subprocess, sys, textwrap, time
root = pathlib.Path(os.environ["DUODISCOVER_WORKTREE"])
target = root / "internal/state/dd_issues_time_check_test.go"
target.write_text(textwrap.dedent("""\
package state
import (
	"context"
	"fmt"
	"testing"
	"time"
)
func TestDuoDiscoverUnfilteredIssuesTime(t *testing.T) {
	s := newStore(t)
	tok := activityTestToken(t, s)
	ctx := context.Background()
	tx, err := s.db.BeginTx(ctx, nil)
	if err != nil { t.Fatal(err) }
	stmt, err := tx.PrepareContext(ctx, "INSERT INTO operations(id,tracking_id,request_id,layer,actor_id,token_id,key_digest,action,intent_digest,safe_intent,work_ref,agent_ref,resource_key,box_uuid,incarnation,state,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)")
	if err != nil { t.Fatal(err) }
	startSeed := time.Now().Add(-24 * time.Hour).UnixNano()
	for i := 0; i < 20000; i++ {
		id := fmt.Sprintf("%032x", i+1)
		state := "SUCCEEDED"
		if i%333 == 1 { state = "UNKNOWN" }
		if _, err = stmt.ExecContext(ctx, id, id, id, "user-1001", tok.ID, tok.ID, "key-"+id, "box_exec", id, []byte("{}"), "", "", "box:synthetic", "synthetic-box", "synthetic-gen", state, startSeed+int64(i), startSeed+int64(i)); err != nil { t.Fatal(err) }
	}
	if err = stmt.Close(); err != nil { t.Fatal(err) }
	if err = tx.Commit(); err != nil { t.Fatal(err) }
	begin := time.Now()
	for i := 0; i < 64; i++ {
		got, err := s.ReadActivity(ctx, ActivityQuery{Layer: "user-1001", Requester: tok.ID, View: "issues", Limit: 50})
		if err != nil { t.Fatal(err) }
		if got.Scope != "user-1001" { t.Fatalf("scope drift: %s", got.Scope) }
	}
	t.Logf("DD_UNFILTERED_ISSUES_64_MS=%d", time.Since(begin).Milliseconds())
}
"""))
started = time.perf_counter()
try:
    proc = subprocess.run(
        ["go", "test", "-count=1", "-v", "./internal/state", "-run", "^TestDuoDiscoverUnfilteredIssuesTime$", "-timeout", "180s"],
        cwd=root, env=dict(os.environ, CGO_ENABLED="1"), text=True, capture_output=True,
    )
finally:
    if target.exists():
        target.unlink()
text = proc.stdout + proc.stderr
matches = re.findall(r"DD_UNFILTERED_ISSUES_64_MS=([0-9]+)", text)
ok = proc.returncode == 0 and len(matches) == 1
print(json.dumps({
    "correct": ok,
    "failure_kind": None if ok else ("harness" if proc.returncode not in (0, 1) or "build failed" in text.lower() else "oracle"),
    "samples_ns": [int(matches[0]) * 1_000_000] if len(matches) == 1 else [],
    "exit": proc.returncode,
    "wall_s": round(time.perf_counter() - started, 3),
}))
sys.exit(0 if ok else 1)
