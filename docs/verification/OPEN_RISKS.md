# Current risks and evidence limits

See [status](../STATUS.md) and [acceptance](ACCEPTANCE.md). Original risk register and incident evidence remain in [history](../history/README.md).

| Area | Remaining boundary |
| --- | --- |
| Stable | See [current stable record](../../CURRENT_STABLE_RELEASE.md), [status](../STATUS.md) and [release closeout](../process/RELEASE_CLOSEOUT.md). Publication is not universal host qualification. |
| Physical/external | Bounded native CI and exact stable L1 public IPv4 TLS on/off/on support scoped network claims. No new independent raw packet capture, physical reboot, real LAN/public IPv6 or external UDP; L0 Btrfs/L1 dir quota unattested; historical actual ext4 EDQUOT retained. |
| Device passthrough | L0 v1.11.0 confirmed Unix node I/O, sequential block sharing, isolated veth traffic and restart. Real USB VID/PID hotplug, concurrent block access, physical uplink and other target hardware remain unqualified. See [L0 device results](DEVICE_PASSTHROUGH_RESULTS.md). |
| Capacity | See [current capacity bounds](../design/NETWORK.md#capacity). Historical synthetic 1,024-record evidence did not create 1,024 real instances; physical capacity and actual address availability remain distinct. |
| RC13 retirement | Active Peer/Forward, original legacy Root unit/journals, native drift, incomplete/unverified artifacts can block retirement. Use matching old uninstaller, then newer purge only after COMPLETE. |
| Reinstall | Same-Host Legacy-to-Scoped purge/reinstall passed CI, not actual operator Host or every legacy artifact; no automatic migration/bridge resize. |
| Scoped maintenance | See [current installation/upgrade and retirement contract](../getting-started/MANUAL_INSTALL.md#existing-installations). Exact stable L1 forward upgrade passed; other target eligibility and physical postflight remain separate. |
| Nesting | Conditional native compatibility. `security.nesting` does not prove nested Incus or per-depth AppArmor isolation. Stronger hostile per-depth isolation is not established. See [nested test results](NESTED_BOXWEAVE_RESULTS.md). |
| Recovery | Partial or unverified native originals remain UNKNOWN/BLOCKED. Unlock retires protection without settling or replaying the original. No generic replay. |
| Files/auth | Conditional replace/delete unsupported; verify actual authenticated OAuth/refresh and discovery on target; anonymous 401 is not OAuth PASS. |

Never mark unsupported risks PASS by deleting evidence, weakening policy or repeating a possibly dispatched effect.
