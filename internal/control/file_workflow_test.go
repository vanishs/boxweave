package control

import (
	"context"
	"encoding/base64"
	"encoding/json"
	"net/http"
	"strings"
	"testing"
	"time"

	"github.com/modelcontextprotocol/go-sdk/mcp"
	"github.com/vanishs/boxweave/internal/native"
)

func TestP3WorkflowSchemaClosedModes(t *testing.T) {
	_, ts, token, _ := fixture(t)
	ctx, cancel := context.WithTimeout(context.Background(), 15*time.Second)
	defer cancel()
	c := mcp.NewClient(&mcp.Implementation{Name: "p3-schema-test", Version: "1"}, nil)
	ses, e := c.Connect(ctx, &mcp.StreamableClientTransport{Endpoint: ts.URL + "/mcp", HTTPClient: &http.Client{Transport: bearerTransport{base: http.DefaultTransport, token: token}}, DisableStandaloneSSE: true, MaxRetries: -1}, nil)
	if e != nil {
		t.Fatal(e)
	}
	defer ses.Close()
	u := "00000000-0000-4000-8000-000000000000"
	k := "p3-schema-only-test-0001"
	type example struct {
		name  string
		args  map[string]any
		valid bool
	}
	cases := []example{
		{"box_file_list", map[string]any{"box_id": u, "path": "/tmp", "limit": 0}, true},
		{"box_file_list", map[string]any{"mode": "list", "box_id": u, "path": "/tmp", "limit": 1}, true},
		{"box_file_list", map[string]any{"mode": "stat", "box_id": u, "path": "/tmp"}, true},
		{"box_file_list", map[string]any{"mode": "tree", "box_id": u, "path": "/tmp", "depth": 2}, true},
		{"box_file_list", map[string]any{"mode": "batch_stat", "box_id": u, "paths": []string{"/tmp/a"}}, true},
		{"box_file_list", map[string]any{"mode": "list", "box_id": u, "path": "/tmp", "limit": 0}, false},
		{"box_file_list", map[string]any{"mode": "stat", "box_id": u, "path": "/tmp", "limit": 0}, false},
		{"box_file_list", map[string]any{"mode": "tree", "box_id": u, "path": "/tmp", "cursor": ""}, false},
		{"box_file_list", map[string]any{"mode": "batch_stat", "box_id": u, "paths": []string{}}, false},
		{"box_file_read", map[string]any{"box_id": u, "path": "/tmp/x", "length": 0}, true},
		{"box_file_read", map[string]any{"mode": "bytes", "box_id": u, "path": "/tmp/x", "offset": 0}, true},
		{"box_file_read", map[string]any{"mode": "text", "box_id": u, "path": "/tmp/x"}, true},
		{"box_file_read", map[string]any{"mode": "lines", "box_id": u, "path": "/tmp/x", "start_line": 2, "line_count": 3}, true},
		{"box_file_read", map[string]any{"mode": "head", "box_id": u, "path": "/tmp/x"}, true},
		{"box_file_read", map[string]any{"mode": "tail", "box_id": u, "path": "/tmp/x"}, true},
		{"box_file_read", map[string]any{"mode": "batch_read", "box_id": u, "paths": []string{"/tmp/a"}}, true},
		{"box_file_read", map[string]any{"mode": "digest", "box_id": u, "path": "/tmp/x", "byte_budget": 10}, true},
		{"box_file_read", map[string]any{"mode": "bytes", "box_id": u, "path": "/tmp/x", "length": 0}, false},
		{"box_file_read", map[string]any{"mode": "text", "box_id": u, "path": "/tmp/x", "offset": -1}, false},
		{"box_file_read", map[string]any{"mode": "lines", "box_id": u, "path": "/tmp/x", "start_line": 0}, false},
		{"box_file_read", map[string]any{"mode": "head", "box_id": u, "path": "/tmp/x", "offset": 0}, false},
		{"box_file_read", map[string]any{"mode": "tail", "box_id": u, "path": "/tmp/x", "line_count": 101}, false},
		{"box_file_read", map[string]any{"mode": "batch_read", "box_id": u, "paths": []string{}}, false},
		{"box_file_read", map[string]any{"mode": "batch_read", "box_id": u, "paths": []string{"/tmp/a"}, "path": ""}, false},
		{"box_file_read", map[string]any{"mode": "digest", "box_id": u, "path": "/tmp/x", "byte_budget": 0}, false},
		{"box_file_search", map[string]any{"mode": "regex", "box_id": u, "path": "/tmp", "query": "^hello"}, true},
		{"box_file_search", map[string]any{"mode": "regex", "box_id": u, "path": "/tmp", "query": "["}, false},
		{"box_file_search", map[string]any{"mode": "text", "box_id": u, "path": "/tmp", "query": "", "limit": 1}, false},
		{"box_file_search", map[string]any{"mode": "filename", "box_id": u, "path": "/tmp", "query": "x", "limit": 101}, false},
		{"box_file_apply", map[string]any{"mode": "mkdir", "box_id": u, "path": "/tmp/x", "idempotency_key": k}, true},
		{"box_file_apply", map[string]any{"mode": "mkdir", "box_id": u, "path": "/tmp/x", "idempotency_key": k, "content_base64": ""}, false},
		{"box_file_apply", map[string]any{"mode": "batch_create", "box_id": u, "idempotency_key": k, "items": []any{map[string]any{"mode": "mkdir", "path": "/tmp/x"}, map[string]any{"mode": "create", "path": "/tmp/x/y", "content_base64": "YQ=="}}}, true},
		{"box_file_apply", map[string]any{"mode": "batch_create", "box_id": u, "idempotency_key": k, "items": []any{map[string]any{"mode": "mkdir", "path": "/tmp/x", "content_base64": ""}}}, false},
		{"box_file_apply", map[string]any{"mode": "batch_create", "box_id": u, "idempotency_key": k, "items": []any{map[string]any{"mode": "create", "path": "/tmp/x", "host_path": "/tmp/y"}}}, false},
	}
	for _, tc := range cases {
		r, e := ses.CallTool(ctx, &mcp.CallToolParams{Name: tc.name, Arguments: tc.args})
		if e != nil {
			if tc.valid {
				t.Fatalf("valid mode %v transport %v", tc.args, e)
			}
			continue
		}
		if r == nil || !r.IsError {
			t.Fatalf("unexpected effect/response for nonexistent box %v: %+v", tc.args, r)
		}
		b, e := json.Marshal(r.Meta["io.boxweave.error"])
		if e != nil {
			t.Fatal(e)
		}
		var f struct {
			Code string `json:"code"`
		}
		if e = json.Unmarshal(b, &f); e != nil {
			t.Fatal(e)
		}
		if tc.valid && f.Code != "BOX_NOT_FOUND_OR_NOT_OWNED" {
			t.Fatalf("valid shape not reaching owned preflight %v: %s", tc.args, b)
		}
		if !tc.valid && f.Code != "INVALID_INPUT" {
			t.Fatalf("invalid shape not rejected %v: %s", tc.args, b)
		}
	}
}

