package control

import (
	"context"
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"net/http"
	"os"
	"path/filepath"
	"strings"
	"testing"
	"time"

	"github.com/modelcontextprotocol/go-sdk/mcp"
	"github.com/vanishs/boxweave/internal/state"
)

func TestP4StageCapacityWire(t *testing.T) {
	st, ts, token, _ := fixture(t)
	ctx, cancel := context.WithTimeout(context.Background(), 15*time.Second)
	defer cancel()
	sess, e := activityMCPClient(ctx, ts.URL, &http.Client{Transport: bearerTransport{base: http.DefaultTransport, token: token}})
	if e != nil {
		t.Fatal(e)
	}
	defer sess.Close()
	call := func(name string, args map[string]any) map[string]any {
		t.Helper()
		r, e := sess.CallTool(ctx, &mcp.CallToolParams{Name: name, Arguments: args})
		if e != nil || r == nil || r.IsError {
			t.Fatal(name, r, e)
		}
		return b4MCPData(t, r, e)
	}
	status := func() state.StageCapacityReport {
		t.Helper()
		data := call("host_status", map[string]any{})
		if data["stage_capacity_status"] != "OBSERVED" {
			t.Fatal(data)
		}
		raw, e := json.Marshal(data["stage_capacity"])
		if e != nil {
			t.Fatal(e)
		}
		var c state.StageCapacityReport
		if e = json.Unmarshal(raw, &c); e != nil {
			t.Fatal(e)
		}
		return c
	}
	before := status()
	if before.Artifacts.Scope != "PROJECT" || before.Artifacts.ReservedObjects != 0 || before.Artifacts.AvailableBytes == nil || before.FileTransfers.Scope != "CONTROLLER" {
		t.Fatal(before)
	}
	h := sha256.Sum256([]byte("data"))
	args := map[string]any{"action": "begin", "kind": "image", "size": 4, "sha256": hex.EncodeToString(h[:]), "idempotency_key": "p4-capacity-original-key"}
	first := call("artifact_apply", args)
	id := first["operation_id"].(string)
	b4MCPWait(t, sess, id)
	after := status()
	if after.Artifacts.ReservedObjects != 1 || after.Artifacts.ReservedBytes != 4 || after.Artifacts.AvailableBytes == nil {
		t.Fatal(after)
	}
	path := strings.TrimSuffix(st.ExecArchiveDir(), ".exec-archive") + ".artifact-stage"
	moved := path + ".fixture"
	if e = os.Rename(path, moved); e != nil {
		t.Fatal(e)
	}
	defer func() { _ = os.Remove(path); _ = os.Rename(moved, path) }()
	if e = os.Symlink(filepath.Dir(path), path); e != nil {
		t.Fatal(e)
	}
	args["idempotency_key"] = "p4-capacity-refused-key"
	result, e := sess.CallTool(ctx, &mcp.CallToolParams{Name: "artifact_apply", Arguments: args})
	if e != nil || result == nil || !result.IsError {
		t.Fatal("unsafe alias accepted", result, e)
	}
	raw, e := json.Marshal(result.Meta["io.boxweave.error"])
	if e != nil {
		t.Fatal(e)
	}
	var f ToolFailure
	if e = json.Unmarshal(raw, &f); e != nil || f.Code != "STAGE_FILESYSTEM_UNVERIFIED" || f.Admission != "NOT_ADMITTED" || f.Next.Tool != "host_status" {
		t.Fatal(f, e, string(raw))
	}
	args["idempotency_key"] = "p4-capacity-original-key"
	duplicate := call("artifact_apply", args)
	if duplicate["operation_id"] != id || duplicate["duplicate"] != true {
		t.Fatal(duplicate)
	}
	after = status()
	if after.Artifacts.ReservedObjects != 1 || after.Artifacts.AvailableBytes != nil || after.Artifacts.FilesystemStatus != "UNVERIFIED" {
		t.Fatal(after)
	}
}

func TestP4StageCapacityErrorsAndNavigation(t *testing.T) {
	for _, tc := range []struct {
		err            error
		code, category string
	}{
		{state.ErrStageReservationCapacity, "STAGE_RESERVATION_CAPACITY", "CAPACITY"},
		{state.ErrStageSpaceLow, "STAGE_FILESYSTEM_SPACE_LOW", "CAPACITY"},
		{state.ErrStageSpaceUnverified, "STAGE_FILESYSTEM_UNVERIFIED", "NATIVE_PRECONDITION"},
	} {
		f := newToolFailure("artifact_apply", tc.err)
		if f.Code != tc.code || f.Category != tc.category || f.Admission != "NOT_ADMITTED" || f.Next.Tool != "host_status" {
			t.Fatal(f)
		}
	}
	c := state.StageCapacity{MaxBytes: 10, MaxObjects: 2, ReservedBytes: 1, ReservedObjects: 1, FilesystemStatus: "OBSERVED"}
	s := HostStatus{Ready: true, StageCapacity: &state.StageCapacityReport{Artifacts: c, FileTransfers: c}}
	if s.CapacityNeedsReview() {
		t.Fatal(s)
	}
	s.StageCapacity.Artifacts.ReservedBytes = 10
	if !s.CapacityNeedsReview() || !s.Ready {
		t.Fatal(s)
	}
	s.StageCapacity.Artifacts = c
	s.StageCapacity.FileTransfers.FilesystemStatus = "UNVERIFIED"
	if !s.CapacityNeedsReview() || !s.Ready {
		t.Fatal(s)
	}
}

func TestPremergeUnverifiedStageCapacityNavigation(t *testing.T) {
	s := HostStatus{Ready: true, StageCapacityStatus: "UNVERIFIED"}
	if !s.CapacityNeedsReview() || !s.Ready || s.StageCapacity != nil {
		t.Fatal(s)
	}
}
