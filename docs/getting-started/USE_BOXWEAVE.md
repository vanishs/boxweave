# Use BoxWeave for your projects

[Product overview and FAQ](../product/PRODUCT.md) · [Practical recipes](PROJECT_RECIPES.md) · [Quick start](QUICK_START.md) · [Connect an MCP client](CONNECT_MCP.md) · [MCP tool reference](../design/MCP_TOOLS.md)

BoxWeave gives an authorized MCP client infrastructure tools, not a preprogrammed development workflow. Tell your agent what to accomplish; it discovers the installed tool schemas and combines them to do the work.

## Start using your controller

This guide is for running your workloads and developing your own software in Boxes. You do not need to know BoxWeave's internal source or development harness. If you intend to change BoxWeave itself, use the [developer guide](../development/README.md).

Starting from an empty host? Follow the [quick start](QUICK_START.md). If already installed, use the [shared MCP connection guide](CONNECT_MCP.md) to connect with local/private Bearer or remote HTTPS/OAuth, verify authorization, discover tools and manage credentials. To update the controller, follow the [verified installer upgrade route](MANUAL_INSTALL.md#forward-only-controller-upgrade-new-baseline). After an upgrade, follow [client refresh](../process/VERSIONING.md#mcp-client-refresh-after-upgrade).

Tell the Agent the intended tasks and which resources it may manage. Ask it to retain a useful workspace or clean up disposable resources as appropriate. Installed tool discovery is authoritative; do not depend on memorizing parameters.

For an existing installation, check the [published compatibility boundary](RELEASE_COMPATIBILITY.md#published-schema-10--layout-v2-lineage) before upgrading. The clean Schema 10 baseline is not a migration from earlier versions. Use the [published release record](../../CURRENT_STABLE_RELEASE.md) and installed discovery to select matching examples.

## Your first useful task

A Box is a Linux workspace you can retain across sessions. You can use one Box for a small project or several Boxes for different roles. You don't have to pre-install the project's compiler, database or other dependencies on the physical host.

Once the client has discovered tools, try:

> Check the controller and list existing Boxes. Create a Box named my-workspace using a suitable Linux image. Wait for readiness, run uname -a and inspect disk space. Leave it running and report the Box identity, actual results and any limitations.

For subsequent work, tell the agent to reuse that exact workspace rather than creating a new one. It can identify an owned Box by its verified UUID. A Box creation receipt is not proof that guest commands are ready, and a stopped Box is not a deleted Box. Use the installed readiness and operation tools.

If this is your first deployment, use a small disposable workspace before attaching valuable data or exposing services. See [installation verification](MANUAL_INSTALL.md#4-verify-installation) and [connection verification](CONNECT_MCP.md#verify-the-connection).

### Choose an image

An empty `image_list(mode=catalog)` is normal on an otherwise ready controller. It lists operator-provided local aliases, not the remote image server or every cached image. The empty result may omit the catalog field. It does not download images, adopt cache entries or assign ownership. Check `host_status.native.default_image_local_ready` and readiness separately: false means the default source is selected on demand, not that the native cache is empty or Box creation must fail.

| Intent | Selection |
| --- | --- |
| Recommended Linux workspace | Omit image and image_id on Box Create. Existing local aliases boxweave-default then boxweave-ubuntu-24.04 take precedence; otherwise Incus may reuse or obtain the trusted images:ubuntu/24.04 source. |
| Explicit local operator choice | Use image=local:<alias> or the bare catalog alias from image_list. A missing explicit alias is refused, not silently replaced by a remote source. |
| Explicit trusted remote choice | Use image=images:ubuntu/24.04 or another supported container alias on the fixed trusted catalog. An admitted Create may need host-side download access; the guest internet flag is a separate network policy. |
| Reuse a prepared private image | Use image_list(mode=owned), then the verified image_id. Controller-local owned aliases are for detail lookup, not native catalog aliases. |
| Preserve an operator catalog source independently | Read its exact alias and full fingerprint, then image_apply(action=promote, catalog_alias, source_fingerprint, idempotency_key); verify the original and use its owned image_id. Expired or changed pins are refused; no adoption of the cached source. |

If you need an explicit local catalog alias, ask the authorized Incus operator to inspect the **exact controller Project**, confirm its intended container fingerprint and configure the alias using the native operator interface. This is not a BoxWeave MCP mutation. Do not ask an ordinary Agent to enumerate foreign caches, modify shared aliases or grant itself broader native access. A failed or stale alias should be reviewed before retrying with a new selection; retain original receipts. See [image contracts](../design/MCP_TOOL_CONTRACTS.md).

## Work with Boxes

### Before choosing an advanced capability

The examples cover the published Schema 10 / Layout v2 lineage, with device passthrough and writable Host Shares children available since v1.11.0. Independent Volume backups, archive export/import and detached Volume file access have been available since v1.3.0. Check the installed tool discovery and native capabilities before using a feature. For older controllers, use the [release compatibility guide](RELEASE_COMPATIBILITY.md) and the matching release's schemas.

| Goal | Useful tools |
| --- | --- |
| Create and inspect | `box_create`, `box_list`, `box_get`, `box_wait_ready` |
| Manage resources and power | `box_update` (including stopped rename), `box_start` (including resume), `box_stop` (including pause; stopping a paused Box is immediate), `box_delete` |
| Build and test | `box_exec`, `box_file_list`, `box_file_search`, `box_file_read`, `box_file_apply`, `box_file_transfer` |
| Observe | `box_log_read`, `box_get`, `host_status` |
| Reuse or preserve environments | `box_clone`, `box_snapshot_apply`, `box_backup_apply`, `box_import`, `box_rebuild`, `image_list`, `image_apply` |
| Manage storage and portable data | `volume_list`, `volume_apply`, `artifact_read`, `artifact_apply` |
| Connect workloads | `box_peer_set`, `endpoint_forward_list`, `endpoint_forward_create`, `endpoint_forward_delete` |
| Follow or recover work | `operation_get`, `operation_list`, `operation_output_get`, `operation_cancel`, `box_activity_get`, `operation_recover` |

### Organize workspaces with user metadata (matching newer build)

If installed discovery advertises `user_metadata`, use the optional map on
Create, Clone or Import to describe a workspace, for example
`{"project":"website","role":"test","stage":"development"}`. Inspect the
observed map using `box_get`; use the exact UUID for mutations. A
`box_update` patch explicitly sets or removes keys without replacing the
remaining metadata. `box_list` accepts `user_metadata_filter`, with exact
case-sensitive AND matching and an empty filter value for key existence,
plus optional exact `name` or `name_prefix`. `volume_list(mode=list)` can
filter by exact Volume `name` or `attachment=attached|detached`.
Follow `next_cursor` even when a page has no matches; a changed filter
requires a fresh scan.

Use descriptive, nonsecret values only: the map is visible in the guest and
does not confer authorization. Each key has a single value. Never include
the native `user.` prefix or reserved internal/cloud-init keys. The map is
bounded to 32 keys; an unverified map is not an empty map. Start/Stop,
Rebuild and disk-only Snapshot Restore retain current metadata; Clone/Import
use only explicitly supplied metadata. See [exact constraints and coverage](../design/MCP_TOOL_CONTRACTS.md#instance-local-user-metadata)
and [workflow examples](MCP_WORKFLOWS.md#find-and-organize-boxes-with-user-metadata-matching-newer-build).
This section describes the published Schema 10 / Layout v2 Endpoint Forward contract. Confirm the installed discovery before relying on it.

### Develop a project

> Create a development Box and a separate test Box. Clone my repository using an approved access method, install dependencies, run the tests and report the actual failures. Fix the code in the development Box and retest.

Use guest Git and Exec for ordinary code edits. Keep the reusable idempotency key and original Operation ID for each mutation. Use exact owned Box UUIDs for subsequent calls and wait for readiness before executing commands. Check the actual guest exit code separately from operation status.

### Work with long-running commands or a service

> In my development Box, build the project and run the tests. If the build takes time, track the original operation, obtain its real exit code and output, and report any remaining work. Do not start a second build just because a client response was interrupted.

Use the original Operation receipt for asynchronous work. On a pending result, follow its read-only next_action (for example operation_get with the returned operation_id and bounded wait_ms). A read wait expiring is not a guest timeout. For a completed Exec, diagnostic.command_success reports the observed exit outcome when available; SUCCEEDED alone does not mean the guest program exited zero. Read the original's output pages, not output from the cancel/recovery attempt. A cancel or reviewed recovery has its own attempt operation_id and does not replace the target original. Set a suitable guest command timeout (1000–900000 ms, or omit for the default). Output retention is bounded by the controller; choose the output read page size separately. Check the actual result and collect additional supported output pages if needed. The controller is not a general process supervisor. If a service should continue running after the initial command exits, use the guest's normal service manager or another appropriate application mechanism, and verify it is listening and healthy. A process started in a transient shell is not automatically a durable service.

### Reuse an environment or preserve data

> Stop my development Box and clone it into a new test Box. Keep the original. Create an independent volume for the test data and attach it to the new Box.

A clone has a fresh Box identity and network policy. Root snapshots and backups are not automatic copies of independent volumes. For root restore/rebuild, stop and inspect the target, review data replacement and follow the installed contract. For portable data, export a supported backup or image to a sealed Artifact, then import into a new Box where supported. See [tool contracts](../design/MCP_TOOL_CONTRACTS.md) for exact restrictions, attachment and staging rules.

### Size a workspace

Choose CPU count (1–64), memory_mib (128–262144 MiB) and disk_gib (2–2048 GiB). Defaults for a new Box are 1 CPU, 1024 MiB and 10 GiB. Independent Volumes accept 1–2048 GiB and default to 1 GiB. These are product input bounds, not a promise that your controller or native storage can provide the maximum. CPU count is not an exclusive physical-core reservation; Project aggregate quotas and backend support still apply. Inspect host_status for scoped capacity and storage witness, and box_get or volume_list for configured dimensions and observed usage. On resize, keep omitted fields unchanged; root disks and detached Volumes can only grow. If an original fails with a growth refusal, inspect its exact receipt and the current size before choosing a genuinely larger target. No automatic shrinking or cleanup. For aggregate Project quota changes, consult the authorized native operator; do not change controller/host settings merely because an input fits the public range.

### Use a shared GPU (matching GPU-capable build)

Discover `host_status.gpu_inventory` and the installed `box_update` schema. CPU-only Boxes require no GPU. Choose one eligible card from the current controller's inventory; its full lowercase PCI address, four-digit vendor ID and four-digit product ID must match. GPU inventory is layer-local observation, not a workload guarantee.

Create or identify the exact owned Box, stop it, then use `box_update` with `gpu_devices` containing one object with `pci`, `vendor_id` and `product_id` copied from the live card. Omit the field to preserve assignment; an explicit empty array detaches the verified managed GPU. Retain the original idempotency key, follow the Operation to its terminal state, and independently read `box_get.gpu_config_state` and `gpu_devices`. `CONFIGURED` is configuration evidence only. Start the Box and verify actual guest device access and the intended hardware workload, including guest exit and no software fallback. MCP Start/Restart preflight does not govern native Incus host-boot autostart; GPU-configured reboot behavior remains unverified. For a workload that needs explicit GPU revalidation before boot, choose `boot.autostart=false` and use the normal MCP Start after checking inventory. Guest driver/userspace and permission support vary; no host driver installation or permission widening is performed by BoxWeave.

Multiple owned Boxes can explicitly share a card; there is no exclusive reservation, GPU quota or guaranteed workload isolation. No create-time assignment, hotplug or multi-card support in this contract. Clone, Import and image-based Create are GPU-free even when their root data came from a GPU-enabled source. Stop and detach before snapshot restore or rebuild; explicitly reselect after the operation. Stop and owned Delete do not depend on continued GPU presence. Do not retry an UNKNOWN or adopt unmanaged/inherited device drift.

The scoped physical evidence is Intel HD Graphics 530 (i915, VA-API) on Incus 7.7, including sharing and supported configured-GPU forward upgrade. AMD/NVIDIA, nonroot access and nested L2 execution remain unverified. See [security](../design/SECURITY.md), [GPU contract](../design/MCP_TOOL_CONTRACTS.md#shared-gpu-candidate), and the [acceptance record](../development/GPU_SUPPORT_PLAN.md). Use the matching installed release's actual contract, not the current branch's instructions on an older build.

### Connect physical devices (v1.11.0 and later)

Choose the intended Box and ask the Host operator to approve the exact
source and device class. Discover `box_device_get` and `box_device_apply`
before editing. Stop the non-stateful Box, apply the configuration, wait
for the original Operation and read the actual device configuration back.
Start the Box and verify the intended node or interface and its real I/O
using `box_exec`. The [device guide](DEVICES.md) has examples for serial
and USB adapters, disposable block storage and dedicated NICs.

Managed device configuration changes require a stopped Box; eligible
existing optional rules can react to native hotplug while it is running.
Stop and remove device assignments before root snapshots, backups,
rebuild or transfer. Raw block storage is not independently reserved
by BoxWeave and must have an exclusive operator-managed consumer.
Physical NIC traffic is outside the managed eth0 isolation policy.

### Choose the right storage primitive

Before a destructive change, ask the agent to inspect the existing Box, identify independent Volumes, report what data would be affected, and verify a suitable retained copy. Plan backups for the application, not only the container filesystem.


| Want to… | Typical choice |
| --- | --- |
| Keep the current workspace | Retain the existing Box; stop it if no running work is needed |
| Try a change without modifying the original root environment | Clone a stopped source or supported owned snapshot |
| Reuse the same prepared toolchain for several new Boxes | Publish an owned private image and create new Boxes from it |
| Return to an earlier root filesystem state | Review a root snapshot restore or rebuild and its replacement semantics |
| Move a root environment to another compatible controller | Export a supported backup or image to a sealed Artifact, transfer and import |
| Keep application data separate from root changes | Use an independent volume and plan its own snapshots/copies/backup |
| Read or explicitly edit operator-selected Host data (Layout v2) | [Host Shares](HOST_SHARES.md): fixed per-generation input under `/mnt/shares`; read-only by default, explicitly published writable children since v1.11.0. No arbitrary MCP path or Volume lifecycle. |
| Exercise a storage driver against a raw device | [Device passthrough](DEVICES.md): operator-reserved Unix block node, not included in Box archives. Prefer an independent Volume for ordinary persistent filesystem data. |

For independent filesystem Volume portability in v1.3.0 and matching later builds, detach the Volume before creating a backup, exporting or accessing its files. Use volume_apply backup_create/backup_delete and volume_list mode=backups for retained backups; use export with optional backup_id to seal a portable volume_backup Artifact. Import with artifact_id, a fresh name and explicit size_gib to create an independent Volume. Direct detached file access uses volume_list mode=files and volume_apply file_create/file_mkdir; use file_export/file_import with sealed file Artifacts for larger transfers. These do not create a helper Box or overwrite existing files. Attach only after file work settles. Usage mode separates configured size, native usage and shared pool/Project observations; it does not guarantee writable space. See the [Volume contracts](../design/MCP_TOOL_CONTRACTS.md#independent-volume-portability) for archive and transfer bounds.

Do not treat a snapshot as a complete disaster-recovery strategy. Quiesce applications where needed for consistent data, keep copies appropriate to the failure you want to recover from, and verify restore/import eligibility. Volume operations have their own attachment and restore requirements. The [archive and storage contracts](../design/MCP_TOOL_CONTRACTS.md#root-snapshots-backups-import-and-independent-artifacts-p4) define exact behavior.

### Detached Volume workflows in v1.3.0

You can prepare or inspect persistent data without creating a helper Box. Use a detached owned filesystem Volume and the new nested file arguments. For example, create a directory with `volume_apply(action=file_mkdir, volume_id=..., file={path:"/reports"})`, then list it with `volume_list(mode=files, volume_id=..., file={mode:"list",path:"/reports"})`. Use a distinct idempotency key for each mutation. Exclusive file creation supports at most 64 KiB of inline content; larger regular files up to 128 MiB can be imported from or exported to sealed file Artifacts. Existing files are not overwritten.

For a portable copy of the entire detached filesystem Volume, create a managed backup if you need a retained native backup, or use direct export where the native capability supports it. Export seals an independent `volume_backup` Artifact. Check its size, SHA-256 and provenance, then use the supported range transfer and import route to create a new independent Volume. Import requires an explicit size and a fresh name; it does not restore into the source Volume. Verify the imported contents before attaching it to a Box. The archive limit is 2 GiB; controller-Host delivery has a separate 128 MiB limit. See the [Volume portability contract](../design/MCP_TOOL_CONTRACTS.md#independent-volume-portability).

### Inspect files and move data

Use file list/stat/tree and bounded filename, text or regex search; inspect completeness before assuming a file is absent. Read bytes, text, lines, head, tail or digest, including ordered batch reads. Use explicit coverage and partial reasons. Read, create, staged file transfer and Artifact reads have different limits; consult the [current contracts](../design/MCP_TOOL_CONTRACTS.md) and installed schemas.

For a regular file within the existing transfer limit, prefer native same-controller copy or file Artifact operations over relaying base64 through your MCP client. For an operator-authorized local download of a sealed file Artifact, see [Artifact handoff](ARTIFACT_HANDOFF.md). Choose the destination explicitly: the MCP export_local action and the native CLI deliver to the controller Host, while the optional Python client copies to its own local machine. They do not automatically deliver to a chat client or cross a nested layer. For staged uploads, honor the negotiated next_range, digest and remaining attempt budget; if the remaining slots cannot complete the upload, inspect the original and safely abort rather than retry futile chunks. For data pages, next_offset is provided only when another starting offset is admissible; offset_limit does not mean EOF. A partial prefix digest or a single log page SHA-256 is not a complete file/log digest. Live observations may change between requests.

Inspect host_status.stage_capacity_status and stage_capacity before large staging work. UNVERIFIED means the ledger observation failed, not zero reserved space. The Artifact reservation is Project-scoped; unreleased file-transfer stages have controller-wide accounting. Filesystem available-byte observations can refer to the same backing filesystem: never add them or treat them as allocated capacity. A stage capacity refusal may require storage review or exact eligible cleanup, not waiting for a resource lock. Unreleased UNKNOWN reservations remain protected. After unlock, an unverified Artifact or transfer is history and no longer occupies a live reservation; abort or Artifact delete is leftover cleanup. See the installed contract for current file/archive bounds.

Exclusive create, mkdir and ordered batch_create are supported; partial effects are recorded and not rolled back. Conditional replace/delete is unsupported, and literal preview is read-only. Use guest Git or Exec for normal edits. Stopped ordinary rootfs access depends on matching ready storage and actual confined native file admission; do not assume every backend or lifecycle state supports every file operation.

## Connect workloads

> Create an app Box and a database Box. Allow the app Box to reach the database Box privately, without granting the reverse direction. Test the actual application connection.

Peer grants are directional and apply only to owned Boxes. Private communication is denied by default. On a LAN-boundary build, enabling internet also allows ordinary unicast LAN destinations over the reviewed exit; disabling internet denies both LAN and WAN. A confirmed Peer grant does not block ordinary start, stop, restart or update, including the internet switch. A live Forward still requires dependency review before those lifecycle changes. Published v1.7.1 also refuses stop and autostart-off while a confirmed Peer grant exists. Image creation still uses the guest internet flag as a separate network policy.

For access from outside the Box, `endpoint_forward_create` publishes a guest TCP, UDP or Unix stream service to a Host endpoint. TCP/UDP network addresses default to `127.0.0.1`; Unix listeners receive a controller-allocated private Host pathname. UDP listen requires UDP connect. LAN or public binds require explicit acknowledgement and operator-approved policy. Verify the service from the intended client: a native forward is not proof that the application is listening or reachable.

### Choose a route for the actual client

| Goal | Resource or connection |
| --- | --- |
| Agent manages Boxes | Authenticated MCP connection; default loopback |
| App Box reaches Database Box | Explicit directional Peer grant |
| Host process reaches a guest TCP or UDP service | Host network listener with the corresponding Endpoint Forward; prefer loopback |
| Host process uses a private Unix stream listener | Managed Host Unix endpoint on the matching new baseline; verify the application and permission model |
| Remote user views a guest application | Approved separate network/proxy path to the application endpoint |

The new endpoint API allows seven protocol pairs; see [native forwarding](../design/NETWORK.md#native-forwarding). Endpoint Forward exposes an owned guest service at its Host; it does not expose an arbitrary Host service inside a Box. Check the exact installed contract, particularly on the older stable lineage.

### Private service testing

For a multi-Box integration, choose the roles first. Install and start each application in its own Box; verify local readiness. Grant the minimum intended directional peer relationship. Then test the actual application from the source Box and, where relevant, verify the reverse/ungranted path is still denied. Revoke the temporary grant when the test finishes. The private peer grant is an owned Box pair, not a general firewall rule or per-port access list.

### Reach a guest service from outside

For example, if a web application listens on port 8080 inside an owned Box, an available loopback port such as 18080 on the controller can be forwarded to that guest port. Ask the agent to inspect the guest listener, create the authorized forward, poll its original operation and verify the application from the controller host. To view it from an SSH-connected workstation, use the same local-forward pattern as the [MCP connection guide](CONNECT_MCP.md#ssh-local-port-forwarding-lan-vpn-or-remote-ssh), substituting the application port. This is an application connection, not an MCP URL. Delete the exact managed forward when the test is finished.

For the new baseline, the tool accepts independent endpoints, for example:

```json
{
  "box_id": "REPLACE_WITH_OWNED_BOX_ID",
  "endpoints": {
    "listen": {"type": "unix"},
    "connect": {"type": "unix", "path": "/run/my-app.sock"}
  },
  "idempotency_key": "publish-my-app-once"
}
```

Poll `operation_get` for the original create. Use the resolved `endpoints.listen.path` and `forward_id` from its successful receipt; check `endpoint_forward_list` for current verified identity, then test the application separately. Delete by `forward_id` with `endpoint_forward_delete`. Use a new idempotency key for a distinct operation. The old `port_forward_*` API and flat request fields are not exposed on this fresh baseline.


> My app is listening on its guest service port. Create a loopback TCP forward using an available host port, verify the application from the controller host, and report the address. Do not publish it to the Internet.

Choose an explicit LAN/public bind only when needed and authorized. A forwarded application endpoint and the MCP management endpoint are different: you do not need to expose MCP just to reach an application, and an MCP tunnel does not automatically publish guest applications. The operator owns external HTTPS, DNS and access decisions. See [network policy](../design/NETWORK.md) and [MCP connections](CONNECT_MCP.md).

## If work is interrupted

| Observation | Next useful action |
| --- | --- |
| Client times out without a result | Search for the original Operation; reuse the same idempotency key only for identical intent. |
| Original still ADMITTED, RUNNING or VERIFYING | Read the original status with a bounded wait; do not submit a duplicate. |
| Original SUCCEEDED but Exec exit is nonzero | Read stdout/stderr and the actual exit code; debug the guest program. |
| Original FAILED | Inspect the proven failure and any partial effects before deciding on a new task. |
| Original UNKNOWN | Preserve the original ID. Inspect it, then unlock if later work must proceed. Do not replay the native effect. |
| Resource busy | Identify the exact affected original and wait or use the supported recovery route; do not remove locks manually. |

For exact tool argument examples, see [MCP workflow examples](MCP_WORKFLOWS.md).

Find the original Operation ID using `operation_list` or `box_activity_get`. Read its status with `operation_get` and original Exec output with `operation_output_get`. Output retention is bounded.

An UNKNOWN operation means its final effect could not yet be proved; it is not a Box power state. Follow this path:

1. Find the original with `operation_list` or `box_activity_get`, then read it with `operation_get`.
2. Inspect it with `operation_recover` `mode=inspect`.
3. If later work must proceed, unlock that original with `operation_recover` `mode=unlock` and a new idempotency key. Unlock retires protection only. The original stays UNKNOWN. Unlock does not change Incus, replay the effect, or settle the result.
4. After unlock, look at leftover Boxes, files, Artifacts, Peer grants or forwards with ordinary reads. Handle leftovers with ordinary Stop, Delete, abort, delete or a later grant. Those later operations do not rewrite the original UNKNOWN.
5. Reconcile only when independent proof exists. Reviewed discard, Project repair and contained-local close remain optional specialized leaves.

Do not blindly replay, erase or adopt an uncertain effect. For installed-service, authorization or offline recovery issues, follow [Doctor and Recover](../process/DOCTOR_RECOVER.md). See also [UNKNOWN and unlock](../design/UNKNOWN_UNLOCK.md).

Matching newer builds also permit a narrowly verified pinned-only Delete of
an independent stopped Box when other stopped pinned Boxes retain eligible
Box-local UNKNOWNs. Shared dependencies, active work, same-target claims,
unproved observations and other blockers still require their normal review.
Do not interpret an independent success as resolution of another original.
The operator's [maintenance plan](MANUAL_INSTALL.md#forward-only-controller-upgrade-new-baseline)
separately determines upgrade and retirement eligibility.

## Run BoxWeave inside a Box

A nesting-capable Box can host another independent BoxWeave controller. Create the containing Box with `security.nesting=true`, prepare Incus inside it, then install the matching release on that host. Connect to the inner controller with its own credentials. Default first-layer nesting and deeper experimental stacks are different; read [nested BoxWeave](NESTED_BOXWEAVE.md) and the [recorded results](../verification/NESTED_BOXWEAVE_RESULTS.md) before planning more than one nested controller. `security.nesting` does not prove nested Incus or per-depth AppArmor isolation.

## Inspect an existing environment

Use host_status for this controller's observed readiness and build identity, box_list/get for its owned inventory and resource samples, and box_log_read for supported native instance logs. Guest application logs can also be inspected with guest commands or supported file reads. These are not unrestricted host log or filesystem access.

For a failed test, distinguish failure of the guest program from failed operation admission, incomplete native effects or an unavailable connection. Keep the original evidence. An Agent can report partial success or a specific blocker without abandoning unrelated work. For service/installer issues, follow [Doctor and Recover](../process/DOCTOR_RECOVER.md).

## Optional MCP Resource reads

Clients supporting MCP Resources can follow typed file links returned by supported file tools. The [Resource contract](../design/MCP_TOOL_CONTRACTS.md#mcp-native-file-resources-p2) defines authorization, size limits and supported file types; links are not immutable snapshots or public download URLs. For unsupported clients or larger files, use bounded file reads or the matching transfer workflow.

## Clean up

Keep any data or artifacts you need. Review attachments, device passthrough, forwards and peers, stop the Box, and delete only the intended owned resource. The supported dependency-aware delete path can remove confirmed owned forwards and peers as part of its original operation; inspect its receipt and final state. Independent volumes, images and artifacts have their own lifecycles. After cleanup, inspect the resulting inventory and the exact original receipts; check for intentionally retained storage and removed forwards. To end access for a client, follow [credential and connection cleanup](CONNECT_MCP.md#end-or-change-access).
