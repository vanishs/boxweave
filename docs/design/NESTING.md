# BoxWeave-on-BoxWeave

A nesting-capable Box can host a complete independent Incus and BoxWeave installation. The goal is the same product contract at any supported depth, subject to actual Linux, Incus, storage, networking and isolation capabilities. This is a normal development and acceptance route, not recursive controller orchestration.

## Layer-relative host and ownership

```text
Physical host: BoxWeave L0
  owns Box A (host of independent BoxWeave L1)
    L1 owns Box B (host of independent BoxWeave L2)
      L2 owns Box C ...
```

A host is the environment where a particular controller runs. Box A is an ordinary L0-owned Box and the host of L1 at the same time. Each installation has its own Incus, SQLite, authentication, Operation identity namespace and MCP endpoint. The same rule applies at deeper layers.

- A controller manages its directly owned resources, not a special descendant hierarchy. An outer controller need not detect, inventory, upgrade or coordinate inner controllers.
- Ordinary parent-layer lifecycle rules apply to the containing Box, including stop, clone or delete as permitted by the relevant contract. Deleting a Box can destroy its contents; no recursive controller handshake is required.
- Independent controllers use their own credentials and native safeguards. No inherited authority, parent socket exposure, foreign resources or implicit cross-layer forwarding.
- An authorized user/Agent or guest program may compose the ordinary independently authenticated interfaces of multiple layers. This is client-owned composition, not delegated administration or a new product API.

See [product boundary](../decisions/PRODUCT_BOUNDARY.md) and [security](SECURITY.md).

If an agent wants to manage Box B in the example, connect it to L1's independently authorized MCP endpoint, not L0. To maintain Box A itself, use L0. A nested Box is not a permission shortcut; its services, storage and networking still need actual native eligibility. See the layer-relative example above and [connection choices](../getting-started/CONNECT_MCP.md#choose-how-to-connect).

## Normal development deployment

Follow the development scope in [AGENTS.md](../../AGENTS.md#development-autonomy). Inside an authorized lab Box, local administration of its independent Incus, system services, dependencies and BoxWeave installation is ordinary development. This includes installing, upgrading, retiring, recovering and rebuilding the lab where authorized. Host-local CLI and reviewed lifecycle steps refer to the target controller's own host, not necessarily a physical machine. The normal product confirmations, exact review digests and actual native/platform checks still apply.

An inner lab failure does not require upgrading or modifying the outer controller. An authorized outer Agent may inspect its containing Box using ordinary Box tools. It cannot claim that a nested fix repaired an existing outer-host incident.

## Nested networking and storage

Use the current [network contract](NETWORK.md) and [installation prerequisites](../getting-started/MANUAL_INSTALL.md). An independent inner bridge/NAT can keep child traffic behind the containing Box's allowed outer NIC identity. Verify actual egress, default isolation, native forwarding and enabled IPv4/IPv6 behavior. Incus anti-spoof filtering can restrict inner bridged/macvlan traffic; do not relax outer protections to make a test pass.

A nesting property alone does not prove usable child storage, idmaps, networking, service hardening or quota enforcement. An outer disk limit is not proof of an inner disk/Exec-spool quota. Distinguish usable storage from verified quota; report actual capabilities and any unsupported operation. No assumed universal depth or hostile-tenant isolation, and no unconfined/privileged fallback.

## Functional nesting and per-depth security

`security.nesting=true` permits nested containers. It does not grant AppArmor policy administration, a separate policy namespace, or independent per-depth isolation. Inside a nested Box, read the actual PID 1 AppArmor label. A first-layer host may print `unconfined` as a namespace-relative label; that observation is not proof that the Box is unrestricted by the outer policy. A deeper child commonly inherits an enforcing ancestor label.

Default nested Incus initialization on an enforcing child can fail when `apparmor_parser` cannot load the dnsmasq profile (`exit 243`, policy-admin denied). That failure is a capability limit of the current host, not a reason to disable host or ancestor AppArmor, set `unconfined`, or use a privileged container.

Historical functional recursion used an inherited enforcing label and changed only each inner daemon. That path is not independent per-depth AppArmor isolation, and it is not a verified product bootstrap on every Incus version. After any inner daemon change, re-check ancestor and child labels, Project permissions, UID/GID maps, managed-network creation, and whether a further child actually starts. If network creation or guest start is unavailable, report the exact native error and use a separate authorized lab endpoint. Do not advertise unverified or weakened confinement as supported. See [security](SECURITY.md) and the typed nesting/AppArmor field descriptions on `box_create`.

## Local MCP access inside nested development Boxes

The MCP service binds to its own loopback by default. An outer forward to a guest bridge IP does not itself reach an inner loopback listener. A guest-local authenticated client, or an explicitly authorized supported test endpoint, can exercise the independent inner controller. Protect each layer's credentials. Follow actual endpoint, authorization, native and client platform checks; historical failures do not impose a blanket product restriction.

Physical LAN reachability of an inner service through native forwarding requires explicit per-layer forwarding where supported. Guest-local success alone does not prove external reachability. BoxWeave does not manage tunnels or a cross-layer routing protocol.

## Layer-local GPU sharing (candidate)

GPU configuration is included in v1.3.0. The original section identifier is preserved for links; nested workload compatibility still depends on the observed native environment.

Each controller selects only a currently observed, eligible GPU in its own host namespace and attaches it to directly owned Boxes. A parent's card listing or explicit attachment is not automatically inherited by grandchildren. The same typed operation may be used at each layer where the native runtime actually supports it; metadata eligibility does not prove native Start or guest access. There is no hardcoded product depth limit or cross-layer orchestration, and no guarantee of arbitrary-depth GPU functionality. Linux user namespaces, driver, ancestor cgroups, mount/LSM and native runtime limitations still apply.

The P5 Intel fixture demonstrated L0 workload and L0-to-L1 delegation, and L2 configuration; L2 Start/guest workload and inner configured-GPU upgrade remain unverified. Incus 7.7 source suggests a user-namespace native physical-device limitation, but the original failed Start receipt expired, so the historical cause is not established. Retain the original, avoid native replay and do not widen unix-char/device privileges or substitute a raw/admin path. The GPU contract does not introduce a separate nested admission restriction. See [GPU contract](MCP_TOOL_CONTRACTS.md#shared-gpu-candidate) and [P5 record](../development/GPU_SUPPORT_PLAN.md).

## Development and acceptance use

Use a suitable authorized nested or reused lab for affected lifecycle, Exec, file, network, authentication, durable recovery and installation tests. Successful native functional tests count at their demonstrated scope. Test physical reachability, quota, fresh-host behavior or stronger isolation separately when the assertion requires it. See [quality gates](../process/QUALITY_GATES.md) and [acceptance](../verification/ACCEPTANCE.md).

Original [nested runtime investigations and phase requirements](https://github.com/vanishs/boxweave/blob/97ac0df0ddd6fce6f9236c92085a17a5074d90e1/docs/design/NESTING.md), [BRIDGEHEAD evidence](../history/verification/BRIDGEHEAD_ACCEPTANCE.md), [RC.3 layer-boundary observations](../history/verification/RC3_NESTED_L0_L1_L2_AND_MCP_BOUNDARY_2026-11-13.md) and [first-stable scoped signoff](https://github.com/vanishs/boxweave/pull/170#issuecomment-7372809799) retain their original scope. They are evidence, not a new development gate or blanket compatibility claim.
