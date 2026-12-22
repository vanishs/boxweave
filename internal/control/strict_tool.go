package control

import (
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"github.com/vanishs/boxweave/internal/state"
	"reflect"

	"github.com/google/jsonschema-go/jsonschema"
	"github.com/modelcontextprotocol/go-sdk/mcp"
)

// serverContinuityInstructions appears in the official MCP initialize result.
// Keep the first paragraph independently useful if a client truncates hints.
const serverContinuityInstructions = "BoxWeave is self-hosted Linux infrastructure for AI agents. It manages owned resources only within its configured Incus Project. Mutating requests admit durable Operations, not completed tasks. Use a distinct idempotency_key (16..128 UTF-8 bytes) per logical mutation; reuse only for exact retries. After interruption, find originals with operation_list and inspect with operation_get before another effect. UNKNOWN or missing records never justify new-key retries.\n" +
	"Discover current capabilities with tools/list and host_status. A Box is an isolated Linux container; Images provide root filesystems, independent Volumes retain data beyond Box deletion, and Artifacts stage sealed portable data. Host refers to the current controller's host, not the guest or an outer layer. Use exact owned IDs from lists or verified created resources. Follow next_cursor even on empty pages; partial/unavailable observations are not absence or success. Schema ranges, defaults and conditional modes govern requests; runtime validation and authorization still apply.\n" +
	"Choose the least-effect tool: box_list and box_get for identity/state; box_wait_ready for guest readiness; box_exec for guest commands, operation_output_get for original output. Operation SUCCEEDED does not guarantee guest exit 0; native Running is not readiness. For files, use box_file_list/read/search, exclusive box_file_apply, larger box_file_transfer, or sealed Artifact conversions. File read and browse results are inline by default; eligible resource links are optional. Follow raw-byte offsets; do not treat a partial digest as whole-file proof.\n" +
	"Use box_peer_set for directional private Box access and endpoint_forward_create/list/delete for owned service publication to the current Host (TCP/UDP/Unix stream). Host listeners default private; external IP binds need explicit authorization and Host policy. Unix listeners use managed Host paths, never arbitrary paths or reverse publication. Check actual application reachability separately from native identity.\n" +
	"Poll operation_get for original receipts, diagnostic and next_action. RESOURCE_BUSY is normal: poll the exact original. UNKNOWN_BLOCKER requires operation_recover inspect; unlock retires protection without settling or replaying. Follow recovery_navigation and box_activity_get evidence. Reconcile settles only proved original effects; reviewed plan/apply modes are separate requests and may require approval. Never blindly retry an uncertain original. work_ref and agent_ref are correlation labels, not authorization or Agent identity; Actors cannot borrow another Actor's idempotency identity.\n" +
	"box_activity_get provides bounded ledger activity and read-only native_network comparison, not atomic or root/global trust proof. Cursor pages recheck scope and may require restart on drift. Capacity, readiness and native observations are not permission or allocation guarantees. Tool annotations describe possible effects, not authorization. BoxWeave records Operations, not Agent plans, conversation history, Git checkpoints or unrecorded work."

// Each mutating tool still includes a short reminder for clients that omit
// initialize instructions; the server enforces original-key/UNKNOWN safety.
const mutationContinuityHint = " Use one idempotency_key per mutation; reuse for exact retries. Inspect the original Operation if uncertain."

