package control

import (
	"context"
	"encoding/json"
	"net/http"
	"net/http/httptest"
	"os"
	"path/filepath"
	"strings"
	"testing"
	"time"

	"github.com/modelcontextprotocol/go-sdk/mcp"
	"github.com/vanishs/boxweave/internal/native"
	"github.com/vanishs/boxweave/internal/state"
)

type bearerTransport struct {
	base  http.RoundTripper
	token string
}

func (t bearerTransport) RoundTrip(r *http.Request) (*http.Response, error) {
	cp := r.Clone(r.Context())
	cp.Header.Set("Authorization", "Bearer "+t.token)
	return t.base.RoundTrip(cp)
}

const testScopedProject = "user-1001"

// Source-only loopback MCP fixture: real SQLite, SDK and scoped routing,
// deliberately absent native socket. Not installed/native proof.
func fixture(t *testing.T) (*state.Store, *httptest.Server, string, string) {
	t.Helper()

	t.Helper()
	dir := t.TempDir()
	if err := os.Chmod(dir, 0700); err != nil {
		t.Fatal(err)
	}
	st, err := state.Open(filepath.Join(dir, "state.sqlite"))
	if err != nil {
		t.Fatal(err)
	}
	t.Cleanup(func() { _ = st.Close() })
	admin, a, err := st.IssueToken(context.Background(), time.Hour)
	if err != nil {
		t.Fatal(err)
	}
	viewer, _, err := st.IssueToken(context.Background(), time.Hour)
	if err != nil {
		t.Fatal(err)
	}
	_ = a
	srv := &Service{Store: st, Native: native.Reader{Socket: filepath.Join(dir, "absent-incus.socket"), Project: testScopedProject}, BuildVersion: "s1-test", BuildCommit: "test-commit", Listener: "127.0.0.1:18650"}
	ts := httptest.NewServer(srv.Handler())
	t.Cleanup(ts.Close)
	return st, ts, admin, viewer
}
func TestHTTPAuthorizationHostOriginAndRevocation(t *testing.T) {
	st, ts, admin, _ := fixture(t)
	for _, tc := range []struct {
		name, authorization, origin, host string
		want                              int
	}{
		{"missing", "", "", "", 401},
		{"bad", "Bearer wrong", "", "", 401},
		{"origin", "Bearer " + admin, "https://attacker.invalid", "", 403},
		{"host", "Bearer " + admin, "", "example.invalid:9000", 403},
	} {
		t.Run(tc.name, func(t *testing.T) {
			req, err := http.NewRequest(http.MethodPost, ts.URL+"/mcp", strings.NewReader("{}"))
			if err != nil {
				t.Fatal(err)
			}
			req.Header.Set("Content-Type", "application/json")
			if tc.authorization != "" {
				req.Header.Set("Authorization", tc.authorization)
			}
			if tc.origin != "" {
				req.Header.Set("Origin", tc.origin)
			}
			if tc.host != "" {
				req.Host = tc.host
			}
			resp, err := http.DefaultClient.Do(req)
			if err != nil {
				t.Fatal(err)
			}
			_ = resp.Body.Close()
			if resp.StatusCode != tc.want {
				t.Fatalf("HTTP %d, expected %d", resp.StatusCode, tc.want)
			}
		})
	}
	tok, _, err := st.IssueToken(context.Background(), time.Hour)
	if err != nil {
		t.Fatal(err)
	}
	tkn, err := st.VerifyToken(context.Background(), tok)
	if err != nil {
		t.Fatal(err)
	}
	if err = st.RevokeToken(context.Background(), tkn.ID); err != nil {
		t.Fatal(err)
	}
	req, _ := http.NewRequest(http.MethodPost, ts.URL+"/mcp", strings.NewReader("{}"))
	req.Header.Set("Authorization", "Bearer "+tok)
	resp, err := http.DefaultClient.Do(req)
	if err != nil {
		t.Fatal(err)
	}
	_ = resp.Body.Close()
	if resp.StatusCode != 401 {
		t.Fatalf("revoked: HTTP %d", resp.StatusCode)
	}
}

