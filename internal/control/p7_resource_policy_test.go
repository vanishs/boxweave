package control

import (
	"context"
	"encoding/json"
	"net/http"
	"strings"
	"testing"
	"time"

	"github.com/modelcontextprotocol/go-sdk/mcp"
	"github.com/vanishs/boxweave/internal/state"
)

func TestP7ResourcePolicyWire(t *testing.T) {
	_, ts, token, _ := fixture(t)
	ctx, cancel := context.WithTimeout(context.Background(), 15*time.Second)
	defer cancel()
	client, e := activityMCPClient(ctx, ts.URL, &http.Client{Transport: bearerTransport{base: http.DefaultTransport, token: token}})
	if e != nil {
		t.Fatal(e)
	}
	defer client.Close()
	tools, e := client.ListTools(ctx, nil)
	if e != nil {
		t.Fatal(e)
	}
	seen := 0
	for _, tool := range tools.Tools {
		switch tool.Name {
		case "box_create", "box_clone", "box_import", "box_update":
			raw, _ := json.Marshal(tool.InputSchema)
			if !strings.Contains(string(raw), "128..262144") || !strings.Contains(string(raw), "2..2048") {
				t.Fatal(tool.Name, string(raw))
			}
			seen++
		case "volume_apply":
			raw, _ := json.Marshal(tool.InputSchema)
			if !strings.Contains(string(raw), "1..2048 GiB") {
				t.Fatal(tool.Name, string(raw))
			}
			seen++
		}
	}
	if seen != 5 {
		t.Fatal(seen)
	}
	for _, tc := range []struct {
		tool, field string
		args        map[string]any
	}{
		{"box_create", "cpu", map[string]any{"name": "p7-test", "cpu": 65}},
		{"box_create", "memory_mib", map[string]any{"name": "p7-test", "memory_mib": 127}},
		{"box_create", "disk_gib", map[string]any{"name": "p7-test", "disk_gib": 2049}},
		{"volume_apply", "size_gib", map[string]any{"action": "create", "name": "p7-volume", "size_gib": 2049}},
	} {
		tc.args["idempotency_key"] = "p7-invalid-size-original"
		result, e := client.CallTool(ctx, &mcp.CallToolParams{Name: tc.tool, Arguments: tc.args})
		if e != nil || result == nil || !result.IsError {
			t.Fatal(tc.tool, result, e)
		}
		raw, _ := json.Marshal(result.Meta["io.boxweave.error"])
		var f ToolFailure
		if json.Unmarshal(raw, &f) != nil || f.Code != "INVALID_INPUT" || f.Admission != "NOT_ADMITTED" || f.Field != tc.field {
			t.Fatal(tc.tool, string(raw))
		}
	}
	for _, code := range []string{"ROOT_DISK_GROWTH_REQUIRED", "VOLUME_GROWTH_REQUIRED"} {
		if state.OperationCause(state.Receipt{State: "FAILED", ErrorClass: code}) != "ADMISSION_PRECONDITION" {
			t.Fatal(code)
		}
	}
}
