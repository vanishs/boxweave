# Box passthrough devices

Available since published v1.11.0. Check the installed `host_status` and tool discovery for the matching contract before applying this guide. Connect a Linux container to resources on its Host. Use the device tools
when the application needs a kernel device node or an interface. For
ordinary files, see [Host Shares](HOST_SHARES.md).

| Workload | Choose | Verify inside the Box |
| --- | --- | --- |
| Serial console or Zigbee gateway | `unix-char` with a known Host path | Check the character node and open it as the service user. |
| USB adapter that may arrive later | `unix-hotplug` filtered by USB vendor and product | Observe the expected node appear and disappear, then test the application. |
| Storage integration test | `unix-block` on an exclusive disposable loop device | Check major/minor and capacity before bounded I/O. |
| Router or packet lab | `nic` with `nictype=physical` on a spare parent | Check the guest interface, then ping a lab peer using that interface. |

A configuration edit requires a stopped Box. Once it is running, Incus
can react to device arrival or removal under an existing rule. USB matching
selects eligible Unix nodes, not a whole USB controller. A USB ID pair can
match several adapters. Use a fixed path when selection by ID is too broad.

## Trust boundary

The Host operator grants exact sources to the whole BoxWeave Project. Every
authorized mutating client can give those sources to any owned Box. Only
enable this on a trusted controller. Native Project administrators have
broader access than MCP clients once a device class is allowed.

## First experiment

Use an isolated test Project and a stopped disposable Box. Record the
existing Project settings first. If this Project already grants devices,
preserve its lists instead of overwriting them. On a fresh lab Project,
the operator can grant just the null device for this exercise.

```sh
incus project set "$PROJECT" restricted.devices.unix-char=allow user.boxweave.unix-char=/dev/null
```

Call `box_device_apply` with the test Box UUID and a fresh key.

```json
{"box_id":"BOX_UUID","name":"probe","action":"add","config":{"type":"unix-char","source":"/dev/null","path":"/dev/lab-null"},"idempotency_key":"lab-null-add-00001"}
```

Wait for `operation_get` to report success after each change. Check
`box_device_get`, start with `box_start`, then run this in the guest via
`box_exec` and verify exit code zero.

```sh
test -c /dev/lab-null && printf probe >/dev/lab-null && test "$(wc -c </dev/lab-null)" = 0
```

Stop the Box, reread the device and use the returned configuration as
`before`. If it still matches the example, remove it as follows.

```json
{"box_id":"BOX_UUID","name":"probe","action":"remove","before":{"type":"unix-char","source":"/dev/null","path":"/dev/lab-null"},"idempotency_key":"lab-null-remove-01"}
```

Confirm the entry is absent and restore the original Project settings.

## Operator opt-in

Fresh installs and upgrades keep the original restricted Project policy.
Record the original values and whether each key was absent. Run only the
needed lines as an Incus administrator after installation, replacing every
example. Check the actual management bridge, serial number, disk identity
and host routes first. The physical example assumes the original network
grant contains only br0. Keep that bridge first and use the same ordered
comma-separated parent list without spaces in both settings.

```sh
incus project set "$PROJECT" restricted.devices.unix-char=allow user.boxweave.unix-char=/dev/ttyUSB0,/dev/apex_0
incus project set "$PROJECT" restricted.devices.unix-block=allow user.boxweave.unix-block=/dev/disk/by-id/REPLACE
incus project set "$PROJECT" restricted.devices.unix-hotplug=allow user.boxweave.unix-hotplug=1a86:7523
incus project set "$PROJECT" restricted.devices.nic=allow restricted.networks.access=br0,eno2,eno3,eno4,eno5,eno6 user.boxweave.nic=eno2,eno3,eno4,eno5,eno6
```

Never grant a management uplink, active bridge member, system disk, mounted
filesystem or sensitive device. Raw block access can compromise the Host.
Names may be reused after unplug or reboot. Prefer stable paths where
supported. Hotplug matches every device with the given USB IDs. Confirm
the actual dongle IDs locally. Host drivers must already expose device nodes.

**The operator must reserve raw storage exclusively for the intended Box.**
Check all host layers for mounts, swap, LVM, RAID, ZFS, storage pools and
other consumers before granting access and before reuse. BoxWeave does
not verify storage ownership or reserve block devices across Boxes.

