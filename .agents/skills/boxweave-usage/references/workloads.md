# Choose the workload operation

Use only the matching available tool definitions; names below are navigation examples, not a complete catalog or version guarantee. Exact constraints come from [matching contracts](version-and-contract.md).

| Intent | Preferred route and actual outcome |
| --- | --- |
| First or existing workspace | Inspect owned inventory and relevant controller readiness. Use an existing verified Box when suitable; otherwise select a supported image and size, create, follow the original receipt and check guest readiness. |
| Build or test an application | Guest Git/Exec and the appropriate file tools. Verify guest exit and actual output, not only Operation state. Keep a useful workspace if requested. |
| GPU workload | With matching live discovery, inspect layer-local eligible card identity, choose one exact PCI/vendor/product, stop the owned Box, update the typed GPU set and read back the original and configuration. Omit to preserve, empty to detach. Verify actual guest hardware workload and exit separately; no automatic inheritance, exclusive allocation or nested/vendor guarantee. |
| Long-running service | Use appropriate guest service management; verify process/listening/application health separately from starting a command or creating a forward. |
| Try changes without replacing the original | Use a supported clone of a suitable stopped source or snapshot. Verify the new identity, data scope and network policy. |
| Reuse a prepared environment | Choose an owned reusable image where supported. A catalog alias is not an owned image; use actual discovery and readiness. |
| Return to an earlier root state | Review snapshot restore/rebuild replacement effects and prerequisites. A root snapshot is not a backup of independent volumes. |
| Preserve application data | Choose independent Volume lifecycle and protection where supported; review attachments and consistency. For portable root data use supported backup/export/import through a verified sealed Artifact. Verify restore eligibility separately. |
| Inspect or deliver files | Use bounded file reads/search and explicit coverage; prefer supported native transfer/copy for suitable bytes. Respect exact digest, destination, staging and cursor rules. Verify complete output; partial observation is not absence. |
| Deliver a sealed Artifact outside its Box | On a matching build, artifact_apply action=export_local delivers eligible sealed files or exported volume_backup Artifacts within the documented delivery limit to the controller's fixed private Host directory via a durable Operation; it is not a download to the client. For an authorized local operator use the native CLI; for an independent recipient use bounded artifact_read (including larger archives) or the matching Python handoff for file-kind only. Verify exact Artifact ID, size, digest and actual destination. A replay receipt is not proof that the recipient file still exists. See the matching Artifact handoff guide. |
| Connect owned workloads | Grant the intended directional peer relationship; test actual application traffic from the intended source. For outside access use an authorized native forward and verify the reachable service. Prefer local/private access when sufficient. |
| Clean up | Preserve intended data, inspect dependencies and exact ownership, then remove only authorized disposable resources and verify final inventory. Independent storage, images and artifacts may remain. |

## Interpret the evidence

A running Box may not be ready; an admitted Operation may not be finished. Use the original receipt, supported readiness/status reads and complete relevant output. A read wait expiring is not a guest timeout. An UNKNOWN effect needs original-effect reconciliation, not a different key or route. Use installed-version recovery semantics for any reviewed recovery.

A configured resource size, Project budget or reported available filesystem space is not proof of physical allocation. Missing/partial or unavailable observations remain unknown. If a capacity or access refusal occurs, retain the original evidence; do not automatically resize, clean up, change host policy or retry.

BoxWeave manages authorized owned resources, not arbitrary host administration or foreign resources. Guest work, operator-local maintenance and public MCP operations are separate scopes. Use supported documented installation, connection or recovery routes if the controller itself is unavailable. For a plain product question, explain capabilities and limits without taking actions.

For shared GPU use, use the [matching documentation route](version-and-contract.md) to find the GPU usage and typed contract in the exact source. Keep this skill usable as a standalone package. Never infer device access from metadata or CONFIGURED. Detach while stopped before restore/rebuild, then explicitly rediscover and reattach; new Boxes from Clone/Import/image remain GPU-free. Avoid raw device, host permission or privilege fallbacks. Report tested hardware, actual guest permissions and workload evidence separately. MCP Start/Restart preflight is not a native Incus host-boot autostart guard; if explicit GPU revalidation before boot is needed, choose boot.autostart=false and use the normal MCP Start after checking inventory.

For independent Volume data, detach before backup/export or direct file access. On a matching build, volume_list(mode=files) browses/reads/searches without a Box; file_create/file_mkdir and file_import create fresh paths, while file_export seals independent file bytes. Use volume_apply backup_create/backup_delete and volume_list(mode=backups) for retained backups. Export a Volume or named backup as volume_backup, import into a fresh Volume with explicit size, and verify its data before deleting the source. Capacity observations are not quota or writable-space guarantees. See the matching MCP contracts.
