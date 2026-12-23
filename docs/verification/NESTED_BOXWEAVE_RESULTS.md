# Nested BoxWeave test results

[User guide](../getting-started/NESTED_BOXWEAVE.md) · [Technical design](../design/NESTING.md) · [Acceptance](ACCEPTANCE.md)

This page is the living record of nested BoxWeave tests. Add a new dated section when a later run changes the demonstrated depth, versions, or security classification. Keep earlier sections. A later success does not rewrite an earlier failure, and a lab result is not universal host qualification.

Distinguish these outcomes when you record a run:

| Outcome | Meaning |
| --- | --- |
| Guest start | The nested Box reached Running and, where checked, readiness. |
| Inner daemon init | Incus inside that Box initialized or was repaired enough to create a managed network. |
| Installed BoxWeave | The matching BoxWeave release installed and Doctor reported ready. |
| Authenticated MCP | An inner client called `host_status` with that layer's own credential. |
| Per-depth isolation | The child received its own AppArmor label, distinct from an ancestor. Functional start is not this proof. |

## How to read the current record

The latest detailed run is [2026-12-22 PT, BoxWeave 1.9.0](#2026-12-22-pt-boxweave-190-amd64-lab). On that lab:

- Default nesting installed BoxWeave in the first nested controller.
- Default nesting did not carry a second nested controller through default Incus initialization.
- A recorded experimental path reached BoxWeave in L5 and a container-only L6.
- That experimental path did not create independent AppArmor isolation at L3–L6.

Later runs should update this summary only after the new evidence is written below.

## 2026-12-22 PT, BoxWeave 1.9.0 amd64 lab

### Scope

| Item | Observed value |
| --- | --- |
| Date | 2026-12-22, America/Los_Angeles |
| Outer controller | Published BoxWeave 1.9.0, commit `8657266b153181eec9ccaaeb457d946ec33bb9a2` |
| Outer binary SHA-256 | `522fab33aee75598b0f01487135888e1648d7b90bb5ecd282f36aa56d7b143b7` |
| Outer Incus | 7.7 |
| Outer Project | `user-1001`; `restricted.containers.lowlevel` remained unset |
| Nested Incus | Zabbly packages observed as 7.8 inside nested hosts |
| Guest image | Ubuntu 24.04 |
| Host AppArmor | Outer host and ancestor policy were not disabled |
| Not tested | `unconfined` AppArmor, privileged containers, cold boot of the full chain, Incus-version split, arm64 |

This run used one L0 host. It is installed-native lab evidence, not a release qualification of every host.

### Schemes and depth

| Scheme | Deepest demonstrated result | Security classification |
| --- | --- | --- |
| Default baseline | L1 BoxWeave ready with authenticated MCP. L2 guest started under enforce. Default L2 Incus init failed. After the later inner-daemon repair on L2, default L3 start failed. | Default path did not widen the outer Project and did not use `unconfined` or privileged guests. |
| Recorded experimental path | L5 BoxWeave 1.9.0 ready with authenticated MCP. L6 container ready, no BoxWeave installed. | Functional nesting. Inner daemon AppArmor disabled. Inner disposable Projects set `restricted.containers.lowlevel=allow`. Children used `lxc.apparmor.profile=unchanged` and inherited L2's AppArmor label. Not independent per-depth isolation. |
| `unconfined` / `privileged` | Not executed | Classified as security-reducing. |

### Default baseline

#### L1 `nest190-base-l1`

| Field | Value |
| --- | --- |
| Box UUID | `59bb992d-18c8-4527-8f03-d30bd1774565` |
| Create / wait-ready | `40925c847043f199c02334ec7fb0c9a8` / `abcbf6a2d2b761e76cdf14c2a5519dd6` |
| Create config | 2 CPU, 4096 MiB later raised to 6144 MiB, 24 GiB disk, `security.nesting=true`, autostart false, internet true, default AppArmor |
| PID 1 AppArmor | `unconfined` (namespace-relative on the first nested host) |
| Guest | Ubuntu 24.04, IPv4 `10.127.9.97`, ping to `1.1.1.1` succeeded |
| Nested Incus | 7.8; no daemon AppArmor drop-in; `incusbr0` `10.99.28.1/24`; dir pool |
| Nested setup Operation | `27e56357fcd32ec271b47a3355871a33` |
| BoxWeave | Official 1.9.0; Doctor ready / `mcp_ready`; authenticated inner `host_status` succeeded |
| Inner Project lowlevel | Unset |

#### L2 `nest190-base-l2`

| Field | Value |
| --- | --- |
| Box UUID | `0e8bdbe1-8025-4193-b575-1b0797f5a168` |
| Create / wait-ready | `ce673719ce303adbda5a962a632cc2ed` / `6effb09f46f4ecdc29f21f4292968938` |
| Create config | 2 CPU, 2048 MiB later raised to 3072 MiB, 16 GiB disk, `security.nesting=true`, default AppArmor |
| PID 1 AppArmor | `incus-user-1001_nest190-base-l2_</var/lib/incus> (enforce)` |
| Guest IPv4 | `10.253.10.64` |
| Default Incus init | Operation `ece67dabbfeb6c641d1d79674a82f2e1` failed. Guest error: `apparmor_parser` exit 243, policy-admin denied, while loading `incus_dnsmasq-incusbr0`. PID 1 stayed enforce. |

### Experimental path after the L2 default-init failure

The following changes were made only inside nested hosts after the default L2 init failed. They are recorded because they were required for the demonstrated depth. They are not default product settings.

1. L2 Incus daemon: `INCUS_SECURITY_APPARMOR=false`. L2 PID 1 remained enforce.
2. L2 managed network was created manually: `incusbr0` `10.173.140.1/24`.
3. BoxWeave 1.9.0 was installed on L2. After install, the BoxWeave bridge was `incusbr-1001` `10.127.140.1/24`. Authenticated MCP succeeded.
4. A default L3 create, `nest190-hist-l3-default` UUID `8daaa6e0-f86d-4dc6-9e91-27a3a2d6953f`, was admitted as Operation `a1c03d6b4b2b333da00ada3c6b06a9b0`, became UNKNOWN, and was reconciled to FAILED. Native start failed: AppArmor transition to `unconfined` was denied, and a BPF device program returned EPERM. The leftover Box was left stopped.
5. L2 Project `restricted.containers.lowlevel` was then set to `allow`.

#### L3 `nest190-hist-l3`

| Field | Value |
| --- | --- |
| Box UUID | `303e0bc7-4ba4-4ba4-9d25-6aedf0a78f13` |
| Create / wait-ready | `e46a4ef74769b4054f4d14009b4f761c` / `c249b8ee5d37db325c27d7409c5cff36` |
| Create config | 1 CPU, 1280 MiB later raised to 1792 MiB, 12 GiB disk, `security.nesting=true`, `lxc.apparmor.profile=unchanged` |
| PID 1 AppArmor | Inherited L2 label, enforce |
| Guest IPv4 | `10.127.140.17`, ping succeeded |
| Nested Incus | 7.8; daemon AppArmor false; `incusbr0` `10.40.234.1/24`; dir pool |
| BoxWeave | 1.9.0 install and Doctor ready; bridge `incusbr-1001` `10.86.178.1/24`; authenticated `host_status` succeeded |
| Inner Project lowlevel | Started unset; later set to `allow` before L4 |

On this 1.9.0 / nested Incus 7.8 run, `lxc.apparmor.profile=unchanged` was accepted while the inner daemon AppArmor flag was disabled. An earlier Incus 7.8 observation had treated that key as unknown. Record the actual daemon version and error; do not assume either result on a new host.

#### L4 `nest190-hist-l4`

| Field | Value |
| --- | --- |
| Box UUID | `8de296eb-ea14-4575-b051-d7d2ab0ee038` |
| Create / wait-ready | `5fffb7ec2eb79039d95c80e7ad3718e9` / `bbc1c67f6ddbfb7cfbda0ddb7c591f22` |
| Create config | 1 CPU, 768 MiB later raised to 1280 MiB, 8 GiB disk, nesting true, `unchanged` |
| PID 1 AppArmor | Inherited L2 label, enforce |
| Guest IPv4 | `10.86.178.4`, ping succeeded |
| Nested Incus | 7.8; daemon AppArmor false; `incusbr0` `10.39.117.1/24` |
| BoxWeave | First installer Doctor reported `DIAGNOSTIC_DB_CAPTURE_LIMIT`. A later `boxweave doctor --summary` reported `HEALTHY_OBSERVED`. No reinstall. Bridge `incusbr-1001` `10.2.17.1/24`. Authenticated `host_status` succeeded. |
| Inner Project lowlevel | Later set to `allow` before L5 |

#### L5 `nest190-hist-l5`

| Field | Value |
| --- | --- |
| Box UUID | `d546f864-d311-4b27-acc9-28208820c252` |
| Create / wait-ready | `6a9254e0677c240a167cd3e897ef6cfc` / `9305afca041d6bacbd3d9c66c4e25bcf` |
| Create config | 1 CPU, 768 MiB later raised to 1024 MiB, 8 GiB disk, nesting true, `unchanged` |
| PID 1 AppArmor | Inherited L2 label, enforce |
| Guest IPv4 | `10.2.17.183`, ping succeeded |
| Nested Incus | 7.8; daemon AppArmor false; `incusbr0` `10.93.93.1/24` |
| BoxWeave | Same first-Doctor capture-limit as L4; later Doctor `HEALTHY_OBSERVED`. Bridge `incusbr-1001` `10.97.0.1/24`. Authenticated `host_status` succeeded. |
| Inner Project lowlevel | Later set to `allow` before L6 |

#### L6 `nest190-hist-l6`

| Field | Value |
| --- | --- |
| Box UUID | `f6b04099-a6e5-4dfb-8220-81e0c8221864` |
| Create / wait-ready | `30c92471602476fe835cacf7ea323540` / `19ef42195faa56718365963906b79e8e` |
| Create config | 1 CPU, 256 MiB, 4 GiB disk, nesting omitted/false, `unchanged` |
| PID 1 AppArmor | Inherited L2 label, enforce |
| Guest IPv4 | `10.97.0.254`, ping succeeded |
| BoxWeave | Not installed. `/usr/local/bin/boxweave` was absent. |

### Isolation observation

After L3–L6 started with `unchanged`, PID 1 on L2, L3, L4, L5 and L6 all showed:

`incus-user-1001_nest190-base-l2_</var/lib/incus> (enforce)`

L1 remained namespace-relative `unconfined`. Functional nesting succeeded. Independent per-depth AppArmor isolation did not.

### Capacity notes

Idle outer Boxes were stopped, not deleted, when the nested chain needed memory. Nested specs started small and were raised after parent cgroups were nearly full:

| Layer | Memory change |
| --- | --- |
| L1 | 4096 → 6144 MiB |
| L2 | 2048 → 3072 MiB |
| L3 | 1280 → 1792 MiB |
| L4 | 768 → 1280 MiB |
| L5 | 768 → 1024 MiB |

Nested `free` output was not used as the capacity authority.

### What this run does not prove

- Default nested Incus bootstrap at L2 or deeper
- Independent AppArmor isolation at each depth
- Cold boot of the completed chain
- Other Incus versions, arm64, or physical-host qualification
- That the experimental inner-daemon and lowlevel settings are appropriate for a shared or production Project
- Safety of `unconfined` or privileged guests

## Earlier related evidence

These records keep their original scope. They are background, not a substitute for the 1.9.0 run above.

- [A7 nested recursion notes](https://github.com/vanishs/boxweave/pull/333) described functional nesting limits on an earlier candidate, including enforcing-child `apparmor_parser` 243 and a failed default grandchild start.
- Historical RC nesting records remain in [history](../history/README.md).

## Adding a later run

Append a new dated section. Include BoxWeave version and commit, outer and nested Incus versions, Project permissions, per-layer create config, AppArmor labels, whether inner daemon AppArmor was changed, guest start, inner init, BoxWeave readiness, authenticated MCP, and whether child labels were independent. State what was not tested. Then update the summary at the top of this page.
