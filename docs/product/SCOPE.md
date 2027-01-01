# v1 permanent scope and exclusions

**Current v1 scope:** Embedded OAuth is part of the same /mcp service, with no application permission Scope or admin/viewer role classes. Every authorized Actor receives explicit full-management consent bounded to owned Layer/Box resources, with refresh/revocation and original Actor-idempotency protection. See [current status](../STATUS.md). OAuth does not imply a Web console, generalized RBAC, Cloudflare management or a second transport.

**Status:** This is the intentionally small product boundary, not merely a P0/P1 rollout order. Supersedes superseded older broad design assumptions; see [boundary decision](../decisions/PRODUCT_BOUNDARY.md).

## Required core

- One BoxWeave controller per host/layer, implemented in Go with official MCP and Incus Go SDKs. No Containarium, Web console, public REST management, guest management Agent, SSH dependency or generic host shell.
- HTTP MCP listens on loopback by default; external HTTPS/Tunnel remains operator-owned. Local CLI is limited to authorized fresh install, forward-only upgrade, retirement, status, bootstrap, credential maintenance, Doctor/Recover, reviewed Incus dependency lifecycle and explicitly authorized sealed-file export to the fixed private local delivery directory; independently revocable credentials grant **one** approved, Layer/Box-bounded management capability. No admin/viewer split, permission Scopes or delegated per-Box RBAC.
- Managed Incus Linux Boxes with native UUID-verified ownership: create/start (readiness observed separately), list/get, typed resource update, rename of a stopped Box name with UUID unchanged, freeze pause/resume, stop/delete, nesting opt-in and guest-root asynchronous Exec. Ubuntu LTS verified first; other Linux guest images added with explicit compatibility tests.
- Guest file list/stat/tree/search, bounded reads, exclusive `box_file_apply(mode=create)` and bounded staged transfers; unsafe conditional replace/delete are refused. Stat, tree, batch_stat and search report numeric guest uid/gid when the SFTP observation includes them; ordinary list does not. Complex edits, repository Git and build/test commands run inside the authorized Box via `box_exec`; no built-in patch engine.
- Owned images, clones, crash-consistent root snapshots of a stopped or running Box, portable backups/import, sealed artifacts (including bounded exact sealed-file delivery to the Layer’s fixed private Host delivery directory), independent volumes, volume snapshots and copy of a new Volume from a Volume snapshot, bounded logs and metrics; exact resource ownership, lifecycle and data-replacement rules apply. See [MCP tools](../design/MCP_TOOLS.md).
- Matching released builds provide typed operator-granted [device passthrough](../getting-started/DEVICES.md) and [Host Shares](../getting-started/HOST_SHARES.md). The Host operator selects exact sources; no arbitrary Incus API or Host path selection through MCP. Managed network isolation covers the managed interface, not physical NIC traffic. External storage and shared data retain their independent lifecycle.
- Mutations are journaled and async; caller-provided reusable idempotency key, server Tracking ID, distinct durable operation IDs, bounded/retained output, honest UNKNOWN and independent native post-state reads. `operation_get` includes redacted diagnostic summary; no standalone diagnostic MCP tool.
- Safe network policy: private Box-to-Box deny by default, one directional `box_peer_set` between exact owned Box identities for inter-Box testing, verified native IPv4/enabled IPv6 enforcement. Internet outbound by default with per-Box deny switch. Fail closed if isolation cannot be proven.
- **Keep** only native Incus `endpoint_forward_list/create/delete` for TCP/UDP/Unix stream publication of exact owned Box endpoints, checking bind collisions and external exposure. No managed domain/website proxy.
- Reuse existing compatible Incus daemon where possible; manage approved dependency version installation/upgrades from an explicit **host-local** operator action. Separately approve disruptive upgrades of shared Incus; no foreign project/resource adoption. Never auto-reboot host.
- Same functional contract at any supported [nesting depth](../design/NESTING.md); no parent-to-child controller orchestration, shared tokens or cross-layer automatic routing. Controlled RC publication and independently signed stable release have distinct exact-source gates and owner authorization; host-local maintenance refers to the selected controller's own host; apply actual review and authority requirements.
- Full negative/ownership and real create/edit/build/fix/retest acceptance; keep Finder/Fixer/Verifier tools in repository/CI/test Boxes, not production runtime.

## Permanently outside the product unless separately reapproved

- Dedicated Caddy instance, Caddy API, BoxWeave-managed website hostnames/routes, TLS/certificate management, domain proxy, custom port-forwarding service.
- General Incus ACL/CIDR/IP/protocol/port editor, free-form firewall controls, multi-resource network controller, whole-host service configuration.
- Multi-user tenants, per-Box Token delegation, role hierarchy, general identity-provider integrations and billing/meters.
- General-purpose backup orchestration, arbitrary existing-file overwrite or conditional replace/delete, unbounded file upload, text-patch engine, persistent background process supervision, automatic idle sleep/HTTP wake.
- Virtual machine management, multi-host orchestration, arbitrary privileged Incus/host operations and automatic adoption of foreign containers.
- Automatic parent/child coordination, unsafe partial/UNKNOWN replay or unverified host-namespace privilege.

**New functionality requires a new owner-approved product-scope decision, not merely shifting an excluded item to P1.**
