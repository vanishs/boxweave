# Operation attribution and continuity — one domain contract, no workflow engine

This reference explains the current multi-Agent ownership and continuity boundary. See [security](SECURITY.md), [tracking](TRACKING_CONTEXT.md), [operations](OPERATIONS.md), [MCP contracts](MCP_TOOL_CONTRACTS.md) and [current acceptance](../verification/ACCEPTANCE.md). The [original S2 design and phase assignments](https://github.com/vanishs/boxweave/blob/361d8b9dc8f6358ec7ed96f8af02052a74c162e5/docs/design/AGENT_OPERATION_CONTINUITY.md) and [historical TC evidence](../history/verification/CONTINUITY_ACCEPTANCE.md) are not current development gates.

## Identity and data ownership (immutable boundary)

| ID | Owner / meaning | Security and lifespan |
|---|---|---|
| `actor_id` and `token_id` | **Server-authenticated principal** from v1 `req.Extra.TokenInfo` (currently credential/token ID; verify actual mapping). | Only trusted per-request authorization source, distinct from any caller label. Credential identity and stable Actor attribution follow the [authentication contract](SECURITY.md). Do not silently equate clients with human identities. |
| `work_ref` | **Optional client-supplied bounded opaque label**, e.g. `project-x/test-cycle`. | Groups related operations across multiple Agents, controller-local only. Not unique, secret, access control, scheduled job or guarantee of common ownership. |
| `agent_ref` | **Optional client-supplied bounded opaque execution label**, e.g. `agent-007`. | Descriptive/audit grouping only; callers can spoof it. Do not present it as a verified identity. Separate token per Agent if dependable attribution is needed. |
| `request_id` | One MCP transport attempt. | New on retries, log safe method/status/duration; never user authority. |
| `tracking_id` | One logical request and original operation evidence. | Reused when idempotent duplicate returns original record. |
| `operation_id` | One durable BoxWeave mutation receipt. | Stable authoritative handle across restarts and cross-client reconnects within authorization; may be UNKNOWN. |
| `native_operation_id` | Upstream Incus Operation handle. | Stored as evidence when available, may expire; always verify actual exact UUID/native postcondition. |
| `taskId` | **Future** MCP Tasks extension protocol handle. | Not implemented; separate TTL/access control from durable original Operation. |

**No new identity service.** Explicitly don't infer a reliable Agent identity from MCP `clientInfo` (identifies the software), Session ID, IP, HTTP header or self-declared `_meta`. Multi-Agent attribution can use distinct existing revocable tokens without introducing Agent registration.

## Safe correlation contract

- Prefer a **namespaced optional request `_meta`** on modern SDK clients, but treat it as untrusted. On clients that cannot supply custom `_meta`, *allow* optional `work_ref` and `agent_ref` as arguments on existing mutation tools. Use exactly **one normalized correlation** for the request; if both are present and disagree, **reject pre-admission** with typed invalid input and no effect, rather than guess. Absent is valid and backward compatible. Use the actual SDK contract and implementation.
- Validation design: UTF-8 ASCII-safe `[A-Za-z0-9._/-]`, 1–96 bytes per field, no `..` path meaning, colon/protocol keywords, whitespace, control chars, raw URLs, secrets or tokens. Use as **opaque identifiers**, not filesystem names, path join, access tokens or SQL fragments. Never store the whole client `_meta` blob. Cap/canonicalize once at ingress, identical across tool types. The actual tool schemas and source determine accepted syntax and limits.
- The original **accepted mutation** persists those two labels (or NULL) once at admission with authenticated actor, layer, original idempotency key digest, immutable intent, target and timestamps. A retry of the original key with identical intent returns **original IDs and original labels**, even if later caller-supplied labels differ. For predictability, **reject contradictory later attribution as conflict** rather than silently relabel history; never re-dispatch. A second caller with a *different actor* cannot inherit the first caller's idempotency scope by copying a label or key.
- Keep **read-only** Tool calls lightweight: request ID and correlation in protected local redacted audit if useful, but do **not** invent `operation_id` or persist every `operation_get` poll as a new Operation. Protect SQLITE under I/O stress; optional bounded metrics rather than unbounded read-event writes.
- Database and migration eligibility follow the [current state source](../../internal/state/store.go) and [installation compatibility contract](../getting-started/MANUAL_INSTALL.md#forward-only-controller-upgrade-new-baseline). Preserve original durable effects, ownership and uncertain results.
- Privacy/retention: only safe short identifiers, the existing bounded operation phase/summary, no raw arguments/env/guest output/prompt/system instructions/private host info. Redaction before local audit and before Tool result. Use cursor pages/limits; no unbounded full history scan as a remote Tool.

## Query/visibility semantics: reuse existing `operation_list`

- Use `operation_list` (read) with optional filters `work_ref`, `agent_ref`, `actor_id` (authorized administrative use), action, state, time range and existing opaque cursor/page limit. **No `agent_list` or `task_list` Tool.** Implement efficient layer+actor/status/time/work indexes when supported by measured queries; stable `created_at,operation_id` ordering and cursor scopes binding filter/actor/layer prevents pagination leaks when data changes.
- **Authorization order:** verify the request's active Bearer credential, durable token ID, controller Layer and owned resource boundary first; only then apply untrusted work/Agent metadata, actor filters, signed cursors and time ranges. Every approved Actor may inspect original same-Layer Operation evidence for continuity; no Actor can reuse another Actor's original idempotency namespace or access a foreign Layer/Project/Box. Exec output remains bounded and sensitive.
- **Two truth types:** `operation_list` is a search index, not an Agent task-completion report; `operation_get(original_id)` plus exact native readback are operation truth. Empty results never prove native work did not happen. Reject unauthenticated/expired/revoked credentials and cross-Layer access without disclosing hidden IDs through counts or cursors.

## Typed response and safe next-step hints

An admission response can convey a **small SDK-typed structured Tool result**, for example **illustrative only**:

```json
{
  "tracking_id": "opaque-original-tracking",
  "operation_id": "opaque-original-operation",
  "state": "RUNNING",
  "work_ref": "project-x/test-cycle",
  "agent_ref": "agent-007",
  "evidence": { "native_operation_recorded": true, "postcondition_verified": false },
  "next_action": {
    "kind": "READ_OPERATION",
    "tool": "operation_get",
    "operation_id": "opaque-original-operation",
    "wait_ms": 0
  }
}
```

Do not invent progress percentages or auto-link to guest logs. A failed/denied *pre-admission* call gets safe `tracking_id`, typed reason and **no** fake Operation. Terminal receipt should distinguish transport/request success, BoxWeave verified state and guest command `exit_code`/`command_success`. `UNKNOWN` next action is **read original / host-local manual review** only; no “retry box_create/delete/Exec” hint. Keep optional `next_action` deterministic finite vocabulary (`READ_OPERATION`, `READ_OUTPUT`, `INSPECT_OWNED_BOX`, `HOST_LOCAL_REVIEW`, `NONE`), no arbitrary call descriptors/URLs/text commands. Responses should be small, bounded, status-scoped; protocol clients without rich UI still receive clear text fallback, without secrets. Use the actual result schema and supported next_action values.

## MCP features mapping

- **Middleware:** SDK receiving middleware observes `method/tool`, actor, safe normalized labels, request ID, duration, error class and *existing* receipt ID. Handler/database carries authoritative admitted IDs; middleware cannot fabricate successful native results. No generic event bus or second tracing database.
- **`_meta`:** client-provided correlation namespaced from framework's own reserved keys; absence is normal, legacy clients use optional existing arguments; do not require custom metadata to complete a Box operation.
- **Progress:** SDK `NotifyProgress` only with supplied token for a live in-flight short read or a meaningful admission step, and only if tested client renders it; underlying execution persists separately. Default no perpetual HTTP call or duplicate heartbeat daemon.
- **Annotations + caching (extra low-cost leverage):** classify read-only vs potentially destructive truthfully, cache private authenticated views as `private` with minimal TTL, avoid `IdempotentHint` for mutations unless same-arguments repeat safety is genuinely established. Annotation is a hint, never authorization. New SDK protocol `2026-07-28` lacks old ping/KeepAlive; no fake liveness.
- **MCP Tasks:** stay with existing `CallToolResult` and one durable Operation journal; the [separate future adapter](../history/research/MCP_TASKS_EXTENSION_SEAM_2026-11-10.md) can eventually project a protocol task handle **only after pinned Go SDK and real client support**. Checkpoint `work_ref` is not MCP `taskId`.

## Task Checkpoint belongs to the Agent/workflow, not BoxWeave

**Lightweight, optional [checkpoint template](../development/TASK_CHECKPOINT_CONTRACT.md)** is a client/workflow-owned file or other external artifact: objective, last Agent attempt, *client-observed* Git SHA/dirty state where relevant, evidence IDs, previous decisions, next safe action and do-not-repeat keys. It is a **format/convention**, not an automatic BoxWeave writer, parser or task memory. The checkpoint must never contain credentials/secret guest content and has a format version and update time.

**Discovery and execution boundary:** MCP `tools/list` advertises generic `box_exec` and `operation_get/list/output_get`, not a Git-state or Checkpoint Tool. An Agent may decide to call `box_exec` with guest `git` commands (for example `git rev-parse HEAD`, `git status --porcelain`) and interpret the bounded output; BoxWeave journals generic guest Exec/Incus receipts and **does not** match Git commands, extract Git-specific schema state or record a Checkpoint automatically. The Agent/test harness must explicitly save the derived state in its own file/Git/workflow store and tell a successor where to find it; reconnecting an MCP client alone cannot restore the broader work context. No `checkpoint_save/get` Tool, guest Git tracker, inner L1 controller awareness, prompt/memory storage or scheduler is provided.

**Resume example:** (1) recover available original task instructions and checkpoint if one exists; (2) use trusted auth to query `operation_list(work_ref)` / exact Operation; (3) independently check Git/native Box/CI state; (4) classify each action as verified DONE, still RUNNING, UNKNOWN or NOT_ADMITTED; (5) only then decide next safe action with original keys and authorization. Missing checkpoint or absent Tool result means **investigate**, not retry. Two simultaneous Agent checkpoint writers must use the external store's revision/Git conflict protection, not BoxWeave's Operation journal as a distributed collaboration lock.
