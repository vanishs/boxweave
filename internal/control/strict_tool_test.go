package control

import (
	"context"
	"encoding/json"
	"net/http"
	"strings"
	"testing"
	"time"

	"github.com/modelcontextprotocol/go-sdk/mcp"
)

// SDK schema and server runtime must agree: callers cannot request an
// unsupported Project or root pool and have that intent silently omitted.
func TestS2AllPublicToolSchemasRejectUnknownArguments(t *testing.T) {
	_, server, admin, _ := fixture(t)
	ctx, cancel := context.WithTimeout(context.Background(), 12*time.Second)
	defer cancel()
	client := mcp.NewClient(&mcp.Implementation{Name: "s2-strict-schema", Version: "1"}, nil)
	s, err := client.Connect(ctx, &mcp.StreamableClientTransport{
		Endpoint: server.URL + "/mcp",
		HTTPClient: &http.Client{Transport: bearerTransport{
			base: http.DefaultTransport, token: admin,
		}},
		DisableStandaloneSSE: true, MaxRetries: -1,
	}, nil)
	if err != nil {
		t.Fatal(err)
	}
	defer s.Close()
	tools, err := s.ListTools(ctx, nil)
	if err != nil || len(tools.Tools) != 39 {
		t.Fatalf("all 39 typed MCP tools must be discoverable: %v", err)
	}
	for _, tool := range tools.Tools {
		raw, err := json.Marshal(tool.InputSchema)
		if err != nil {
			t.Fatal(err)
		}
		schema := string(raw)
		if !strings.Contains(schema, "\"additionalProperties\":false") {
			t.Fatalf("public tool %s is open to silently discarded intent: %s", tool.Name, schema)
		}
	}
	// Common recovery safeguards now live in the initialize instructions;
	// tools/list retains a compact fallback for clients that do not use them.
	init := s.InitializeResult()
	if init == nil {
		t.Fatal("missing official MCP initialize result")
	}
	for _, word := range []string{"idempotency_key", "work_ref", "operation_list", "operation_get", "UNKNOWN", "new-key",
		"RESOURCE_BUSY", "UNKNOWN_BLOCKER", "mode=inspect", "mode=unlock", "mode=reconcile", "security.nesting", "per-layer AppArmor isolation", "apparmor_parser 243", "explicit confirmation"} {
		if !strings.Contains(init.Instructions, word) {
			t.Fatalf("server instructions missing shared guidance %q", word)
		}
	}
	// Assert the complete discovered surface, not only the changed tools.
	readers := map[string]bool{
		"artifact_read": true, "box_activity_get": true, "box_file_list": true,
		"box_file_read": true, "box_file_search": true, "box_get": true, "box_device_get": true,
		"box_list": true, "box_log_read": true, "host_status": true,
		"image_list": true, "operation_get": true, "operation_list": true,
		"operation_output_get": true, "endpoint_forward_list": true, "volume_list": true,
	}
	seen := map[string]bool{}
	for _, tool := range tools.Tools {
		read := readers[tool.Name]
		destructive := !read && tool.Name != "box_wait_ready"
		openWorld := tool.Name == "box_create" || tool.Name == "box_exec"
		a := tool.Annotations
		if seen[tool.Name] || a == nil || a.ReadOnlyHint != read || a.IdempotentHint != read ||
			a.DestructiveHint == nil || *a.DestructiveHint != destructive ||
			a.OpenWorldHint == nil || *a.OpenWorldHint != openWorld {
			t.Fatalf("unexpected effect annotations: %s", tool.Name)
		}
		seen[tool.Name] = true
		if tool.Annotations != nil && !tool.Annotations.ReadOnlyHint {
			if !strings.HasSuffix(tool.Description, mutationContinuityHint) ||
				!strings.Contains(tool.Description, "exact retries") ||
				!strings.Contains(tool.Description, "original Operation") ||
				!strings.Contains(tool.Description, "operation_get") {
				t.Fatalf("mutation tool %s missing compact reconnect fallback", tool.Name)
			}
		}
		switch tool.Name {
		case "box_create", "box_clone", "box_import", "box_update":
			checkBoxOptionDescriptions(t, tool)
		case "operation_recover":
			for _, marker := range []string{"read-only", "original stays UNKNOWN", "never changes Incus", "LOCAL_REVIEW_CONTAINED_UNKNOWN", "review_sha256", "may delete", "never retries DELETE", "separate recovery/review Operations"} {
				if !strings.Contains(tool.Description, marker) {
					t.Fatalf("recovery description missing standalone safeguard %q", marker)
				}
			}
			raw, e := json.Marshal(tool.InputSchema)
			if e != nil {
				t.Fatal(e)
			}
			for _, mode := range []string{"inspect", "unlock", "reconcile", "project_repair_plan", "project_repair_apply", "discard_create_plan", "discard_create_apply", "gc_release_plan", "gc_release_apply"} {
				if !strings.Contains(string(raw), `"`+mode+`"`) {
					t.Fatalf("reviewed recovery mode missing from schema: %s", mode)
				}
			}
		case "operation_list":
			if !strings.Contains(tool.Description, "Empty results") {
				t.Fatal("operation_list must not imply missing original means no native effect")
			}
		case "operation_get":
			for _, marker := range []string{"UNKNOWN", "read-only", "claim_protection", "RETAINED", "REVIEWED_RELEASED", "UNVERIFIED"} {
				if !strings.Contains(tool.Description, marker) {
					t.Fatalf("operation_get missing protection guidance %q", marker)
				}
			}
		case "artifact_apply", "box_file_transfer":
			if !strings.Contains(tool.Description, "unlocked UNKNOWN") || !strings.Contains(tool.Description, "abort") {
				t.Fatalf("%s missing unlocked upload cleanup guidance", tool.Name)
			}
		case "operation_output_get":
			if !strings.Contains(tool.Description, "next_offset") {
				t.Fatal("operation_output_get missing original pagination guidance")
			}
		}
	}
	for _, name := range []string{"host_status", "box_list"} {
		ok, err := s.CallTool(ctx, &mcp.CallToolParams{Name: name, Arguments: map[string]any{}})
		if err != nil || ok == nil || ok.IsError {
			t.Fatalf("valid empty request for %s now rejected: %+v %v", name, ok, err)
		}
		denied, err := s.CallTool(ctx, &mcp.CallToolParams{
			Name:      name,
			Arguments: map[string]any{"native_project": "foreign-incus-project"},
		})
		if err == nil && (denied == nil || !denied.IsError) {
			t.Fatalf("unknown native Project silently ignored by %s: %+v", name, denied)
		}
	}
	denied, err := s.CallTool(ctx, &mcp.CallToolParams{
		Name: "box_create",
		Arguments: map[string]any{
			"name":            "bw-unknown-storage-pool",
			"idempotency_key": "s2-strict-schema-unsupported-root-pool",
			"cpu":             1, "memory_mib": 512, "disk_gib": 2,
			"start": false, "root_pool": "foreign-root-pool",
		},
	})
	if err == nil && (denied == nil || !denied.IsError) {
		t.Fatalf("box_create ignored explicit unsupported root_pool: %+v", denied)
	}
}

