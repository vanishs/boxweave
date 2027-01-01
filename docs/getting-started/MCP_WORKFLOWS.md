# MCP workflow examples

[Quick start](QUICK_START.md) · [Usage guide](USE_BOXWEAVE.md) · [Tool catalog](../design/MCP_TOOLS.md) · [Release compatibility](RELEASE_COMPATIBILITY.md)

Most core examples here originated with v1.3.0 and remain valid when installed discovery agrees. Endpoint Forward uses the published Schema 10 / Layout v2 contract. Device passthrough requires v1.11.0 or a matching later build. For goal-oriented prompts, see [project recipes](PROJECT_RECIPES.md).

Use these examples after connecting an authorized MCP client. They illustrate tool names and JSON arguments, not shell commands or an additional API. An ordinary user can give the same instructions to an AI agent in natural language. Use actual installed discovery and native readiness before a mutation.

## Follow an original operation

For each mutation, generate a fresh idempotency key of 16–128 UTF-8 bytes; retain it and the original operation_id. The example keys below are illustrative, not reusable across independent runs. Replace placeholders with verified owned resource IDs and choose fresh names/paths. Wait for each original to reach a verified outcome before using its output as input to the next step.

Example read:

```json
{"operation_id":"<original-operation-id>","wait_ms":1000}
```

Call operation_get again as needed, following its actual next_action. A read timeout does not cancel the original. For guest Exec, inspect diagnostic.command_success and guest_exit_code separately from the Operation state. To read retained output, call operation_output_get:

```json
{"operation_id":"<exec-operation-id>","stream":"both","format":"text","limit":8192}
```

