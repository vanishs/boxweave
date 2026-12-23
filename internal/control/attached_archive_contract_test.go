package control

import (
	"context"
	"encoding/json"
	"net/http"
	"os"
	"path/filepath"
	"testing"
	"time"

	"github.com/modelcontextprotocol/go-sdk/mcp"
	"github.com/vanishs/boxweave/internal/state"
)

func TestAttachedArchiveFailureKeepsVerifiedExitAndReportsMissingOutput(t *testing.T) {
	ctx, cancel := context.WithTimeout(context.Background(), 20*time.Second)
	defer cancel()
	dir := t.TempDir()
	if err := os.Chmod(dir, 0700); err != nil {
		t.Fatal(err)
	}
	st, err := state.Open(filepath.Join(dir, "store.sqlite"))
	if err != nil {
		t.Fatal(err)
	}
	defer st.Close()
	raw, token, err := st.IssueToken(ctx, time.Hour)
	if err != nil {
		t.Fatal(err)
	}
	boxID := "b2c122c0-a9f4-4a2f-a63e-3982247e359e"
	rec, err := st.AdmitScoped(ctx, state.Admission{
		Layer: "bw-test", ActorID: token.ActorID, TokenID: token.ID,
		Key: "attached-archive-missing-001", RequestID: "attached-archive",
		Action: "box_exec", SafeIntent: []byte(`{"mode":"attached"}`),
		BoxUUID: boxID, Incarnation: boxID, ResourceKey: "box:already-removed",
	})
	if err != nil {
		t.Fatal(err)
	}
	exit := 0
	if err = st.SaveExecOutput(ctx, rec.ID, state.AttachedExecPath(rec.ID, "stdout"), state.AttachedExecPath(rec.ID, "stderr"), &exit); err != nil {
		t.Fatal(err)
	}
	if err = st.Claim(ctx, rec.ID); err != nil {
		t.Fatal(err)
	}
	if err = st.NativeAck(ctx, rec.ID, "11111111-2222-3333-4444-555555555555"); err != nil {
		t.Fatal(err)
	}
	if err = st.Verified(ctx, rec.ID); err != nil {
		t.Fatal(err)
	}
	svc := &Service{Store: st}
	svc.captureAttachedArchive(ctx, rec.ID)
	server := activityMCPServer(st)
	defer server.Close()
	client, err := activityMCPClient(ctx, server.URL, &http.Client{Transport: bearerTransport{base: http.DefaultTransport, token: raw}})
	if err != nil {
		t.Fatal(err)
	}
	defer client.Close()
	reply, err := client.CallTool(ctx, &mcp.CallToolParams{Name: "operation_output_get", Arguments: map[string]any{"operation_id": rec.ID, "stream": "stdout"}})
	if err != nil || reply == nil || reply.IsError {
		t.Fatalf("output read: %+v %v", reply, err)
	}
	encoded, err := json.Marshal(reply.StructuredContent)
	if err != nil {
		t.Fatal(err)
	}
	var got operationOutputResult
	if err = json.Unmarshal(encoded, &got); err != nil {
		t.Fatal(err)
	}
	if got.ExitCode == nil || *got.ExitCode != 0 || got.Availability != "unavailable" || got.UnavailableReason != "ATTACHED_OUTPUT_MISSING" {
		t.Fatalf("verified exit and missing output not distinguished: %+v", got)
	}
}