// addStrictTool derives the public schema from the same typed Go input used by
// the official MCP SDK. Its default object schema otherwise permits extra
// keys; silently ignoring root_pool, project or other unsupported client
// options would execute a different native intent than the client requested.
// Reject unknown top-level keys without changing typed nested map fields.
func addStrictTool[In, Out any](server *mcp.Server, tool *mcp.Tool, handler mcp.ToolHandlerFor[In, Out]) {
	if tool.InputSchema != nil {
		panic(fmt.Sprintf("strict tool %q must derive its input schema", tool.Name))
	}
	schema, err := jsonschema.ForType(reflect.TypeFor[In](), nil)
	if err != nil || schema == nil || schema.Type != "object" {
		panic(fmt.Sprintf("strict schema for %q: %v", tool.Name, err))
	}
	// 'not: {}' matches no JSON value and is the draft-neutral false schema.
	// The SDK validates it BEFORE decoding or entering any native handler.
	schema.AdditionalProperties = &jsonschema.Schema{Not: &jsonschema.Schema{}}
	if tool.Name == "box_update" {
		schema.Properties["user_metadata"].AdditionalProperties = &jsonschema.Schema{Not: &jsonschema.Schema{}}
	}
	if tool.Name == "box_clone" {
		delete(schema.Properties, "artifact_id")
	}
	if tool.Name == "box_create" || tool.Name == "box_update" || tool.Name == "box_clone" || tool.Name == "box_import" {
		profile := schema.Properties["lxc.apparmor.profile"]
		if profile == nil {
			panic("BH019 AppArmor profile must use exact dotted MCP property")
		}
		profile.Enum = []any{"unset", "unchanged", "generated", "unconfined"}
	}
	if tool.Name == "box_snapshot_apply" {
		schema.Properties["action"].Enum = []any{"create", "delete", "restore", "update"}
	}
	if tool.Name == "box_backup_apply" {
		schema.Properties["action"].Enum = []any{"create", "export", "delete"}
	}
	if tool.Name == "artifact_read" {
		schema.Properties["mode"].Enum = []any{"list", "detail", "read"}
	}
	if tool.Name == "artifact_apply" {
		schema.Properties["action"].Enum = []any{"begin", "chunk", "commit", "abort", "delete", "from_file", "export_local"}
	}
	if tool.Name == "box_start" {
		schema.Properties["mode"].Enum = []any{"start", "restart"}
	}
	if tool.Name == "volume_list" {
		schema.Properties["mode"].Enum = []any{"list", "detail", "attachments", "usage", "snapshots", "backups", "files"}
		file := schema.Properties["file"]
		file.AdditionalProperties = &jsonschema.Schema{Not: &jsonschema.Schema{}}
		file.Properties["mode"].Enum = []any{"list", "stat", "tree", "read", "digest", "search"}
		file.Properties["search_mode"].Enum = []any{"filename", "text", "regex"}
		file.Properties["format"].Enum = []any{"text", "base64"}
	}
	if tool.Name == "volume_apply" {
		schema.Properties["action"].Enum = []any{"create", "copy", "resize", "update", "attach", "detach", "delete", "snapshot_create", "snapshot_restore", "snapshot_delete", "snapshot_update", "backup_create", "backup_delete", "export", "import", "file_create", "file_mkdir", "file_export", "file_import"}
		schema.Properties["file"].AdditionalProperties = &jsonschema.Schema{Not: &jsonschema.Schema{}}
	}
	if tool.Name == "image_list" {
		schema.Properties["mode"].Enum = []any{"catalog", "owned", "detail"}
	}
	if tool.Name == "image_apply" {
		schema.Properties["action"].Enum = []any{"publish", "import", "promote", "export", "delete", "alias"}
	}
	if tool.Name == "box_log_read" {
		schema.Properties["mode"].Enum = []any{"list", "instance", "console"}
	}
	if tool.Name == "box_get" {
		schema.Properties["view"].Enum = []any{"metrics", "snapshots", "backups"}
	}
	if tool.Name == "box_activity_get" {
		view := schema.Properties["view"]
		if view == nil {
			panic("Activity requires typed view field")
		}
		view.Enum = []any{"overview", "issues", "evidence", "native_network"}
	}
	if tool.Name == "box_file_apply" {
		mode := schema.Properties["mode"]
		if mode == nil {
			panic("file apply requires typed mode field")
		}
		// Advertise only exclusive new targets, not unsupported replacement.
		mode.Enum = []any{"create", "mkdir", "batch_create"}
	}
	if tool.Name == "operation_recover" {
		schema.Properties["mode"].Enum = []any{"inspect", "unlock", "reconcile", "project_repair_plan", "project_repair_apply", "discard_create_plan", "discard_create_apply", "gc_release_plan", "gc_release_apply"}
		schema.Properties["stream"].Enum = []any{"stdout", "stderr"}
	}
	if tool.Name == "operation_output_get" {
		stream := schema.Properties["stream"]
		if stream == nil {
			panic("output requires typed stream field")
		}
		stream.Enum = []any{"stdout", "stderr"}
	}
	if tool.Name == "box_wait_ready" {
		checks := schema.Properties["checks"]
		if checks != nil && checks.Items != nil {
			checks.Items.Enum = []any{"running", "exec", "ipv4", "ipv6"}
		}
	}
	if tool.Name == "box_exec" {
		argv := schema.Properties["argv"]
		if argv == nil {
			panic("exec requires typed argv field")
		}
		// Prevent a nullable or empty command from reaching a mutation tool.
		one := 1
		argv.Type, argv.Types, argv.MinItems = "array", nil, &one
	}
	if key := schema.Properties["idempotency_key"]; key != nil {
		min, max := 16, 128
		key.MinLength, key.MaxLength = &min, &max
		if tool.Name == "operation_recover" {
			key.MinLength = nil
		}
		key.Description = "16..128 UTF-8 bytes; one key per mutation, reuse only for identical intent."
		if tool.Name == "operation_recover" {
			key.Description += " Omit (or empty for compatibility) for read-only inspect or plan."
		}
	}
	configureEndpointForwardSchema(tool.Name, schema)
	configureUXSchema(tool.Name, schema)
	configureFileWorkflowSchema(tool.Name, schema)
	tool.InputSchema = schema
	if tool.Annotations != nil && !tool.Annotations.ReadOnlyHint {
		tool.Description += mutationContinuityHint
	}
	mcp.AddTool(server, tool, func(ctx context.Context, req *mcp.CallToolRequest, in In) (*mcp.CallToolResult, Out, error) {
		// Schema uses character counts; the durable ledger limits UTF-8 bytes.
		// Check byte length before any handler or native read.
		if schema.Properties["idempotency_key"] != nil {
			var args struct {
				Key  *string `json:"idempotency_key"`
				Mode string  `json:"mode"`
			}
			if json.Unmarshal(req.Params.Arguments, &args) != nil {
				var z Out
				return nil, z, newToolFailure(tool.Name, state.ErrInvalid)
			}
			if (args.Key != nil && !(tool.Name == "operation_recover" && (args.Mode == "inspect" || args.Mode == "project_repair_plan" || args.Mode == "discard_create_plan" || args.Mode == "gc_release_plan") && *args.Key == "") && (len(*args.Key) < 16 || len(*args.Key) > 128)) || (args.Key == nil && (tool.Name != "operation_recover" || (args.Mode == "unlock" || args.Mode == "reconcile" || args.Mode == "discard_create_apply" || args.Mode == "project_repair_apply" || args.Mode == "gc_release_apply"))) {
				var z Out
				return nil, z, keyToolFailure()
			}
		}
		res, out, e := handler(ctx, req, in)
		if e != nil {
			if id := admittedResponseID(any(out)); validPrincipalID(id) && !errors.Is(e, state.ErrRevoked) {
				return nil, out, admittedToolFailure(id)
			}
			return nil, out, newToolFailure(tool.Name, e)
		}
		if receipt, ok := any(out).(state.Receipt); ok {
			out = any(withResourceIDs(receipt)).(Out)
		}
		return res, out, nil
	})
}

// Only typed admitted receipts may supply an original to the error path.
// A target ID, diagnosis, request ID or arbitrary response map is not a
// receipt. Never substitute the target of cancel/recovery for the attempt.
func admittedResponseID(out any) string {
	switch v := out.(type) {
	case state.Receipt:
		return v.ID
	case cancelOperationResult:
		if v.OperationID == v.CancelOperation.ID && v.OperationID != v.TargetOperationID {
			return v.OperationID
		}
	case operationRecoverResult:
		if v.ReviewedAttempt != nil && v.Recovery == nil && v.OperationID == v.ReviewedAttempt.ID && v.OperationID != v.View.OriginalID {
			return v.OperationID
		}
		if v.Recovery != nil && v.ReviewedAttempt == nil && v.OperationID == v.Recovery.Receipt.ID && v.OperationID != v.Recovery.OriginalID && v.OperationID != v.View.OriginalID {
			return v.OperationID
		}
	}
	return ""
}
