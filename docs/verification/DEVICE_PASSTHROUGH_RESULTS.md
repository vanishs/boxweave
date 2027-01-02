# Device passthrough acceptance — L0 v1.11.0

This is an installed-product observation of the published v1.11.0 build
(`ec504512441e814d83b5b291d74e75df7be4c0e6`), Incus 7.7, on the L0
controller. The extended acceptance followed PR #408 and preceded the
PR #415 fixes. It does not qualify the candidate or every Host/device.

## Observed coverage

The operator prepared a disposable 64 MiB file-backed loop device and
an isolated veth pair. Two dedicated test Boxes and their owned resources
were used. Mutations were polled to terminal outcomes. The extended round
recorded 31 successful Operations, six expected failed Operations and four
requests rejected before admission. All recorded guest commands in this
round had exit code zero.

| Scenario | Observed result | Representative original Operation ID |
| --- | --- | --- |
| Same character source on two running Boxes | Both nodes `1:3` accepted writes and returned empty reads | `a55dbba04cb09ef3d8a488a95d372192`, `b9b1cc1a56b321aa93e929741b64b594` |
| Same block source configuration and physical NIC conflict | Second block config succeeded; duplicate NIC failed with `DEVICE_CONFLICT` before native dispatch | `c72cae40183a4e721fc3a833e5a01aab`, `8ff7fa5d41e2ba8e0ea194a8aca9efd1` |
| Running config changes | Add, set and remove all failed with `DEVICE_STOPPED_CONTAINER_REQUIRED`; configuration unchanged | `518e923c5102317fdb8395b4a40a1020`, `6b23267b501daa6affa3af17f8a6a82e`, `8d7570e27aeb75c8e37fefe1b77434ec` |
| Actual block I/O and physical interface traffic | Node `7:6`, capacity 67108864 bytes, 24-byte marker written at offset 4096 and read back, interface-bound ICMP 3/3 | `58fc962cb5a06e150752c4f433be45c9` |
| Restart | Boot ID changed; character node, block marker and NIC remained available; ICMP 2/2 after configuring the test IP | `4bbcdbb26df43bd5eb8007ccd9696170`, `b620493ef9728b0b73a6d57a8b889e7a` |
| Archive fences | Attached snapshot and backup creation both failed with `SAFE_NATIVE_PREFLIGHT_DENIED` before native dispatch | `818fd8fadee8a25d0334dad8fd280b32`, `c0c57985a09f0f9c8810a09cd00325f3` |
| Detached archive lifecycle | Snapshot create/restore and root backup create succeeded | `77aee6b94b7fcadf91cc308098c38349`, `dab05877dde8d45d863537ffe501b439`, `f5e7b56482fe7dc65d9f3bf6018cb39e` |
| Sequential cross-Box block read | After detaching from the first Box, the second read the same marker | `19591ce3e3cf2faddd854a4771bcccce` |
| Invalid configuration | Unsupported type, boolean, relative path and NIC type rejected before admission | No original Operation admitted |

The round verified simultaneous character/block/NIC access. Earlier L0
checks also demonstrated optional Unix character and block node
appearance, disappearance and reappearance with an existing configuration.
That evidence is distinct from USB VID/PID hotplug.

Both test Boxes were left stopped with empty passthrough inventories.
Test snapshots and backups were deleted. No production resource or Host
reboot was involved. The temporary Host fixtures were left with the operator.

## Observed problems and follow-up

- A required absent USB device produced UNKNOWN with retained protection
  (`d68cddc786ffcd5b8dedf6e6cef34f02`). The original was preserved.
- Revoking an assigned device's grant produced a LAN preflight error on
  managed start instead of an actionable device-grant diagnosis.

PR [#415](https://github.com/vanishs/boxweave/pull/415) addresses these paths.
Reproduce both with fresh lab resources on the exact candidate, check the
durable terminal state and ability to remove the device, and preserve
historical UNKNOWN originals. This record does not claim those fixes have
passed installed acceptance.

## Physical USB follow-up

BoxWeave 1.11.1, Incus 7.7, running container, optional `unix-hotplug`
rule for an Alcor flash drive (`058f:6387`). No storage writes were needed.

| Action | Guest observation |
| --- | --- |
| Insert while running | `/dev/bus/usb/002/002` appeared (189,129). |
| Disconnect | The node disappeared. The empty directory remained. |
| Reconnect | Node 003 appeared (189,130). Verbose lsusb returned Device Status. |
| Restart with drive connected | No USB bus directory. Plain lsusb still enumerated the drive. Verbose lsusb reported it could not open the device. |

A direct Incus restart reproduced the last result. In the
[Incus 7.7 implementation](https://github.com/lxc/incus/blob/v7.7.0/internal/server/device/unix_hotplug.go)
startup lookup skips the USB subsystem while live events follow a
different matching path. Verify both paths independently. This result
does not establish which storage nodes were exposed or qualify other
controllers, drivers or mandatory-device startup.

## Limits

No concurrent block writes were attempted. In the original round no physical USB device was
available and the Host lacked the dummy USB HCD kernel option, so USB
VID/PID arrival/removal was initially unverified. Portable backup import and
Host reboot persistence were outside this round. The veth fixture proves
native interface transfer and packet traffic on an isolated test link;
it does not qualify a physical external uplink or arbitrary NIC hardware.
Other architectures, drivers and nested physical device paths require
their own evidence.

See [device configuration](../getting-started/DEVICES.md), [MCP contracts](../design/MCP_TOOL_CONTRACTS.md#box-devices) and [acceptance map](ACCEPTANCE.md).
