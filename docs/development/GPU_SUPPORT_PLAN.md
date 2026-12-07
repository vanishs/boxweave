# GPU support — rolling development plan

Status: proposal / P0 open. Base: 5056a590c93d0eab67e5a87fc2c97a963832bb74 (v1).
This is a feature-specific working plan, not a new mandatory repository-wide process.

## Goal and boundaries

Provide opt-in, typed GPU allocation for owned Linux Boxes using Incus native container GPU devices. Keep existing CPU-only installations working without policy changes. No arbitrary device/host path API, privileged container fallback, incus-admin service membership, VM PCI passthrough, or automatic host-driver installation. GPU access expands the guest kernel attack surface; do not imply hostile-tenant isolation, exclusive hardware ownership, memory/compute quotas or driver compatibility without evidence. The owner has authorized investigation and feature development, not a live outer-host policy change.

Initial physical evidence supplied by the owner: i5-6400, Intel HD Graphics 530 (8086:1912), PCI 0000:00:02.0, i915, DRM card1 and renderD128, 16 GiB RAM. Incus enumerates the GPU. This is inventory evidence only, not a successful container allocation or workload. DRM numbers may change. Use exact hardware identity and verify current inventory; do not bake this machine's identifiers into product defaults.

## P0 — deep investigation (open)

- [ ] Refresh exact v1 source and relevant product/security/operation contracts; check overlapping PRs and current installed versions. Trace restricted per-user Project preparation, policy repair, upgrade and drift checks; inspect SDK resources permission and native device authorization on the actual supported Incus version.
- [ ] Compare native physical GPU attachment and a narrower render-node approach. Determine whether per-GPU operator allowlists can be enforced natively or are only controller-side; document the trust boundary and any required reviewed host-local authorization. A Project-wide allow is not a per-card security boundary. No blanket enabling, wildcard matching or arbitrary unix-char permissions.
- [ ] Investigate exact selectors, identity changes/reboot, device UID/GID and guest permissions, primary vs render node, vendor runtime dependencies, native ETags, operation receipts, effective vs local devices, foreign attachments, hotplug and stopped-instance paths. Prefer the smallest safe native mechanism; a device attachment is not proof of accelerated execution.
- [ ] Map create/update/start/stop/delete, ownership, lifecycle locks, operation replay, uncertain effects and recovery, clone/image/snapshot/backup/import/rebuild, policy drift, health/doctor/upgrade. Determine whether snapshots capture hardware config and how to prevent silent GPU inheritance or restore of an unauthorized device.
- [ ] Design disposable native tests; use appropriate authorized lab, and request explicit operator approval for any changes to the actual L0 or shared services. Verify GPU presence, guest VA-API workload, shared access by two Boxes, detach/restart, negative tests and cleanup. Investigate nested forwarding separately without relaxing parent restrictions. Distinguish inventory, simulated tests, installed native tests, physical workload and vendor evidence.
- [ ] Examine existing MCP discovery/state tools and candidate typed API shapes; minimize new tools and avoid generic raw Incus configuration. Check generated schemas, acceptance manifests, CI scope and docs. Record source-backed choices and revise P1–P7 before beginning implementation.

Starting references (upstream current docs; verify against installed/pinned versions):
- https://linuxcontainers.org/incus/docs/main/reference/devices_gpu/ — physical container GPU, exact PCI selector, UID/GID/mode; container hotplug is supported upstream, not yet verified here.
- https://linuxcontainers.org/incus/docs/main/reference/projects/ — restricted device policy.
- https://linuxcontainers.org/incus/docs/main/authorization/ — per-user socket and project confinement.
- https://docs.kernel.org/next/gpu/drm-uapi.html — DRM render-node semantics.
- Repository: docs/decisions/PRODUCT_BOUNDARY.md, docs/design/SECURITY.md, docs/design/INCUS_INTEGRATION.md, docs/design/OPERATIONS.md, docs/design/NESTING.md, internal/native/project_capabilities.go, internal/native/box.go, internal/control/box_tools.go, internal/state/operation_recover.go. Recheck exact files at current revision; initial prior investigation observed GPU permission reporting but no typed GPU create/update fields.

## Provisional subsequent stages

| Stage | Scope and completion evidence |
| --- | --- |
| P1 | Approved product/security design; opt-in host authorization, capability discovery, stable identity, configuration/upgrade/doctor compatibility. CPU-only behavior unchanged. |
| P2 | Native typed attach/detach and readback; MCP discovery and owned Box create/update/get as justified by P0. Support shared allocation first; default no GPU. Reject unauthorized, ambiguous or missing devices. Start with stopped changes if live mutation cannot be safely established. |
| P3 | Durable intents, idempotency, concurrency, locks, ETag, original operation recovery, postconditions, foreign-device and policy-drift handling. Failure injection and restart/replay tests. |
| P4 | Lifecycle and portability semantics for stop/start/delete, clone, images, snapshots, backups, restore/import, rebuild and upgrade. No silent hardware assignment or stale claims; validate policy at dispatch and readback. |
| P5 | Actual Intel HD 530 workload acceptance and negative isolation/ownership checks, shared GPU and cleanup; assess AMD/NVIDIA and nested compatibility with explicit evidence levels. Hotplug and additional vendor-specific runtime options only if justified and verified; otherwise document deferral. |
| P6 | Targeted CI/source/native acceptance, generated MCP catalog/schema/manifests, usage/installation/security docs and relevant Skills. GPU-less CI must test refusal and normal CPU-only flow; hardware tests explicitly scoped. |
| P7 | End-to-end review, fix earlier design/implementation mistakes, remove superseded code, assess regression and release readiness. Record remaining limitations and evidence; do not mark untested hardware supported by acceptance. |

Non-goals unless investigation establishes a separate justified scope: MIG, SR-IOV, VM/mdev/VFIO, GPU quotas, scheduler/preemption, host-level exclusivity, general host access. Generic vendor-neutral design is desirable but physical verification is not interchangeable across vendors.

## Rolling correction rule

At each stage: inspect current head and applicable evidence; update the remaining plan before starting the next stage; revisit and fix previous-stage errors rather than accumulating workarounds. Keep a concise stage record in this document or the PR (decision, source/test evidence, corrections, next changes, unresolved blockers). Reuse valid evidence; run focused checks, and reserve broader gates for applicable integration/release acceptance. If a blocker prevents a claim, advance independent work and record the actual gap. Never mark pending as PASS. Do not create global workflow requirements or trigger release/deploy automatically.

## Stage record

- Initialization: plan only; no product change, host mutation, native experiment or test claim. P0 remains open. The draft PR is the implementation vehicle, not a completed feature.
