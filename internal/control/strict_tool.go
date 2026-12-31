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
const serverContinuityInstructions = `BoxWeave provides self-hosted Linux containers for AI agents. Manage only owned resources in the configured Incus Project. Admitting a durable Operation does not mean the work is done. Use a distinct idempotency_key (16..128 UTF-8 bytes) per change; reuse it only for exact retries. After interruption, check the original ID with operation_get or find it with operation_list first. UNKNOWN or missing records never justify a new-key retry.
Resources: a Box runs the guest. An Image supplies its root filesystem. Box snapshots, backups and clones exclude independent Volumes; back them up separately. Volumes survive Box deletion. Artifacts carry files and archives. Host means this controller's host, not the guest or an outer layer.
Discovery: use tools/list and host_status for capabilities, box_list and box_get for exact owned IDs and current state. Follow next_cursor even on empty pages; restart pagination if scope changes. Partial or unavailable results do not prove absence or success. Observed capacity is not a reservation. Tool hints do not grant permission.
Operations: poll operation_get for progress, diagnostic and next_action. A polling timeout or disconnect does not mean work stopped. Check results after SUCCEEDED and partial effects after FAILED. RESOURCE_BUSY and UNKNOWN_BLOCKER mean the new request was not admitted. For RESOURCE_BUSY, wait for the blocking Operation. Unrelated work can continue.
UNKNOWN means the outcome is unproved, not necessarily blocked. For UNKNOWN_BLOCKER, use operation_recover mode=inspect on the blocking ID. Check recovery_navigation and box_activity_get evidence. If protection still blocks work, you can explicitly choose mode=unlock. It leaves the original UNKNOWN and does not stop, undo or repeat work. Check actual resources before continuing. Optional mode=reconcile requires proof of the original outcome.
Guest: Running is not readiness; use box_wait_ready. Run commands with box_exec and read output with operation_output_get. Default box_exec records output after the command ends. mode=attached allows live output reads and cancel while this controller holds the sockets. Operation SUCCEEDED does not guarantee guest exit 0.
Files: use box_file_list/read/search, box_file_apply for new files and box_file_transfer for larger uploads. Reads are inline by default; resource links are optional. Follow raw-byte offsets and verified progress. A range digest covers only that range. Sealing an Artifact verifies bytes, not importability. Unlocking an UNKNOWN upload does not make it resumable.
Network: internet controls WAN and ordinary LAN access. box_peer_set grants directional private Box access. Use endpoint_forward_create/list/delete to publish a service to this Host (TCP/UDP/Unix stream). Listeners default private; external IPs require explicit authorization and Host policy. Unix listeners use managed Host paths only; no reverse publication. Verify application reachability separately.
Nesting: a Box can host another controller. security.nesting does not prove nested Incus works or per-layer AppArmor isolation. Read host_status and box_get first. Try the default path first: do not disable AppArmor, enable lowlevel, or change child AppArmor. If nested Incus init fails with apparmor_parser 243, or a child start fails on an unconfined transition or BPF, keep the original error. Never disable Host or ancestor AppArmor, and never use unconfined or privileged guests. On some hosts a lab path may succeed: inner daemon INCUS_SECURITY_APPARMOR=false, inner Project lowlevel=allow, child lxc.apparmor.profile=unchanged. That path is not recommended, is not guaranteed, and weakens inner isolation. Warn the user and wait for explicit confirmation before any of those changes.
History: box_activity_get is a bounded record, not an atomic or global view. work_ref and agent_ref are labels, not identity or authority. Actors cannot reuse another Actor's idempotency identity. BoxWeave records Operations, not Agent plans, conversations or Git checkpoints.`

// Each mutating tool still includes a short reminder for clients that omit
// initialize instructions; the server enforces original-key/UNKNOWN safety.
const mutationContinuityHint = " Reuse idempotency_key only for exact retries. Unsure? Use operation_get on the original Operation."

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
		profile.Enum = []any{"unset", "unchanged", "generated"}
		dropSchemaProperty(schema, "security.privileged")
	}
	if tool.Name == "box_device_apply" {
		schema.Properties["action"].Enum = []any{"add", "set", "unset", "remove"}
		schema.Properties["before"].Description = "Complete devices[name] from box_device_get for set, unset and remove. Omit for add."
		schema.Properties["config"].Description = "Full configuration including type for add or nonempty patch for set. Type and source identity cannot change. Omit otherwise."
		schema.Properties["keys"].Description = "Unset only. Nonempty list of distinct optional properties. Preserve order on retry."
		schema.Properties["name"].Description = "Local device name without bwdev- prefix. eth0 and root are reserved."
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
		schema.Properties["mode"].Enum = []any{"start", "restart", "resume"}
	}
	if tool.Name == "box_stop" {
		schema.Properties["mode"].Enum = []any{"stop", "pause"}
	}
	if tool.Name == "volume_list" {
		schema.Properties["mode"].Enum = []any{"list", "detail", "attachments", "usage", "snapshots", "backups", "files"}
		if p := schema.Properties["attachment"]; p != nil {
			p.Enum = []any{"attached", "detached"}
		}
		file := schema.Properties["file"]
		file.AdditionalProperties = &jsonschema.Schema{Not: &jsonschema.Schema{}}
		file.Properties["mode"].Enum = []any{"list", "stat", "tree", "read", "digest", "search"}
		file.Properties["search_mode"].Enum = []any{"filename", "text", "regex"}
		file.Properties["format"].Enum = []any{"text", "base64"}
	}
	if tool.Name == "volume_apply" {
		schema.Properties["action"].Enum = []any{"create", "copy", "snapshot_copy", "resize", "update", "attach", "detach", "delete", "snapshot_create", "snapshot_restore", "snapshot_delete", "snapshot_update", "backup_create", "backup_delete", "export", "import", "file_create", "file_mkdir", "file_export", "file_import", "file_tree_import", "file_tree_export", "file_tree_copy"}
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
		key.Description = "16..128 UTF-8 bytes; reuse only for exact retries."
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

func dropSchemaProperty(schema *jsonschema.Schema, name string) {
	delete(schema.Properties, name)
	if len(schema.PropertyOrder) == 0 {
		return
	}
	kept := schema.PropertyOrder[:0]
	for _, current := range schema.PropertyOrder {
		if current != name {
			kept = append(kept, current)
		}
	}
	schema.PropertyOrder = kept
}