// Separate controllers can have identical build metadata and Project names.
// Authorization remains local to the issuing store, not caller context labels.
func TestPR255IndependentControllerCredentialAndExpiry(t *testing.T) {
	st, first, firstToken, _ := fixture(t)
	_, second, secondToken, _ := fixture(t)
	ctx, cancel := context.WithTimeout(context.Background(), 12*time.Second)
	defer cancel()
	expired, issued, err := st.IssueToken(ctx, time.Nanosecond)
	if err != nil {
		t.Fatal("fixture issuance failed")
	}
	if time.Now().Before(issued.Expires) {
		time.Sleep(time.Until(issued.Expires))
	}
	for _, tc := range []struct {
		name, endpoint, token string
		allowed               bool
	}{
		{"first-local", first.URL, firstToken, true},
		{"second-local", second.URL, secondToken, true},
		{"first-foreign", second.URL, firstToken, false},
		{"second-foreign", first.URL, secondToken, false},
		{"expired", first.URL, expired, false},
	} {
		t.Run(tc.name, func(t *testing.T) {
			req, err := http.NewRequestWithContext(ctx, http.MethodPost, tc.endpoint+"/mcp", strings.NewReader(`{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-11-25","capabilities":{},"clientInfo":{"name":"independent-fixture","version":"1"}}}`))
			if err != nil {
				t.Fatal("fixture request construction failed")
			}
			req.Header.Set("Authorization", "Bearer "+tc.token)
			req.Header.Set("Content-Type", "application/json")
			req.Header.Set("Accept", "application/json, text/event-stream")
			resp, err := http.DefaultClient.Do(req)
			if err != nil {
				t.Fatal("fixture transport failed")
			}
			defer resp.Body.Close()
			want := http.StatusUnauthorized
			if tc.allowed {
				want = http.StatusOK
			}
			if resp.StatusCode != want {
				t.Fatalf("HTTP %d, expected %d", resp.StatusCode, want)
			}
		})
	}
}

