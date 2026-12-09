package control

import (
	"bytes"
	"context"
	"crypto/sha256"
	"encoding/base64"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"net/http"
	"net/http/httptest"
	"os"
	"path/filepath"
	"reflect"
	"sync"
	"testing"
	"time"

	incus "github.com/lxc/incus/v7/client"
	"github.com/lxc/incus/v7/shared/api"
	"github.com/modelcontextprotocol/go-sdk/mcp"
	"github.com/pkg/sftp"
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
	pool, err := r.VolumePool(ctx)
	if err != nil {
		t.Fatal(err)
	}
	clientNative, err := incus.ConnectIncusUnixWithContext(ctx, r.Socket, nil)
	if err != nil {
		t.Fatal(err)
	}
	clientNative = clientNative.UseProject(project)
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
	token, actor, err := st.IssueToken(ctx, time.Hour)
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
	testPR268VolumeCapacity(t, clientNative, pool, project, volume, call)
	testPR268VolumeFiles(t, ctx, st, sess, other, call, mutate)
	testPR268VolumeFileTransfer(t, sess, other, volume, call, mutate)
	testPR268VolumeFileBoundary(t, ctx, st, sess, clientNative, pool, other, call)
	const fixture = "pr268 portable volume data\n"
	// P3 file access is not part of this test; seed only our newly created
	// fixture via the same scoped native account.
	fs, err := clientNative.GetStoragePoolVolumeFileSFTP(pool, "custom", "bw-vol-"+volume)
	if err != nil {
		t.Fatal(err)
	}
	file, err := fs.Create("/fixture.txt")
	if err != nil {
		fs.Close()
		t.Fatal(err)
	}
	if _, err = io.WriteString(file, fixture); err != nil {
		file.Close()
		fs.Close()
		t.Fatal(err)
	}
	if err = file.Close(); err != nil {
		fs.Close()
		t.Fatal(err)
	}
	if err = fs.Chown("/fixture.txt", 1234, 1234); err != nil {
		fs.Close()
		t.Fatal(err)
	}
	if err = fs.Chmod("/fixture.txt", 0640); err != nil {
		fs.Close()
		t.Fatal(err)
	}
	if err = fs.Close(); err != nil {
		t.Fatal(err)
	}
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
	testPR268NativeWorkerContention(t, ctx, st, sess, r, project, actor.ID, volume, fixture, call)
	if t.Failed() {
		return
	}
	testPR268NativeInterruptedStreams(t, ctx, r, clientNative, pool, volume, backup, fixture)
	testPR268Portability(t, ctx, st, sess, clientNative, pool, volume, backup, fixture, call, mutate)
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

func testPR268Portability(t *testing.T, ctx context.Context, st *state.Store, sess *mcp.ClientSession, c incus.InstanceServer, pool, volume, backup, fixture string, call func(string, map[string]any) map[string]any, mutate func(map[string]any) string) {
	t.Helper()
	artifactMutate := func(args map[string]any) string {
		t.Helper()
		data := call("artifact_apply", args)
		id, ok := data["operation_id"].(string)
		if !ok || len(id) != 32 {
			t.Fatalf("missing Artifact original: %+v", data)
		}
		b4MCPWait(t, sess, id)
		return id
	}
	checkData := func(id string) {
		t.Helper()
		fs, err := c.GetStoragePoolVolumeFileSFTP(pool, "custom", "bw-vol-"+id)
		if err != nil {
			t.Fatal(err)
		}
		defer fs.Close()
		f, err := fs.Open("/fixture.txt")
		if err != nil {
			t.Fatal(err)
		}
		defer f.Close()
		raw, err := io.ReadAll(io.LimitReader(f, 1024))
		if err != nil || string(raw) != fixture {
			t.Fatalf("wrong restored data: %v", err)
		}
		info, err := f.Stat()
		if err != nil {
			t.Fatal(err)
		}
		stat, ok := info.Sys().(*sftp.FileStat)
		if !ok || stat.UID != 1234 || stat.GID != 1234 || info.Mode().Perm() != 0640 {
			t.Fatalf("wrong restored file metadata: %v %+v", info.Mode(), info.Sys())
		}
	}
	readArtifact := func(id, sourceBackup string) []byte {
		t.Helper()
		data := call("artifact_read", map[string]any{"mode": "detail", "artifact_id": id})
		items, ok := data["artifacts"].([]any)
		if !ok || len(items) != 1 {
			t.Fatalf("exported Artifact missing: %+v", data)
		}
		a := items[0].(map[string]any)
		if a["kind"] != "volume_backup" || a["state"] != "SEALED" || a["source_volume_id"] != volume || (sourceBackup != "" && a["source_backup_id"] != sourceBackup) || (sourceBackup == "" && a["source_backup_id"] != nil) {
			t.Fatalf("wrong Artifact provenance: %+v", a)
		}
		data = call("artifact_read", map[string]any{"mode": "read", "artifact_id": id})
		r := data["range"].(map[string]any)
		raw, err := base64.StdEncoding.DecodeString(r["content_base64"].(string))
		if err != nil || r["eof"] != true || a["sha256"] != fmt.Sprintf("%x", sha256.Sum256(raw)) || a["size"] != float64(len(raw)) {
			t.Fatalf("Artifact byte verification failed: %v", err)
		}
		t.Logf("Volume Artifact %s size=%d sha256=%x", id, len(raw), sha256.Sum256(raw))
		return raw
	}
	upload := func(raw []byte, label string) string {
		t.Helper()
		digest := fmt.Sprintf("%x", sha256.Sum256(raw))
		id := artifactMutate(map[string]any{"action": "begin", "kind": "volume_backup", "size": len(raw), "sha256": digest, "idempotency_key": "pr268-upload-begin-" + label})
		artifactMutate(map[string]any{"action": "chunk", "artifact_id": id, "offset": 0, "size": len(raw), "sha256": digest, "content_base64": base64.StdEncoding.EncodeToString(raw), "idempotency_key": "pr268-upload-chunk-" + label})
		artifactMutate(map[string]any{"action": "commit", "artifact_id": id, "idempotency_key": "pr268-upload-commit-" + label})
		return id
	}
	snapshot := mutate(map[string]any{"action": "snapshot_create", "volume_id": volume, "idempotency_key": "pr268-portable-source-snapshot"})
	direct := mutate(map[string]any{"action": "export", "volume_id": volume, "idempotency_key": "pr268-portable-direct-export"})
	raw := readArtifact(direct, "")
	named := mutate(map[string]any{"action": "export", "volume_id": volume, "backup_id": backup, "idempotency_key": "pr268-portable-named-export"})
	readArtifact(named, backup)
	uploaded := upload(raw, "direct")
	for _, tc := range []struct {
		name, artifact string
	}{
		{"named", named},
		{"uploaded", uploaded},
	} {
		id := mutate(map[string]any{"action": "import", "name": "pr268-restore-" + tc.name, "artifact_id": tc.artifact, "size_gib": 2, "description": "fresh import", "idempotency_key": "pr268-import-" + tc.name})
		if id == volume {
			t.Fatal("import adopted source")
		}
		v, _, err := c.GetStoragePoolVolume(pool, "custom", "bw-vol-"+id)
		if err != nil || v.Config["user.boxweave.volume"] != id || v.Config["size"] != "2GiB" || v.Description != "fresh import" || len(v.UsedBy) != 0 {
			t.Fatalf("new Volume metadata mismatch: %v %+v", err, v)
		}
		checkData(id)
		mutate(map[string]any{"action": "delete", "volume_id": id, "idempotency_key": "pr268-delete-import-" + tc.name})
	}
	checkData(volume)
	if _, _, err := c.GetStoragePoolVolumeSnapshot(pool, "custom", "bw-vol-"+volume, "bw-volsnap-"+snapshot); err != nil {
		t.Fatalf("source snapshot not preserved: %v", err)
	}
	mutate(map[string]any{"action": "snapshot_delete", "volume_id": volume, "snapshot_id": snapshot, "idempotency_key": "pr268-portable-snapshot-delete"})
	bad := upload([]byte("not a valid Volume archive"), "invalid")
	out := call("volume_apply", map[string]any{"action": "import", "name": "pr268-invalid-archive", "artifact_id": bad, "size_gib": 1, "idempotency_key": "pr268-invalid-archive-import"})
	id := out["operation_id"].(string)
	deadline := time.Now().Add(30 * time.Second)
	for {
		op, err := st.Get(ctx, id)
		if err != nil {
			t.Fatal(err)
		}
		if op.State == "FAILED" && op.NativeOperationID == "" {
			break
		}
		if op.State == "SUCCEEDED" || op.State == "UNKNOWN" || time.Now().After(deadline) {
			t.Fatalf("invalid archive not cleanly refused: %+v", op)
		}
		time.Sleep(50 * time.Millisecond)
	}
	if _, _, err := c.GetStoragePoolVolume(pool, "custom", "bw-vol-"+id); !api.StatusErrorCheck(err, http.StatusNotFound) {
		t.Fatalf("invalid import created a native target or absence unverified: %v", err)
	}
	for i, artifact := range []string{bad, uploaded, named, direct} {
		artifactMutate(map[string]any{"action": "delete", "artifact_id": artifact, "idempotency_key": fmt.Sprintf("pr268-portable-delete-artifact-%d", i)})
	}
	t.Log("PR268_VOLUME_PORTABILITY_NATIVE_MCP_PASS")
}

func testPR268VolumeFiles(t *testing.T, ctx context.Context, st *state.Store, sess *mcp.ClientSession, volume string, call func(string, map[string]any) map[string]any, mutate func(map[string]any) string) {
	t.Helper()
	mutate(map[string]any{"action": "file_mkdir", "volume_id": volume, "file": map[string]any{"path": "/notes"}, "idempotency_key": "pr268-file-mkdir-original"})
	const text = "one line\nsecond line\n"
	args := map[string]any{"action": "file_create", "volume_id": volume, "file": map[string]any{"path": "/notes/readme.txt", "content_text": text, "permissions": 416}, "idempotency_key": "pr268-file-create-original"}
	original := mutate(args)
	replay := call("volume_apply", args)
	if replay["operation_id"] != original || replay["duplicate"] != true {
		t.Fatalf("file replay changed original: %+v", replay)
	}
	read := func(query map[string]any) map[string]any {
		t.Helper()
		data := call("volume_list", map[string]any{"mode": "files", "volume_id": volume, "file": query})
		item, ok := data["file"].(map[string]any)
		if !ok {
			t.Fatalf("file result missing: %+v", data)
		}
		return item
	}
	for _, query := range []map[string]any{
		{"mode": "list", "path": "/"},
		{"mode": "tree", "path": "/"},
		{"mode": "stat", "path": "/notes/readme.txt"},
		{"mode": "search", "path": "/", "search_mode": "text", "query": "second"},
		{"mode": "search", "path": "/", "search_mode": "filename", "query": "readme"},
	} {
		item := read(query)
		if item["complete"] != true {
			t.Fatalf("incomplete %v: %+v", query, item)
		}
		if query["mode"] == "search" && len(item["matches"].([]any)) != 1 {
			t.Fatalf("wrong search results: %+v", item)
		}
	}
	item := read(map[string]any{"mode": "read", "path": "/notes/readme.txt", "format": "text"})
	if item["text"] != text || item["whole_file"] != true {
		t.Fatalf("wrong file bytes: %+v", item)
	}
	item = read(map[string]any{"mode": "digest", "path": "/notes/readme.txt"})
	if item["sha256"] != fmt.Sprintf("%x", sha256.Sum256([]byte(text))) || item["complete"] != true {
		t.Fatalf("wrong digest: %+v", item)
	}
	data := call("volume_apply", map[string]any{"action": "file_create", "volume_id": volume, "file": map[string]any{"path": "/notes/readme.txt", "content_text": "replacement"}, "idempotency_key": "pr268-file-no-overwrite"})
	id := data["operation_id"].(string)
	deadline := time.Now().Add(30 * time.Second)
	for {
		op, err := st.Get(ctx, id)
		if err != nil {
			t.Fatal(err)
		}
		if op.State == "FAILED" && op.ErrorClass == "SFTP_EXCLUSIVE_TARGET_EXISTS" {
			break
		}
		if op.State == "SUCCEEDED" || op.State == "UNKNOWN" || time.Now().After(deadline) {
			t.Fatalf("exclusive create not cleanly refused: %+v", op)
		}
		time.Sleep(50 * time.Millisecond)
	}
	if item = read(map[string]any{"mode": "read", "path": "/notes/readme.txt", "format": "text"}); item["text"] != text {
		t.Fatal("existing file changed")
	}
	for _, path := range []string{"/../outside", "/proc/self", "/notes/../../outside"} {
		result, err := sess.CallTool(ctx, &mcp.CallToolParams{Name: "volume_list", Arguments: map[string]any{"mode": "files", "volume_id": volume, "file": map[string]any{"mode": "read", "path": path}}})
		if err == nil && (result == nil || !result.IsError) {
			t.Fatal("invalid path accepted", path)
		}
	}
	t.Log("PR268_VOLUME_FILE_READ_CREATE_MCP_PASS")
}

func testPR268VolumeFileTransfer(t *testing.T, sess *mcp.ClientSession, source, destination string, call func(string, map[string]any) map[string]any, mutate func(map[string]any) string) {
	t.Helper()
	artifactMutate := func(args map[string]any) string {
		t.Helper()
		data := call("artifact_apply", args)
		id := data["operation_id"].(string)
		b4MCPWait(t, sess, id)
		return id
	}
	// Larger than the inline file limit; use the existing staged upload.
	payload := bytes.Repeat([]byte("pr268 synthetic transfer fixture\n"), 4096)
	digest := fmt.Sprintf("%x", sha256.Sum256(payload))
	uploaded := artifactMutate(map[string]any{"action": "begin", "kind": "file", "size": len(payload), "sha256": digest, "chunk_bytes": 65536, "idempotency_key": "pr268-file-stage-begin"})
	for i, offset := 0, 0; offset < len(payload); i++ {
		end := min(offset+65536, len(payload))
		chunk := payload[offset:end]
		artifactMutate(map[string]any{"action": "chunk", "artifact_id": uploaded, "offset": offset, "size": len(chunk), "sha256": fmt.Sprintf("%x", sha256.Sum256(chunk)), "content_base64": base64.StdEncoding.EncodeToString(chunk), "idempotency_key": fmt.Sprintf("pr268-file-stage-chunk-%d", i)})
		offset = end
	}
	artifactMutate(map[string]any{"action": "commit", "artifact_id": uploaded, "idempotency_key": "pr268-file-stage-seal"})
	mutate(map[string]any{"action": "file_import", "volume_id": source, "artifact_id": uploaded, "file": map[string]any{"path": "/notes/large.txt"}, "idempotency_key": "pr268-file-stage-publish"})
	export := mutate(map[string]any{"action": "file_export", "volume_id": source, "file": map[string]any{"path": "/notes/large.txt"}, "idempotency_key": "pr268-file-export-original"})
	data := call("artifact_read", map[string]any{"mode": "detail", "artifact_id": export})
	a := data["artifacts"].([]any)[0].(map[string]any)
	if a["kind"] != "file" || a["state"] != "SEALED" || a["source_volume_id"] != source || a["source_path"] != "/notes/large.txt" || a["sha256"] != digest || a["size"] != float64(len(payload)) {
		t.Fatalf("exported file artifact mismatch: %+v", a)
	}
	var downloaded bytes.Buffer
	for offset := int64(0); ; {
		data = call("artifact_read", map[string]any{"mode": "read", "artifact_id": export, "offset": offset, "length": 65536})
		r := data["range"].(map[string]any)
		raw, err := base64.StdEncoding.DecodeString(r["content_base64"].(string))
		if err != nil || r["sha256"] != fmt.Sprintf("%x", sha256.Sum256(raw)) {
			t.Fatalf("invalid range: %v", err)
		}
		downloaded.Write(raw)
		if r["eof"] == true {
			break
		}
		next := int64(r["next_offset"].(float64))
		if next <= offset || next > int64(len(payload)) {
			t.Fatal("invalid range continuation", next)
		}
		offset = next
	}
	if !bytes.Equal(downloaded.Bytes(), payload) {
		t.Fatal("download bytes differ")
	}
	mutate(map[string]any{"action": "file_import", "volume_id": destination, "artifact_id": export, "file": map[string]any{"path": "/copied.txt"}, "idempotency_key": "pr268-file-cross-volume-copy"})
	data = call("volume_list", map[string]any{"mode": "files", "volume_id": destination, "file": map[string]any{"mode": "digest", "path": "/copied.txt"}})
	item := data["file"].(map[string]any)
	if item["sha256"] != digest || item["complete"] != true {
		t.Fatalf("cross-volume content mismatch: %+v", item)
	}
	for i, id := range []string{uploaded, export} {
		artifactMutate(map[string]any{"action": "delete", "artifact_id": id, "idempotency_key": fmt.Sprintf("pr268-file-artifact-cleanup-%d", i)})
	}
	t.Logf("PR268_VOLUME_FILE_TRANSFER_MCP_PASS bytes=%d sha256=%s", len(payload), digest)
}

func testPR268VolumeFileBoundary(t *testing.T, ctx context.Context, st *state.Store, sess *mcp.ClientSession, c incus.InstanceServer, pool, volume string, call func(string, map[string]any) map[string]any) {
	t.Helper()
	name := "bw-vol-" + volume
	before, _, err := c.GetStoragePoolVolume(pool, "custom", name)
	if err != nil {
		t.Fatal(err)
	}
	f, err := c.GetStoragePoolVolumeFileSFTP(pool, "custom", name)
	if err != nil {
		t.Fatal(err)
	}
	if err = f.Symlink("readme.txt", "/notes/link.txt"); err != nil {
		f.Close()
		t.Fatal(err)
	}
	if err = f.Symlink("notes", "/linked-dir"); err != nil {
		f.Close()
		t.Fatal(err)
	}
	if err = f.Close(); err != nil {
		t.Fatal(err)
	}
	item := call("volume_list", map[string]any{"mode": "files", "volume_id": volume, "file": map[string]any{"mode": "stat", "path": "/notes/link.txt"}})["file"].(map[string]any)
	if item["metadata"].(map[string]any)["type"] != "symlink" {
		t.Fatal("symlink stat followed target", item)
	}
	for _, path := range []string{"/notes/link.txt", "/linked-dir/readme.txt"} {
		result, err := sess.CallTool(ctx, &mcp.CallToolParams{Name: "volume_list", Arguments: map[string]any{"mode": "files", "volume_id": volume, "file": map[string]any{"mode": "read", "path": path}}})
		if err == nil && (result == nil || !result.IsError) {
			t.Fatal("symlink traversal accepted", path)
		}
	}
	data := call("volume_apply", map[string]any{"action": "file_create", "volume_id": volume, "file": map[string]any{"path": "/linked-dir/new.txt", "content_text": "fixture"}, "idempotency_key": "pr268-file-symlink-refusal"})
	id := data["operation_id"].(string)
	deadline := time.Now().Add(30 * time.Second)
	for {
		op, err := st.Get(ctx, id)
		if err != nil {
			t.Fatal(err)
		}
		if op.State == "FAILED" && op.ErrorClass == "SFTP_VOLUME_FILE_PREFLIGHT_DENIED" {
			break
		}
		if op.State == "SUCCEEDED" || op.State == "UNKNOWN" || time.Now().After(deadline) {
			t.Fatalf("symlink ancestor not cleanly refused: %+v", op)
		}
		time.Sleep(50 * time.Millisecond)
	}
	f, err = c.GetStoragePoolVolumeFileSFTP(pool, "custom", name)
	if err != nil {
		t.Fatal(err)
	}
	_, err = f.Lstat("/notes/new.txt")
	if !errors.Is(err, os.ErrNotExist) {
		f.Close()
		t.Fatal("unexpected target after refusal", err)
	}
	if err = f.Close(); err != nil {
		t.Fatal(err)
	}
	after, _, err := c.GetStoragePoolVolume(pool, "custom", name)
	if err != nil || !reflect.DeepEqual(before.Config, after.Config) || !reflect.DeepEqual(before.UsedBy, after.UsedBy) {
		t.Fatalf("file sessions altered volume config or attachment: %v", err)
	}
	t.Log("PR268_VOLUME_FILE_SYMLINK_CONFIG_BOUNDARY_PASS")
}

func testPR268VolumeCapacity(t *testing.T, c incus.InstanceServer, pool, project, volume string, call func(string, map[string]any) map[string]any) {
	t.Helper()
	data := call("volume_list", map[string]any{"mode": "usage", "volume_id": volume})
	row := data["volumes"].([]any)[0].(map[string]any)
	if row["volume_id"] != volume || row["configured_size_bytes"] != float64(1<<30) || row["available"] != true {
		t.Fatalf("invalid capacity identity: %+v", row)
	}
	capacity := row["capacity"].(map[string]any)
	if capacity["quota_enforcement"] != "unverified" || capacity["filesystem_available_status"] != "unavailable" || capacity["consistent_snapshot"] != false {
		t.Fatalf("unsupported capacity guarantee: %+v", capacity)
	}
	s, err := c.GetStoragePoolVolumeState(pool, "custom", "bw-vol-"+volume)
	if err != nil {
		t.Fatal(err)
	}
	if s.Usage != nil && s.Usage.Total > 0 {
		u := row["usage"].(map[string]any)
		if u["total"] != float64(s.Usage.Total) || s.Usage.Used == 0 && u["used"] != nil {
			t.Fatalf("lossy volume counters: %+v", u)
		}
	}
	nativePool, err := c.GetStoragePoolResources(pool)
	if err != nil {
		t.Fatal(err)
	}
	p := capacity["pool_space"].(map[string]any)
	if p["scope"] != "shared_native_pool" || p["total_bytes"] != float64(nativePool.Space.Total) || p["used_bytes"] == float64(0) {
		t.Fatalf("pool capacity mismatch: %+v", p)
	}
	state, err := c.GetProjectState(project)
	if err != nil {
		t.Fatal(err)
	}
	disk := state.Resources["disk"]
	d := capacity["project_disk"].(map[string]any)
	if d["allocated_bytes"] != float64(disk.Usage) || disk.Usage < 2<<30 || disk.Limit == -1 && (d["limit_status"] != "not_configured" || d["limit_bytes"] != nil) {
		t.Fatalf("project allocation mismatch: %+v", d)
	}
	detail := call("volume_list", map[string]any{"mode": "detail", "volume_id": volume})["volumes"].([]any)[0].(map[string]any)
	if detail["capacity"] != nil || detail["usage_status"] != "not_requested" {
		t.Fatalf("non-usage mode triggered capacity observation: %+v", detail)
	}
	t.Logf("PR268_VOLUME_CAPACITY_MCP_PASS volume=%v pool=%v project=%v", row["usage"], p, d)
}

// interruptPR268Writer writes a real non-empty prefix to a private test file
// and then terminates the native response. A short sink failure must never be
// interpreted as a complete export. Cancel the native request as well.
type interruptPR268Writer struct {
	file    *os.File
	cancel  context.CancelFunc
	written int64
}

func (w *interruptPR268Writer) Seek(offset int64, whence int) (int64, error) {
	return w.file.Seek(offset, whence)
}

func (w *interruptPR268Writer) Write(p []byte) (int, error) {
	if w.written > 0 {
		return 0, io.ErrUnexpectedEOF
	}
	if len(p) == 0 {
		return 0, nil
	}
	n, err := w.file.Write(p[:min(len(p), 8)])
	w.written += int64(n)
	w.cancel()
	if err != nil {
		return n, err
	}
	return n, io.ErrUnexpectedEOF
}

func testPR268NativeInterruptedStreams(t *testing.T, ctx context.Context, r native.Reader, c incus.InstanceServer, pool, volume, backup, fixture string) {
	t.Helper()
	before, _, err := c.GetStoragePoolVolume(pool, "custom", "bw-vol-"+volume)
	if err != nil {
		t.Fatal(err)
	}
	b, _, err := c.GetStorageVolumeBackup(pool, before.Name, "bw-volbackup-"+backup)
	if err != nil {
		t.Fatal(err)
	}
	v := native.VolumeIdentity{ID: volume, Pool: pool, CreatedAt: before.CreatedAt.UTC().Format(time.RFC3339Nano)}
	bid := native.VolumeBackupIdentity{ID: backup, CreatedAt: b.CreatedAt.UTC().Format(time.RFC3339Nano)}
	for _, tc := range []struct {
		name   string
		export func(context.Context, *interruptPR268Writer) error
	}{
		{"direct", func(ctx context.Context, w *interruptPR268Writer) error {
			_, err := r.ExportVolumeBackup(ctx, v, nil, w)
			return err
		}},
		{"named", func(ctx context.Context, w *interruptPR268Writer) error {
			_, err := r.ExportVolumeBackup(ctx, v, &bid, w)
			return err
		}},
		{"file", func(ctx context.Context, w *interruptPR268Writer) error {
			_, err := r.VolumeFiles(v).Export(ctx, "/fixture.txt", w)
			return err
		}},
	} {
		t.Run("interrupt-"+tc.name, func(t *testing.T) {
			f, err := os.CreateTemp(t.TempDir(), "partial-")
			if err != nil {
				t.Fatal(err)
			}
			defer f.Close()
			child, cancel := context.WithTimeout(ctx, 20*time.Second)
			defer cancel()
			w := &interruptPR268Writer{file: f, cancel: cancel}
			err = tc.export(child, w)
			if err == nil || w.written <= 0 || w.written > 8 || child.Err() != context.Canceled {
				t.Fatalf("native stream interruption not observed: bytes=%d error=%v context=%v", w.written, err, child.Err())
			}
			info, err := f.Stat()
			if err != nil || info.Size() != w.written {
				t.Fatalf("partial sink evidence mismatch: %v", err)
			}
			t.Logf("PR268_NATIVE_INTERRUPTED_STREAM=%s bytes=%d", tc.name, w.written)
		})
	}
	// A fresh request is an independent read, not replay of a failed mutation.
	for _, b := range []*native.VolumeBackupIdentity{nil, &bid} {
		f, err := os.CreateTemp(t.TempDir(), "complete-")
		if err != nil {
			t.Fatal(err)
		}
		n, err := r.ExportVolumeBackup(ctx, v, b, f)
		if err != nil || n <= 8 {
			f.Close()
			t.Fatalf("fresh native archive failed after interruption: %d %v", n, err)
		}
		err = native.ValidateVolumeBackup(ctx, f, before.Name)
		closeErr := f.Close()
		if err != nil || closeErr != nil {
			t.Fatalf("fresh archive invalid: %v %v", err, closeErr)
		}
	}
	var data bytes.Buffer
	obs, err := r.VolumeFiles(v).Export(ctx, "/fixture.txt", &data)
	if err != nil || data.String() != fixture || obs.SHA256 != fmt.Sprintf("%x", sha256.Sum256([]byte(fixture))) {
		t.Fatalf("fresh file read after interruption failed: %v", err)
	}
	after, _, err := c.GetStoragePoolVolume(pool, "custom", before.Name)
	if err != nil || !reflect.DeepEqual(before.Config, after.Config) || !reflect.DeepEqual(before.UsedBy, after.UsedBy) || !before.CreatedAt.Equal(after.CreatedAt) {
		t.Fatalf("source identity/config changed: %v", err)
	}
	if _, err := r.ObserveVolumeBackup(ctx, v, bid); err != nil {
		t.Fatalf("source named backup not preserved: %v", err)
	}
	t.Log("PR268_NATIVE_INTERRUPTED_STREAMS_AND_FRESH_READS=PASS")
}

// A test-only sink pauses a real native stream after its first private-stage
// write. This makes the claim race deterministic without modifying the
// installed product, Incus or native permissions.
type pr268HeldStream struct {
	io.WriteSeeker
	ctx              context.Context
	started, release chan struct{}
	paused           bool
}

func (w *pr268HeldStream) Write(p []byte) (int, error) {
	n, err := w.WriteSeeker.Write(p)
	if n > 0 && err == nil && !w.paused {
		w.paused = true
		close(w.started)
		select {
		case <-w.release:
		case <-w.ctx.Done():
			return n, w.ctx.Err()
		}
	}
	return n, err
}

func testPR268NativeWorkerContention(t *testing.T, ctx context.Context, st *state.Store, sess *mcp.ClientSession, r native.Reader, project, actor, volume, fixture string, call func(string, map[string]any) map[string]any) {
	t.Helper()
	owned, err := st.OwnedVolume(ctx, project, volume)
	if err != nil {
		t.Fatal(err)
	}
	v := volumeIdentity(owned)
	for _, action := range []string{"volume_export", "volume_file_export"} {
		t.Run("held-"+action, func(t *testing.T) {
			in := state.VolumeIntent{VolumeID: volume}
			if action == "volume_file_export" {
				in.FilePath = "/fixture.txt"
			}
			raw, err := json.Marshal(in)
			if err != nil {
				t.Fatal(err)
			}
			a := state.Admission{Layer: project, ActorID: actor, TokenID: actor, Action: action, ResourceKey: "volume:" + volume, SafeIntent: raw, Key: "pr268-held-native-" + action, RequestID: "pr268-held-" + action}
			original, err := st.AdmitScoped(ctx, a)
			if err != nil {
				t.Fatal(err)
			}
			started, release := make(chan struct{}), make(chan struct{})
			var once sync.Once
			unblock := func() { once.Do(func() { close(release) }) }
			defer unblock()
			effect := func(child context.Context, dst io.WriteSeeker) (int64, error) {
				w := &pr268HeldStream{WriteSeeker: dst, ctx: child, started: started, release: release}
				if action == "volume_export" {
					return r.ExportVolumeBackup(child, v, nil, w)
				}
				obs, err := r.VolumeFiles(v).Export(child, "/fixture.txt", w)
				return obs.Bytes, err
			}
			w := state.Worker{Store: st, Budget: 25 * time.Second}
			if action == "volume_export" {
				err = w.SubmitVolumeExport(original.ID, effect, func(ctx context.Context, f io.ReadSeeker) error {
					return native.ValidateVolumeBackup(ctx, f, "bw-vol-"+volume)
				})
			} else {
				err = w.SubmitVolumeFileExport(original.ID, effect)
			}
			if err != nil {
				t.Fatal(err)
			}
			select {
			case <-started:
			case <-time.After(10 * time.Second):
				t.Fatal("native stream did not reach stage write")
			}
			op, err := st.Get(ctx, original.ID)
			if err != nil || op.State != "DISPATCHING" {
				t.Fatal(op, err)
			}
			for _, probe := range []mcp.CallToolParams{
				{Name: "volume_list", Arguments: map[string]any{"mode": "files", "volume_id": volume, "file": map[string]any{"mode": "stat", "path": "/fixture.txt"}}},
				{Name: "volume_apply", Arguments: map[string]any{"action": "file_create", "volume_id": volume, "file": map[string]any{"path": "/contended-" + action, "content_text": "must not be written"}, "idempotency_key": "pr268-contended-" + action}},
			} {
				result, err := sess.CallTool(ctx, &probe)
				if err != nil || result == nil || !result.IsError {
					t.Fatalf("conflict was not explicitly refused: %s %v", probe.Name, err)
				}
				raw, err := json.Marshal(result.Content)
				if err != nil || !bytes.Contains(raw, []byte("RESOURCE_BUSY")) {
					t.Fatalf("wrong conflict class: %s %s %v", probe.Name, raw, err)
				}
			}
			replay, err := st.AdmitScoped(ctx, a)
			if err != nil || !replay.Duplicate || replay.ID != original.ID || replay.State != "DISPATCHING" {
				t.Fatal(replay, err)
			}
			unblock()
			b4MCPWait(t, sess, original.ID)
			item := call("artifact_read", map[string]any{"mode": "detail", "artifact_id": original.ID})["artifacts"].([]any)[0].(map[string]any)
			if item["state"] != "SEALED" || item["source_volume_id"] != volume {
				t.Fatal(item)
			}
			if action == "volume_file_export" && item["sha256"] != fmt.Sprintf("%x", sha256.Sum256([]byte(fixture))) {
				t.Fatal(item)
			}
			got := call("volume_list", map[string]any{"mode": "files", "volume_id": volume, "file": map[string]any{"mode": "digest", "path": "/fixture.txt"}})["file"].(map[string]any)
			if got["sha256"] != fmt.Sprintf("%x", sha256.Sum256([]byte(fixture))) {
				t.Fatal(got)
			}
			del := call("artifact_apply", map[string]any{"action": "delete", "artifact_id": original.ID, "idempotency_key": "pr268-held-cleanup-" + action})
			b4MCPWait(t, sess, del["operation_id"].(string))
			t.Logf("PR268_REAL_NATIVE_WORKER_CONTENTION=PASS action=%s original=%s", action, original.ID)
		})
		if t.Failed() {
			return
		}
	}
}