Honor the returned offsets and coverage. Text mode may fall back to base64 when bytes are not valid UTF-8. For failure, lost replies and UNKNOWN, see [interrupted work](USE_BOXWEAVE.md#if-work-is-interrupted).

## Create a persistent workspace

Check host_status and box_list first. Create a small Box with the default supported image. Tool: box_create.

```json
{"name":"hello-box","cpu":1,"memory_mib":1024,"disk_gib":10,"start":true,"idempotency_key":"example-create-box-001"}
```

After successful creation, obtain the exact Box UUID from the original receipt or owned inventory. Tool: box_wait_ready.

```json
{"box_id":"<box-uuid>","idempotency_key":"example-ready-box-001"}
```

Wait for readiness. Tool: box_exec.

```json
{"box_id":"<box-uuid>","argv":["uname","-a"],"timeout_ms":30000,"idempotency_key":"example-exec-box-001"}
```

Read the exact Exec output and exit status as above. Keep the Box UUID for future sessions. No need to recreate the Box when the client disconnects.

## Find and organize Boxes with user metadata (matching newer build)

Only use these fields if the installed catalog advertises them. Tool:
`box_create` (optional initial map shown alongside the required intent).

```json
{"name":"website-test","cpu":1,"memory_mib":1024,"disk_gib":10,"start":true,"user_metadata":{"project":"website","role":"test","stage":"development"},"idempotency_key":"example-meta-create-001"}
```

After the original succeeds, inspect the exact created UUID. Tool:
`box_list` (all predicates must match; stage only needs to exist).

```json
{"user_metadata_filter":{"project":"website","role":"test","stage":""},"limit":20}
```

Continue with the returned cursor, retaining the same query. Do not stop at
an empty page with a continuation. Tool: `box_update` on the chosen UUID.

```json
{"box_id":"<box-uuid>","user_metadata":{"set":{"stage":"review"},"remove":["role"]},"idempotency_key":"example-meta-patch-001"}
```

Read the original Operation and then `box_get` to verify the resulting map.
Never put credentials in metadata; it is visible in the guest and does not
grant authority. Check the [exact contract](../design/MCP_TOOL_CONTRACTS.md#instance-local-user-metadata)
for limits and unverified coverage.

## Create and inspect a small file

Tool: box_file_apply. Use a fresh path under an existing writable guest directory.

```json
{"mode":"create","box_id":"<box-uuid>","path":"/tmp/hello-box.txt","content_text":"Hello from BoxWeave\n","idempotency_key":"example-create-file-001"}
```

After settlement, read it with the guest's ordinary file tools (for example, box_exec with argv ["cat","/tmp/hello-box.txt"]). Exclusive creation is not overwrite or replace. For complex edits, use ordinary guest tools with the authorized client.

## Prepare an independent Volume without a Box

In v1.3.0, create an independent filesystem Volume. Tool: volume_apply.

```json
{"action":"create","name":"example-data","size_gib":2,"idempotency_key":"example-create-volume-001"}
```

Obtain the verified Volume ID. While detached, create a fresh directory and file using volume_apply, waiting for each original.

```json
{"action":"file_mkdir","volume_id":"<volume-id>","file":{"path":"/reports"},"idempotency_key":"example-volume-mkdir-001"}
```

```json
{"action":"file_create","volume_id":"<volume-id>","file":{"path":"/reports/hello.txt","content_text":"Hello from an independent Volume\n"},"idempotency_key":"example-volume-file-001"}
```

Tool: volume_list.

```json
{"mode":"files","volume_id":"<volume-id>","file":{"mode":"read","path":"/reports/hello.txt","format":"text"}}
```

Once file work has settled, attach to an eligible owned Box at an appropriate empty guest path. Tool: volume_apply.

```json
{"action":"attach","volume_id":"<volume-id>","box_id":"<box-uuid>","path":"/mnt/example-data","idempotency_key":"example-attach-volume-001"}
```

Verify the attachment and the actual guest file. Before detached file work or portable backup/export, quiesce dependent application processes, detach using the matching contract and verify detached state.

## Preserve and move Volume data

For an exact detached owned Volume, tool: volume_apply.

```json
{"action":"backup_create","volume_id":"<volume-id>","idempotency_key":"example-volume-backup-001"}
```

On success, use its backup_id with volume_list mode=backups to verify the retained backup. Export the chosen backup:

```json
{"action":"export","volume_id":"<volume-id>","backup_id":"<backup-id>","idempotency_key":"example-volume-export-001"}
```

On a native installation supporting direct export, omit backup_id to stream the current detached Volume without creating a retained native backup. Inspect the resulting sealed volume_backup Artifact with artifact_read mode=detail. Use exact verified size/digest and compatible range transfer if the destination is a different controller. To import a verified sealed archive already present on the target controller, use volume_apply:

```json
{"action":"import","name":"example-data-restored","artifact_id":"<sealed-volume-backup-id>","size_gib":2,"idempotency_key":"example-volume-import-001"}
```

Choose actual sufficient size rather than copying the example blindly. Import creates a new detached Volume; it does not overwrite the source. Verify contents before attachment. See [archive bounds and native requirements](../design/MCP_TOOL_CONTRACTS.md#independent-volume-portability).

## Deliver a generated file

Given an exact owned Box and a known regular output file, tool: artifact_apply.

```json
{"action":"from_file","source_box_id":"<box-uuid>","source_path":"/tmp/hello-box.txt","idempotency_key":"example-file-export-001"}
```

After original success, inspect the sealed metadata using artifact_read:

```json
{"mode":"detail","artifact_id":"<artifact-id>"}
```

For reading portable bytes use artifact_read mode=read, with the exact offset and an appropriate length (maximum 131072 bytes per read). For native controller-Host delivery of an eligible file or exported Volume backup up to 128 MiB, use artifact_apply action=export_local with the exact artifact_id, reviewed size and SHA-256, and a fresh idempotency key. The receipt is a verified copy on the controller Host, not the desktop or chat client's file system. Choose the [appropriate delivery route](ARTIFACT_HANDOFF.md) for the real destination.

## Preview a guest service with Endpoint Forward (matching new baseline)

Check that the installed catalog exposes `endpoint_forward_create`,
`endpoint_forward_list` and `endpoint_forward_delete`. Published Schema 10 /
Published Layout v2 builds starting with v1.8.0 use this contract. Older
stable builds expose a different port-forward contract; do not mix field names.

For an exact owned Box with a verified guest TCP listener on port 8080,
a loopback Host preview is a typical request to `endpoint_forward_create`:

```json
{
  "box_id": "<box-uuid>",
  "endpoints": {
    "listen": {"type": "tcp", "address": "127.0.0.1", "port": 18080},
    "connect": {"type": "tcp", "address": "127.0.0.1", "port": 8080}
  },
  "idempotency_key": "preview-owned-app-001"
}
```

Use actual available ports and matching policy. Poll the original
operation and retain the successful forward ID and resolved listener.
Use `endpoint_forward_list` to verify native identity, then check the
actual application from the intended client. For a managed Host Unix
listener, the listen endpoint contains only `type: unix`; see the
[Unix example](USE_BOXWEAVE.md#reach-a-guest-service-from-outside).
Never treat native device verification as application readiness. When
the preview finishes, delete the exact forward with a new idempotency
key and verify its removal.

## Attach a granted device (v1.11.0 and later)

For a stopped, non-stateful test Box with an existing operator grant for
`/dev/null`, use `box_device_apply`:

```json
{"box_id":"BOX_UUID","name":"probe","action":"add","config":{"type":"unix-char","source":"/dev/null","path":"/dev/probe"},"idempotency_key":"workflow-device-add-01"}
```

Poll the original Operation, then inspect `box_device_get`. Start the
Box, wait for readiness and use `box_exec` to test the character node
and write to it. Require the recorded guest exit code as well as the
Operation outcome. Stop, reread the exact device and pass its returned
configuration as `before` to remove it using a new idempotency key.
The [device guide](DEVICES.md) explains Host grants, other device classes
and the distinction between configuration and a hardware witness.

## Verify results and cleanup

Use the actual inventory, operation diagnostics and application-level witnesses. Review any retained data before deleting a workspace. Stop unused workspaces rather than deleting useful data. Volumes, backups, private images and Artifacts have independent lifecycles. Follow [cleanup](USE_BOXWEAVE.md#clean-up) and [credential management](CONNECT_MCP.md#end-or-change-access).

These examples are a starting point, not a universal installed acceptance suite. Exact schema compatibility does not prove the target's native storage, image, network or workload eligibility.