// Clients may omit initialize instructions. Keep refusals and defaults on
// the fields, but do not prescribe an inner daemon setup in every schema.
func checkBoxOptionDescriptions(t *testing.T, tool *mcp.Tool) {
	t.Helper()
	raw, err := json.Marshal(tool.InputSchema)
	if err != nil {
		t.Fatal(err)
	}
	if tool.Name == "box_clone" && strings.Contains(string(raw), `"artifact_id"`) {
		t.Fatal("clone advertises unsupported artifact input")
	}
	if strings.Contains(string(raw), "INCUS_SECURITY_APPARMOR") {
		t.Fatalf("%s advertises a version-specific daemon recipe", tool.Name)
	}
	var schema struct {
		Properties map[string]struct {
			Description string
			Enum        []any
		}
	}
	if err := json.Unmarshal(raw, &schema); err != nil {
		t.Fatal(err)
	}
	check := func(field, hint string) {
		t.Helper()
		if !strings.Contains(schema.Properties[field].Description, hint) {
			t.Errorf("%s.%s missing %q", tool.Name, field, hint)
		}
	}
	if _, ok := schema.Properties["security.privileged"]; ok {
		t.Errorf("%s still advertises security.privileged", tool.Name)
	}
	profile := schema.Properties["lxc.apparmor.profile"]
	if strings.Contains(profile.Description, "unconfined") {
		t.Errorf("%s AppArmor description still mentions unconfined", tool.Name)
	}
	for _, value := range profile.Enum {
		if value == "unconfined" {
			t.Errorf("%s AppArmor enum still lists unconfined", tool.Name)
		}
	}
	if len(profile.Enum) != 3 {
		t.Errorf("%s AppArmor enum = %v, want unset/unchanged/generated", tool.Name, profile.Enum)
	}
	check("lxc.apparmor.allow_nesting", "lxc.apparmor.profile=generated")
	check("boot.autostart", "true")
	if tool.Name != "box_update" {
		check("start", "default true")
		check("internet", "false")
	}
}