For unix-char and unix-block, the controller checks the resolved node type and compares
kernel device numbers during each apply and managed start. Only an explicit
`required=false` permits a missing node. Neither this check nor a VID/PID
pins a serial number between calls or after dispatch. Operators control
the path, its symlinks, replacements and later hotplug. Use only trusted
devices and paths. A missing optional device can appear after validation.

Keep every reserved interface out of both parent lists, including management
paths using policy routing or non-default routes. The controller checks
IPv4 and IPv6 default routes, the managed bridge and their recursive lower
links. Missing observations block assignment. A stopped Box needs a visible
spare interface without a master or upper link. Running interfaces may be
inside the Box. Parent reservations cover this controller and Project only.
A privileged native writer can race observations. Instance ETags cannot lock
the Project, other instances or host networking. Peer, ACL, Forward and
Internet controls apply to the managed eth0 only.

## MCP

Use a stopped, non-stateful container. Use a unique idempotency_key per change. For example, call
box_device_apply with a real Box UUID and one of these configurations.

```json
{"box_id":"BOX_UUID","name":"zigbee","action":"add","config":{"type":"unix-char","source":"/dev/ttyUSB0","path":"/dev/zigbee"},"idempotency_key":"zigbee-attach-0001"}
```

| Type | Required string properties | Optional string properties |
| --- | --- | --- |
| unix-char, unix-block | source under /dev | path under /dev, uid, gid, mode, required |
| unix-hotplug | vendorid and productid, each four lowercase hex digits | uid, gid, mode, required |
| nic | nictype=physical, parent=eno2, name=wan | none |

The following examples show the config object only. Use the outer add
request above with a new device name and key.

| Use | Example config |
| --- | --- |
| Optional serial node | `{"type":"unix-char","source":"/dev/serial/by-id/REPLACE","path":"/dev/serial-lab","required":"false"}` |
| Optional USB hotplug | `{"type":"unix-hotplug","vendorid":"1a86","productid":"7523","required":"false"}` |
| Disposable loop block device | `{"type":"unix-block","source":"/dev/loop6","path":"/dev/lab-block"}` |
| Spare interface | `{"type":"nic","nictype":"physical","parent":"bwtest0","name":"test0"}` |

Record the actual Host backing file with `losetup`, and verify device
major/minor and capacity inside the Box before writes. A file alone is
not a block node. In an isolated network lab, a fresh veth pair provides
a test interface without disturbing the management route. Assign one peer
to the Box and use the other solely for test traffic. For actual USB
hotplug, verify a matching Unix node arrives and disappears at the Host
and in the Box with the same existing rule.

After stopping and removing assignments, confirm the device or interface
is released before detaching temporary loop storage or deleting the
temporary veth pair. Never detach a reused loop device by guessed number.
Restore the prior Project settings.

Use box_device_get with box_id to list, add name to show one entry, or
add name and key to read one property. Pass the complete devices[name]
object as before for set (config patch), unset (keys array) or remove.
Remove then add to change type or source. No profile override. Only local
bwdev- devices are addressable. The API omits that prefix. For five ports
repeat add with distinct names, parents, guest names and keys.

All reads return `{"devices":{"NAME":{"KEY":"VALUE"}}}` with the requested
subset, or an empty devices object for an empty list. A missing name or key
is an input error. Use add with config only. For set, supply before and a
nonempty config patch. For unset, supply before and distinct existing optional
keys. A physical NIC has no optional keys. For remove supply only before.
Omit unused fields. Null maps are rejected by the schema. A null keys
array decodes as absent. Empty
objects and lists are invalid for new mutations. Changes except removal
require current grants. Stop and detach remain available after revocation.
A partial grant can block other operations. Restore the complete baseline.

The receipt is a durable box_update. Replay with the same Box, labels,
key and intent, including keys array order. Map order is immaterial.
A stale before or ETag requires a fresh read and a new key for a new intent.
Poll operation_get. For UNKNOWN keep
the original ID and key. Verification compares the full intended device
with local and expanded state, including absence for removal. Configuration
does not prove a driver, packet path or successful hotplug. Start the Box
after editing. Incus owns physical transfer and return. The controller
checks grants again at managed start. Native autostart can happen outside
the controller. Revoking a setting does not detach existing hardware.

