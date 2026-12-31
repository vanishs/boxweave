# Box passthrough devices

The Host operator grants exact sources to the whole BoxWeave Project. Every
authorized mutating client can give those sources to any owned Box. Only
enable this on a trusted controller. Native Project administrators have
broader access than MCP clients once a device class is allowed.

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

## MCP

Stop the Box. Use a unique idempotency_key per change. For example, call
box_device_apply with a real Box UUID and one of these configurations.

```json
{"box_id":"BOX_UUID","name":"zigbee","action":"add","config":{"type":"unix-char","source":"/dev/ttyUSB0","path":"/dev/zigbee","mode":"0660"},"idempotency_key":"zigbee-attach-0001"}
```

| Type | Required string properties | Optional string properties |
| --- | --- | --- |
| unix-char, unix-block | source under /dev | path under /dev, uid, gid, mode, required |
| unix-hotplug | vendorid and productid, each four lowercase hex digits | uid, gid, mode, required |
| nic | nictype=physical, parent=eno2, name=wan | none |

Use box_device_get with box_id to list, add name to show one entry, or
add name and key to read one property. Pass the complete devices[name]
object as before for set (config patch), unset (keys array) or remove.
Remove then add to change type or source. No profile override. Only local
bwdev- devices are addressable. The API omits that prefix. For five ports
repeat add with distinct names, parents, guest names and keys.

The receipt is a durable box_update. Poll operation_get. For UNKNOWN keep
the original ID and key. Verification compares the full intended device
with local and expanded state, including absence for removal. Configuration
does not prove a driver, packet path or successful hotplug. Start the Box
after editing. Incus owns physical transfer and return. The controller
checks grants again at managed start. Native autostart can happen outside
the controller. Revoking a setting does not detach existing hardware.

When this controller's Incus runs in a user namespace, Incus refuses
unix-char `mode`, `uid` and `gid` at start. Omit those properties there.
Managed start then fails closed before dispatch instead of becoming
UNKNOWN. Duplicate physical guest NIC names and a management uplink,
managed bridge or bridge-member parent are refused at `box_device_apply`
admission.

## Lifecycle and upgrade

Stop and remove devices before snapshots, portable backup, rebuild or
transfer to another Host. Never assume an image contains device grants.
Delete releases instance configuration. Before a forward upgrade, repair
or retirement, detach and restore the exact recorded Project settings
(including unsetting keys originally absent). Maintenance deliberately
retains exact Project drift checks. Reapply grants after the upgrade and
reattach explicitly. No ledger migration or automatic widening of rights.