// Nested JSON model errors must fail in the official SDK or the typed Tool
// decoder, before any native handler can interpret them as a safe default.
func TestS2NestedModelErrorsNeverBecomeNativeIntent(t *testing.T) {
	_, server, admin, _ := fixture(t)
	ctx, cancel := context.WithTimeout(context.Background(), 15*time.Second)
	defer cancel()
	cli := mcp.NewClient(&mcp.Implementation{Name: "s2-nested-model-negative", Version: "1"}, nil)
	s, err := cli.Connect(ctx, &mcp.StreamableClientTransport{Endpoint: server.URL + "/mcp",
		HTTPClient:           &http.Client{Transport: bearerTransport{base: http.DefaultTransport, token: admin}},
		DisableStandaloneSSE: true, MaxRetries: -1}, nil)
	if err != nil {
		t.Fatal(err)
	}
	defer s.Close()
	for _, trial := range []struct {
		name, label string
		args        map[string]any
	}{
		{"box_create", "nested_start", map[string]any{"name": "bw-s2-model-invalid", "idempotency_key": "s2-model-invalid-create", "start": map[string]any{"value": true}}},
		{"box_update", "nested_cpu", map[string]any{"box_id": "not-owned", "idempotency_key": "s2-model-invalid-update", "cpu": map[string]any{"value": 1}}},
		{"box_exec", "nested_argv", map[string]any{"box_id": "not-owned", "idempotency_key": "s2-model-invalid-exec", "argv": []any{map[string]any{"shell": "sh"}}}},
		{"box_exec", "nested_env_value", map[string]any{"box_id": "not-owned", "idempotency_key": "s2-model-invalid-env", "argv": []string{"true"}, "env": map[string]any{"SAFE_KEY": map[string]any{"value": "secret"}}}},
		{"operation_list", "nested_since_ns", map[string]any{"since_ns": map[string]any{"value": 100}}},
		{"operation_get", "nested_wait_ms", map[string]any{"operation_id": "nonexistent", "wait_ms": map[string]any{"value": 15}}},
		{"operation_output_get", "nested_offset", map[string]any{"operation_id": "nonexistent", "stream": "stdout", "offset": map[string]any{"value": 1}}},
		{"box_get", "array_uuid", map[string]any{"box_id": []any{"wrong"}}},
	} {
		t.Run(trial.label, func(t *testing.T) {
			r, err := s.CallTool(ctx, &mcp.CallToolParams{Name: trial.name, Arguments: trial.args})
			if err == nil && (r == nil || !r.IsError) {
				t.Fatalf("nested invalid model accepted %s: %+v", trial.name, r)
			}
		})
	}
}