When this controller's Incus runs in a user namespace, Incus refuses
unix-char `mode`, `uid` and `gid` at start. Omit those properties there.
Apply and managed start refuse those properties before native dispatch.
Duplicate physical guest NIC names and a management uplink,
managed bridge or bridge-member parent are refused at `box_device_apply`
admission.

## USB visibility after restart

On Incus 7.7 a USB device already plugged in at Box start can be listed
by `lsusb` even when the Box cannot open its USB bus node. Check the
current bus and device numbers with `lsusb`, inspect `/dev/bus/usb` and
run `lsusb -v -d VENDOR:PRODUCT` inside the Box. Watch for **Couldn't open
device** even when descriptor text follows. Inspect application-specific
nodes separately. A missing bus node does not rule out a block device.

For an optional rule, start the Box first and connect an idle test device.
Before unplugging storage, ensure all Host and guest users have stopped
I/O and safely unmounted it. Recheck the new node number on reconnect.
See the [physical USB test](../verification/DEVICE_PASSTHROUGH_RESULTS.md#physical-usb-follow-up).

## Sharing, hotplug and restart

| Behavior | Contract |
| --- | --- |
| Two Boxes use the same character source | Allowed; driver concurrency is device-specific. |
| Two Boxes configure the same block source | Configuration can succeed on both; arrange exclusive use and prevent conflicting writes. |
| Two Boxes claim the same physical parent | Conflict within the controller and Project. |
| Change configuration while running | Refused; stop for add, set, unset or remove. |
| Optional Unix character/block source disappears | Native hotplug can attach/detach an existing rule as the node appears/disappears. |
| Restart with existing assignments | Configuration is retained; verify the source, node or interface after restart. Guest network addresses may need reconfiguration. |

See [L0 acceptance results](../verification/DEVICE_PASSTHROUGH_RESULTS.md) for actual behavior and unverified cases. USB VID/PID matching and ordinary node-path hotplug are different mechanisms.

## Troubleshooting a start

The two refined start diagnostics below describe the PR #415 candidate.
Check the matching installed build. Published v1.11.0 can still return
the older LAN error or retain UNKNOWN in these cases.

| Observation | What to do |
| --- | --- |
| `DEVICE_GRANT_DENIED` | Compare the current Project class permission and exact source list with the configured device. Remove stale entries while stopped. |
| `DEVICE_REQUIRED_HOTPLUG_MISSING` | Check Host drivers and matching nodes. Reconnect the adapter or set `required` to `"false"` if the application can wait. |
| `DEVICE_CONFLICT` | Check for another Box using the parent, a protected network path or changed configuration. |
| `UNKNOWN` | Keep the original Operation ID. Inspect recovery evidence before taking action. Never replay an uncertain effect with another key. |

The missing-device diagnosis applies to a verified failed start with one
required hotplug device and an unchanged stopped Box. Mixed devices or
incomplete native evidence can still require review. Older builds can
report a LAN preflight error after a device grant changes. Check grants
before changing networking. Upgrading does not release old claims.

## Lifecycle and upgrade

Existing lifecycle fences still apply. Remove active Forwards before a
device update. Device data belongs to the Host or external hardware; neither
root snapshots nor portable backups preserve its contents. Stop and remove devices before snapshots, portable backup, rebuild or
transfer to another Host. Never assume an image contains device grants.
Delete releases instance configuration.

For a layout 2 forward upgrade with default Shares and no schema, Project or LAN
migration, the new planner accepts complete, valid device grants. Keep
the devices attached. Check the target installer with `--upgrade --plan`
first. Both Project settings and instance devices must stay unchanged
through apply. The plan binds `device_project_sha256` and
`device_structure_sha256` when carrying grants forward. Re-plan on drift.
No hardware is opened or reauthorized by this check.
For an incomplete grant, compare the named restriction and allowlist.
For an assignment error, compare local and expanded device settings with
the allowlist. Never broaden permissions just to pass preflight.
A retained local original alone does not require unlock. Check blockers
separately and never replay an uncertain effect.
For older planners, repair or retirement, detach devices and restore
the exact recorded Project policy, including originally absent keys.
