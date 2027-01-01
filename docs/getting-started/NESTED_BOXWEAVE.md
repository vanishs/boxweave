# Nested BoxWeave

[Quick start](QUICK_START.md) · [Installation](MANUAL_INSTALL.md) · [Connect a client](CONNECT_MCP.md) · [Usage](USE_BOXWEAVE.md) · [Technical design](../design/NESTING.md) · [Test results](../verification/NESTED_BOXWEAVE_RESULTS.md)

A Box can host another complete BoxWeave installation. That inner installation is a normal independent controller: it has its own Incus, database, credentials and MCP endpoint. You, or an authorized agent, manage it the same way you manage the outer controller.

This is useful when you want a second control plane while the first one stays in place. Examples: try a candidate BoxWeave build, give a project its own independent controller, or run a nested lab while the outer host stays unchanged.

Nested BoxWeave is a real product path on a suitable host. It is not a promise that every depth, every Incus version, or every security property will work the same way. Read the limits below before you plan a deep stack.

## What you get

- The containing Box is an ordinary owned Box of the outer controller.
- Inside that Box you can install Incus and BoxWeave with the same [host preparation](MANUAL_INSTALL.md#1-prepare-the-host) used on a physical machine. On Debian 12/13 that preparation keeps AppArmor enabled and compiles parser policy against kernel features when the distro pin omits unix mediation.
- The inner controller manages only its own Boxes. The outer controller does not automatically inventory, upgrade or authenticate the inner one.
- Each layer keeps its own credentials. A parent token does not log you into the child controller.
- You can stop, clone or delete the containing Box with the ordinary lifecycle rules. Deleting it destroys the inner installation and its data unless you backed them up separately.

There is no automatic cross-layer orchestration. If you want to manage an inner Box, connect to that inner controller's MCP endpoint.

## First nested controller

On a matching published Schema 10 controller, the common first step is:

1. Create a Box with `security.nesting=true`, enough CPU, memory and disk for Incus plus BoxWeave, internet access if the guest must download packages, and autostart off unless you need it.
2. Wait until the Box is ready. Running is not the same as ready.
3. Inside the Box, run the matching release installer. On a first-wave guest it can prepare Incus, a storage pool and a managed bridge after you approve that host plan. Nested storage and network ranges usually differ from the outer host. You can still install and initialize Incus yourself first.
4. Finish the BoxWeave controller installation with the same installer, then check Doctor and an authenticated `host_status`.
5. Connect a client to the inner MCP endpoint. The default inner listener is loopback `http://127.0.0.1:18650/mcp` inside that Box. An outer forward to the guest bridge IP does not by itself reach that loopback listener. Use a guest-local client, or an explicitly authorized supported endpoint.

A first nested host often reports the AppArmor label `unconfined` for PID 1. That printout is relative to the nested namespace. It does not mean the Box escaped the outer host's confinement.

On one amd64 lab with published BoxWeave 1.9.0, this default path installed BoxWeave inside L1 and made authenticated MCP ready. The next layer was different: the L2 Box started, but default nested Incus initialization failed. See [test results](../verification/NESTED_BOXWEAVE_RESULTS.md).

## Going deeper than one nested controller

`security.nesting=true` lets a Box run nested containers. It does not grant AppArmor policy administration, and it does not by itself create an independent AppArmor profile at every deeper layer.

On the same 1.9.0 lab:

| Path | What happened |
| --- | --- |
| Default path | L1 BoxWeave installed and authenticated MCP worked. L2 started under an enforcing AppArmor label. Default Incus init in L2 failed because `apparmor_parser` could not load a dnsmasq profile (`exit 243`, policy-admin denied). |
| Recorded experimental path | After a documented inner-daemon-only change, inner Project `restricted.containers.lowlevel=allow`, and child `lxc.apparmor.profile=unchanged`, BoxWeave 1.9.0 ran through L5 and an L6 container started. |
| Per-depth isolation | Not achieved on that experimental path. L3, L4, L5 and L6 inherited L2's enforcing AppArmor label. |

The experimental path is functional nesting. It is not independent per-depth isolation, and it is not the default product bootstrap. The outer host Project and ancestor AppArmor were left unchanged. `unconfined` and `privileged` guests were not used.

If you need a deeper stack, treat the [results page](../verification/NESTED_BOXWEAVE_RESULTS.md) as dated evidence, not as a universal recipe. Re-check the actual host, Incus version, AppArmor labels, Project permissions, storage, networking and child start. If a step fails, keep the original error. Do not disable host or ancestor AppArmor, and do not use privileged or unconfined guests as a workaround.

MCP clients should read `host_status` and `box_get` before guessing. `host_status.native.host_apparmor` is this controller process AppArmor observation. `host_status.native.project_permissions` reports nesting and lowlevel. `box_get.nesting` and `box_get.apparmor_profile` report this Box configuration, including the unset default. Those fields are not the guest runtime AppArmor label.

Try the default path first: do not disable AppArmor, enable lowlevel, or change child AppArmor. If nested Incus initialization fails with `apparmor_parser` exit 243, or a child start fails on an unconfined transition or BPF, keep the original error. On some hosts a lab path may succeed: inner daemon `INCUS_SECURITY_APPARMOR=false`, inner Project `restricted.containers.lowlevel=allow`, and child `lxc.apparmor.profile=unchanged`. That path is not recommended, is not guaranteed across versions or hosts, and weakens inner isolation. Warn the user and wait for explicit confirmation before any of those changes.

## How to think about security

- Functional nesting means a child controller can run.
- Independent isolation means each depth has its own confinement, not just a working process tree.
- Those two facts can diverge. A working L5 controller can still share an ancestor AppArmor label.
- Widening an inner disposable Project, or changing only an inner Incus daemon, can make nesting work. Those changes do not prove stronger isolation.
- Public MCP input does not accept `unconfined` AppArmor or `security.privileged`. Do not ask an agent to use them to make nesting succeed.

## Capacity

Each nested controller and its Boxes consume the parent Box's CPU, memory and disk. Nested `free` output can show the outer host's memory; check the Box's cgroup limits when you size a chain. Start with smaller nested specs, leave room for Incus and BoxWeave, and stop idle Boxes if the parent runs out of memory. An observed free-memory number is not a reservation.

## Connect and operate

Follow [connection choices](CONNECT_MCP.md#choose-how-to-connect) separately at each layer. Protect each layer's credentials. Guest-local MCP success does not prove that an outer or physical client can reach the inner controller.

Ordinary BoxWeave rules still apply: keep original Operation IDs, wait for readiness, and verify guest output. Nested install failures are diagnosed on the layer that failed. An inner repair does not fix an outer-host incident.

An inner controller's hardware visibility depends on the outer environment and native driver support. It needs its own exact Project grants for device tools; hardware visibility is not automatically inherited. See [layer-local device passthrough](../design/NESTING.md#layer-local-device-passthrough).

## Where to read next

- User limits and recorded depth: [nested test results](../verification/NESTED_BOXWEAVE_RESULTS.md)
- Layer ownership, networking and AppArmor: [BoxWeave-on-BoxWeave](../design/NESTING.md)
- Installer steps on any host, including a Box: [installation](MANUAL_INSTALL.md)
- Development labs and nested helpers: [developer guide](../development/README.md)
