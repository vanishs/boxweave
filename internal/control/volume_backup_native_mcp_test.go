package control

import (
	"context"
	"fmt"
	"net/http"
	"net/http/httptest"
	"os"
	"path/filepath"
	"testing"
	"time"

	"github.com/modelcontextprotocol/go-sdk/mcp"
	"github.com/vanishs/boxweave/internal/native"
	"github.com/vanishs/boxweave/internal/state"
)

// Opt-in: run only on a disposable Incus host as its existing scoped,
// non-admin service user. A fresh private ledger exercises the real tool
// handlers and worker without changing an installed controller.
func TestPR268VolumeBackupNativeMCP(t *testing.T) {
	if os.Getenv("BOXWEAVE_PR268_NATIVE_LAB") != "1" {
		t.Skip("disposable native Volume backup MCP fixture only")
	}
	if os.Geteuid() == 0 {
		t.Fatal("requires the existing non-admin Incus user")
	}
	ctx, cancel := context.WithTimeout(context.Background(), 2*time.Minute)
	defer cancel()
	project := fmt.Sprintf("user-%d", os.Getuid())
	r := native.Reader{Socket: "/var/lib/incus/unix.socket.user", Project: project}
	if _, err := r.VolumePool(ctx); err != nil {
		t.Fatal(err)
	}
	dir, err := os.MkdirTemp("", "pr268-volume-ledger-")
	if err != nil {
		t.Fatal(err)
	}
	t.Cleanup(func() {
		if t.Failed() {
			t.Logf("Retained test ledger for original inspection: %s", dir)
			return
		}
		if err := os.RemoveAll(dir); err != nil {
			t.Error(err)
		}
	})
	st, err := state.Open(filepath.Join(dir, "controller.sqlite"))
	if err != nil {
		t.Fatal(err)
	}
	defer st.Close()
	token, _, err := st.IssueToken(ctx, time.Hour)
	if err != nil {
		t.Fatal(err)
	}
	svc := &Service{Store: st, Native: r, BuildVersion: "pr268-native-mcp-test", BuildCommit: "source-exact"}
	srv := httptest.NewUnstartedServer(svc.Handler())
	svc.Listener = srv.Listener.Addr().String()
	srv.Start()
	defer srv.Close()
	client := mcp.NewClient(&mcp.Implementation{Name: "pr268-native-client", Version: "1"}, nil)
	sess, err := client.Connect(ctx, &mcp.StreamableClientTransport{
		Endpoint: srv.URL + "/mcp", HTTPClient: &http.Client{Transport: bearerTransport{base: http.DefaultTransport, token: token}},
		DisableStandaloneSSE: true, MaxRetries: -1,
	}, nil)
	if err != nil {
		t.Fatal(err)
	}
	defer sess.Close()
	call := func(name string, args map[string]any) map[string]any {
		t.Helper()
		result, err := sess.CallTool(ctx, &mcp.CallToolParams{Name: name, Arguments: args})
		return b4MCPData(t, result, err)
	}
	mutate := func(args map[string]any) string {
		t.Helper()
		data := call("volume_apply", args)
		id, ok := data["operation_id"].(string)
		if !ok || len(id) != 32 {
			t.Fatalf("missing original receipt: %+v", data)
		}
		t.Logf("%s original=%s", args["action"], id)
		b4MCPWait(t, sess, id)
		return id
	}
	volume := mutate(map[string]any{"action": "create", "name": "pr268-native-mcp", "size_gib": 1, "idempotency_key": "pr268-native-volume-create"})
	other := mutate(map[string]any{"action": "create", "name": "pr268-native-other", "size_gib": 1, "idempotency_key": "pr268-native-other-create"})
	expiry := time.Now().UTC().Add(24 * time.Hour).Truncate(time.Second).Format(time.RFC3339)
	create := map[string]any{"action": "backup_create", "volume_id": volume, "expires_at": expiry, "idempotency_key": "pr268-native-backup-create"}
	backup := mutate(create)
	replay := call("volume_apply", create)
	if replay["operation_id"] != backup || replay["duplicate"] != true {
		t.Fatalf("exact replay did not return original: %+v", replay)
	}
	for _, args := range []map[string]any{
		{"mode": "backups", "volume_id": volume},
		{"mode": "backups", "volume_id": volume, "backup_id": backup},
	} {
		data := call("volume_list", args)
		items, ok := data["backups"].([]any)
		if !ok || len(items) != 1 {
			t.Fatalf("backup listing: %+v", data)
		}
		item, ok := items[0].(map[string]any)
		if !ok || item["backup_id"] != backup || item["volume_id"] != volume || item["available"] != true {
			t.Fatalf("wrong backup identity: %+v", items[0])
		}
		obs, ok := item["observation"].(map[string]any)
		if !ok || obs["volume_only"] != true || obs["optimized_storage"] != false || obs["observed_expires_at"] != expiry {
			t.Fatalf("wrong observed backup metadata: %+v", item)
		}
	}
	result, err := sess.CallTool(ctx, &mcp.CallToolParams{Name: "volume_apply", Arguments: map[string]any{
		"action": "backup_delete", "volume_id": other, "backup_id": backup, "idempotency_key": "pr268-native-wrong-parent",
	}})
	if err == nil && (result == nil || !result.IsError) {
		t.Fatal("wrong-parent backup delete was admitted")
	}
	// A fresh parent deletion must not remove an existing native backup.
	result, err = sess.CallTool(ctx, &mcp.CallToolParams{Name: "volume_apply", Arguments: map[string]any{
		"action": "delete", "volume_id": volume, "idempotency_key": "pr268-native-dependent-delete",
	}})
	if err == nil && result != nil && !result.IsError {
		data := b4MCPData(t, result, nil)
		id, ok := data["operation_id"].(string)
		if !ok {
			t.Fatalf("missing dependent delete original: %+v", data)
		}
		t.Logf("dependent delete original=%s", id)
		deadline := time.Now().Add(30 * time.Second)
		for {
			op, err := st.Get(ctx, id)
			if err != nil {
				t.Fatal(err)
			}
			if op.State == "FAILED" {
				break
			}
			if op.State == "SUCCEEDED" || op.State == "UNKNOWN" || time.Now().After(deadline) {
				t.Fatalf("parent dependency not cleanly refused: %+v", op)
			}
			time.Sleep(50 * time.Millisecond)
		}
	}
	data := call("volume_list", map[string]any{"mode": "backups", "volume_id": volume, "backup_id": backup})
	items, ok := data["backups"].([]any)
	if !ok || len(items) != 1 || items[0].(map[string]any)["available"] != true {
		t.Fatalf("backup not preserved: %+v", data)
	}
	mutate(map[string]any{"action": "backup_delete", "volume_id": volume, "backup_id": backup, "idempotency_key": "pr268-native-backup-delete"})
	data = call("volume_list", map[string]any{"mode": "backups", "volume_id": volume})
	items, ok = data["backups"].([]any)
	if !ok || len(items) != 0 {
		t.Fatalf("deleted backup remains listed: %+v", data)
	}
	mutate(map[string]any{"action": "delete", "volume_id": volume, "idempotency_key": "pr268-native-volume-delete"})
	mutate(map[string]any{"action": "delete", "volume_id": other, "idempotency_key": "pr268-native-other-delete"})
	t.Log("PR268_VOLUME_BACKUP_NATIVE_MCP_PASS")
}
