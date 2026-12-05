# Use BoxWeave for your projects

[Quick start](QUICK_START.md) · [Installation](MANUAL_INSTALL.md) · [MCP tool reference](../design/MCP_TOOLS.md)

BoxWeave gives an authorized MCP client infrastructure tools, not a preprogrammed development workflow. Tell your agent what to accomplish; it discovers the installed tool schemas and combines them to do the work.

## Start using your controller

This guide is for running your workloads and developing your own software in Boxes. You do not need to know BoxWeave's internal source or development harness. If you intend to change BoxWeave itself, use the [developer guide](../development/README.md).

Starting from an empty host? Follow the [quick start](QUICK_START.md). If already installed, use the [shared MCP connection guide](CONNECT_MCP.md) to connect with local/private Bearer or remote HTTPS/OAuth, verify authorization, discover tools and manage credentials. After an upgrade, follow [client refresh](../process/VERSIONING.md#mcp-client-refresh-after-upgrade).

Tell the Agent the intended tasks and which resources it may manage. Ask it to retain a useful workspace or clean up disposable resources as appropriate. Installed tool discovery is authoritative; do not depend on memorizing parameters.

## Work with Boxes

| Goal | Useful tools |
| --- | --- |
| Create and inspect | `box_create`, `box_list`, `box_get`, `box_wait_ready` |
| Manage resources and power | `box_update`, `box_start`, `box_stop`, `box_delete` |
| Build and test | `box_exec`, `box_file_list`, `box_file_search`, `box_file_read`, `box_file_apply`, `box_file_transfer` |
| Observe | `box_log_read`, `box_get`, `host_status` |
| Reuse or preserve environments | `box_clone`, `box_snapshot_apply`, `box_backup_apply`, `box_import`, `box_rebuild`, `image_list`, `image_apply` |
| Manage storage and portable data | `volume_list`, `volume_apply`, `artifact_read`, `artifact_apply` |
| Connect workloads | `box_peer_set`, `port_forward_list`, `port_forward_create`, `port_forward_delete` |
| Follow or recover work | `operation_get`, `operation_list`, `operation_output_get`, `operation_cancel`, `box_activity_get`, `operation_recover` |

### Develop a project

> Create a development Box and a separate test Box. Clone my repository using an approved access method, install dependencies, run the tests and report the actual failures. Fix the code in the development Box and retest.

Use guest Git and Exec for ordinary code edits. Keep the reusable idempotency key and original Operation ID for each mutation. Use exact owned Box UUIDs for subsequent calls and wait for readiness before executing commands. Check the actual guest exit code separately from operation status.

### Reuse an environment or preserve data

> Stop my development Box and clone it into a new test Box. Keep the original. Create an independent volume for the test data and attach it to the new Box.

A clone has a fresh Box identity and network policy. Root snapshots and backups are not automatic copies of independent volumes. For root restore/rebuild, stop and inspect the target, review data replacement and follow the installed contract. For portable data, export a supported backup or image to a sealed Artifact, then import into a new Box where supported. See [tool contracts](../design/MCP_TOOL_CONTRACTS.md) for exact restrictions, attachment and staging rules.

### Inspect files and move data

Use file list/stat/tree and bounded filename, text or regex search; inspect completeness before assuming a file is absent. Read bytes, text, lines, head, tail or digest, including ordered batch reads. Use explicit coverage and partial reasons. Read, create, staged file transfer and Artifact reads have different limits; consult the [current contracts](../design/MCP_TOOL_CONTRACTS.md) and installed schemas.

Exclusive create, mkdir and ordered batch_create are supported; partial effects are recorded and not rolled back. Conditional replace/delete is unsupported, and literal preview is read-only. Use guest Git or Exec for normal edits. Stopped ordinary rootfs access depends on matching ready storage and actual confined native file admission; do not assume every backend or lifecycle state supports every file operation.

## Connect workloads

> Create an app Box and a database Box. Allow the app Box to reach the database Box privately, without granting the reverse direction. Test the actual application connection.

Peer grants are directional and apply only to owned Boxes. Private communication is denied by default; outbound internet for ordinary image creation is enabled unless explicitly disabled.

For access from outside the Box, a native TCP/UDP forward maps a host listener to a guest port. The default bind is loopback. LAN or public binds require explicit acknowledgement and operator-approved policy. Verify the service from the intended client: a native forward is not proof that the application is listening or reachable.

## If work is interrupted

Find the original Operation ID using `operation_list` or `box_activity_get`. Read its status with `operation_get` and original Exec output with `operation_output_get`. Output retention is bounded.

An UNKNOWN operation means its final effect could not yet be proved; it is not a Box power state. Let supported automatic reconciliation work, or inspect the exact original using `operation_recover`. Use supported reviewed recovery modes only for eligible operations and their original evidence. Supported reviewed recovery also includes fixed Project repair and explicit abandonment of an eligible UNKNOWN Create; consult the current recovery contract. Do not blindly replay, erase or adopt an uncertain effect. For installed-service, authorization or offline recovery issues, follow [Doctor and Recover](../process/DOCTOR_RECOVER.md).

## Optional MCP Resource reads

Clients supporting MCP Resources can follow typed file links returned by supported file tools. The [Resource contract](../design/MCP_TOOL_CONTRACTS.md#mcp-native-file-resources-p2) defines authorization, size limits and supported file types; links are not immutable snapshots or public download URLs. For unsupported clients or larger files, use bounded file reads or the matching transfer workflow.

## Clean up

Keep any data or artifacts you need. Review attachments, forwards and peers, stop the Box, and delete only the intended owned resource. The supported dependency-aware delete path can remove confirmed owned forwards and peers as part of its original operation; inspect its receipt and final state. Independent volumes, images and artifacts have their own lifecycles.