func TestP3BatchAggregateAndIntent(t *testing.T) {
	a := base64.StdEncoding.EncodeToString(make([]byte, native.MaxGuestFileBytes))
	items := []fileApplyItem{{Mode: "mkdir", Path: "/tmp/d"}, {Mode: "create", Path: "/tmp/d/f", ContentBase64: a}}
	intent, data, e := prepareFileBatch(items)
	if e != nil {
		t.Fatal(e)
	}
	if len(data[1]) != native.MaxGuestFileBytes || intent[1].Bytes != len(data[1]) || len(intent[1].SHA256) != 64 {
		t.Fatal("incorrect intent")
	}
	raw, _ := json.Marshal(intent)
	if strings.Contains(string(raw), a) {
		t.Fatal("raw bytes in intent")
	}
	items = append(items, fileApplyItem{Mode: "create", Path: "/tmp/d/extra", ContentBase64: "YQ=="})
	if _, _, e = prepareFileBatch(items); e == nil {
		t.Fatal("aggregate limit ignored")
	}
}
func TestP3SearchEncodedResponseBound(t *testing.T) {
	w := fileWalk{limit: 100, rows: []workflowMap{}}
	for i := 0; i < 100; i++ {
		if !w.appendRow(workflowMap{"path": "x", "text": strings.Repeat("<", 65536)}, nil) {
			break
		}
	}
	if w.reason != "response_budget" || len(w.rows) >= 100 || w.wire > (512<<10)-8192 {
		t.Fatalf("wire budget: %d %s", w.wire, w.reason)
	}
}