func TestUnsupportedBoxSecurityInputsAreNotAdvertisedOrAccepted(t *testing.T) {
	_, server, admin, _ := fixture(t)
	ctx, cancel := context.WithTimeout(context.Background(), 15*time.Second)
	defer cancel()
	cli := mcp.NewClient(&mcp.Implementation{Name: "unsupported-box-security-input", Version: "1"}, nil)
	s, err := cli.Connect(ctx, &mcp.StreamableClientTransport{Endpoint: server.URL + "/mcp",
		HTTPClient:           &http.Client{Transport: bearerTransport{base: http.DefaultTransport, token: admin}},
		DisableStandaloneSSE: true, MaxRetries: -1}, nil)
	if err != nil {
		t.Fatal(err)
	}
	defer s.Close()
	listed, err := s.ListTools(ctx, nil)
	if err != nil {
		t.Fatal(err)
	}
	seen := map[string]bool{}
	for _, item := range listed.Tools {
		switch item.Name {
		case "box_create", "box_clone", "box_import", "box_update":
			seen[item.Name] = true
			checkBoxOptionDescriptions(t, item)
		}
	}
	for _, tool := range []string{"box_create", "box_clone", "box_import", "box_update"} {
		if !seen[tool] {
			t.Fatalf("missing tool %s", tool)
		}
	}
	for _, trial := range []struct {
		name string
		args map[string]any
	}{
		{"box_create", map[string]any{"name": "bw-unconfined-input", "idempotency_key": "unsupported-unconfined-create", "lxc.apparmor.profile": "unconfined"}},
		{"box_create", map[string]any{"name": "bw-privileged-input", "idempotency_key": "unsupported-privileged-create", "security.privileged": true}},
		{"box_create", map[string]any{"name": "bw-privileged-false", "idempotency_key": "unsupported-privileged-false-create", "security.privileged": false}},
		{"box_clone", map[string]any{"name": "bw-unconfined-clone", "source_box_id": "00000000-0000-4000-8000-000000000001", "idempotency_key": "unsupported-unconfined-clone", "lxc.apparmor.profile": "unconfined"}},
		{"box_clone", map[string]any{"name": "bw-privileged-clone", "source_box_id": "00000000-0000-4000-8000-000000000001", "idempotency_key": "unsupported-privileged-clone", "security.privileged": true}},
		{"box_import", map[string]any{"name": "bw-unconfined-import", "artifact_id": "00000000-0000-4000-8000-000000000002", "idempotency_key": "unsupported-unconfined-import", "lxc.apparmor.profile": "unconfined"}},
		{"box_import", map[string]any{"name": "bw-privileged-import", "artifact_id": "00000000-0000-4000-8000-000000000002", "idempotency_key": "unsupported-privileged-import", "security.privileged": true}},
		{"box_update", map[string]any{"box_id": "00000000-0000-4000-8000-000000000001", "idempotency_key": "unsupported-unconfined-update", "lxc.apparmor.profile": "unconfined"}},
		{"box_update", map[string]any{"box_id": "00000000-0000-4000-8000-000000000001", "idempotency_key": "unsupported-privileged-update", "security.privileged": true}},
		{"box_update", map[string]any{"box_id": "00000000-0000-4000-8000-000000000001", "idempotency_key": "unsupported-privileged-false-update", "security.privileged": false}},
	} {
		r, err := s.CallTool(ctx, &mcp.CallToolParams{Name: trial.name, Arguments: trial.args})
		if err == nil && (r == nil || !r.IsError) {
			t.Fatalf("%s accepted unsupported security input: %+v", trial.name, trial.args)
		}
	}
}