func TestOfficialMCPHandshakeAndS2ReadTools(t *testing.T) {
	_, ts, admin, viewer := fixture(t)
	for _, tok := range []string{admin, viewer} {
		ctx, cancel := context.WithTimeout(context.Background(), 12*time.Second)
		client := mcp.NewClient(&mcp.Implementation{Name: "s1-test-client", Version: "1"}, nil)
		transport := &mcp.StreamableClientTransport{
			Endpoint:             ts.URL + "/mcp",
			HTTPClient:           &http.Client{Transport: bearerTransport{base: http.DefaultTransport, token: tok}},
			DisableStandaloneSSE: true,
			MaxRetries:           -1,
		}
		sess, err := client.Connect(ctx, transport, nil)
		if err != nil {
			cancel()
			t.Fatalf("official MCP client connect: %v", err)
		}
		init := sess.InitializeResult()
		if init == nil || init.Instructions != serverContinuityInstructions {
			t.Fatalf("official MCP initialize did not deliver current recovery instructions: %+v", init)
		}
		firstParagraph, _, _ := strings.Cut(init.Instructions, "\n")
		for _, hint := range []string{"box_peer_set", "endpoint_forward_create/list/delete", "managed Host paths", "reverse publication", "application reachability"} {
			if !strings.Contains(init.Instructions, hint) {
				t.Fatalf("MCP initialize missing endpoint guidance: %q", hint)
			}
		}
		if len(firstParagraph) > 512 || !strings.Contains(firstParagraph, "UNKNOWN or missing records") || !strings.Contains(firstParagraph, "operation_list") || !strings.Contains(firstParagraph, "operation_get") {
			t.Fatalf("MCP first-paragraph recovery hint is not compact and self-contained: %q", firstParagraph)
		}
		tools, err := sess.ListTools(ctx, nil)
		if err != nil {
			t.Fatalf("tools/list: %v", err)
		}
		gotNames := make(map[string]bool, len(tools.Tools))
		mutations := map[string]bool{
			"box_create": true, "box_start": true, "box_stop": true,
			"image_apply": true, "box_clone": true, "box_rebuild": true, "volume_apply": true, "artifact_apply": true, "box_snapshot_apply": true, "box_backup_apply": true, "box_import": true,
			"box_device_apply": true, "box_update": true, "box_delete": true, "box_exec": true,
			"box_file_apply": true, "box_file_transfer": true, "box_peer_set": true, "operation_cancel": true, "operation_recover": true,
			"endpoint_forward_create": true, "endpoint_forward_delete": true, "box_wait_ready": true,
		}
		hinted := 0
		for _, tool := range tools.Tools {
			gotNames[tool.Name] = true
			if tool.Name == "image_apply" {
				raw, err := json.Marshal(tool.InputSchema)
				if err != nil {
					t.Fatal(err)
				}
				var schema struct {
					Properties map[string]struct {
						Enum []string `json:"enum"`
					} `json:"properties"`
				}
				if err = json.Unmarshal(raw, &schema); err != nil {
					t.Fatal(err)
				}
				for _, mode := range []string{"promote", "export"} {
					found := false
					for _, v := range schema.Properties["action"].Enum {
						if v == mode {
							found = true
						}
					}
					if !found {
						t.Fatalf("missing image action %s", mode)
					}
				}
			}
			if strings.TrimSpace(tool.Description) == "" {
				t.Fatalf("empty public MCP description: %q", tool.Name)
			}
			hasHint := strings.HasSuffix(tool.Description, mutationContinuityHint)
			if hasHint != mutations[tool.Name] {
				t.Fatalf("wrong mutating-tool reconnect hint: %q, hint=%t", tool.Name, hasHint)
			}
			if hasHint {
				hinted++
			}
		}
		if hinted != 23 {
			t.Fatalf("want 23 mutating tools with compact hints, got %d", hinted)
		}
		expected := []string{
			"host_status", "box_create", "box_list", "box_get", "box_device_get", "box_device_apply", "box_log_read", "box_update", "image_list", "image_apply", "box_clone", "box_rebuild", "volume_list", "volume_apply", "artifact_read", "artifact_apply", "box_snapshot_apply", "box_backup_apply", "box_import",
			"box_start", "box_stop", "box_delete", "box_exec", "box_peer_set",
			"operation_get", "operation_list", "box_activity_get", "operation_output_get", "operation_cancel", "operation_recover",
			"box_file_list", "box_file_read", "box_file_apply", "box_file_search", "box_file_transfer",
			"endpoint_forward_list", "endpoint_forward_create", "endpoint_forward_delete", "box_wait_ready",
		}
		if len(gotNames) != len(expected) {
			t.Fatalf("v1 requires exact 39-tool inventory: %+v", tools.Tools)
		}
		for _, name := range expected {
			if !gotNames[name] {
				t.Fatalf("missing S2 tool %q: %+v", name, tools.Tools)
			}
		}
		got, err := sess.CallTool(ctx, &mcp.CallToolParams{Name: "host_status", Arguments: map[string]any{}})
		if err != nil {
			t.Fatalf("host_status MCP call: %v", err)
		}
		if got.IsError {
			t.Fatalf("unexpected MCP tool error: %+v", got)
		}
		invalid, err := sess.CallTool(ctx, &mcp.CallToolParams{Name: "host_status", Arguments: map[string]any{"unexpected_field": "must-reject"}})
		if err == nil && invalid != nil && !invalid.IsError {
			t.Fatal("unknown host_status input was silently ignored")
		}
		_ = sess.Close()
		cancel()
	}
}
