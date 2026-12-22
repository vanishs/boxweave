---
cursor:
  subagentId: "bc-114c4ef2-8175-586b-82ae-04752c3c76b3"
---

# PR #333 A7 surviving-parent extra layer on bb2f0294

HEAD `bb2f0294562df7d4973d6b8dfe0f398ff144c61a`. Nested parent candidate binary `e146e948d28f81b318285bd3e3b0663150d0586895b5f939d223835732a2b513`. PR remains draft. UNKNOWN originals were not unlocked. Parent was not rebooted. AppArmor was not weakened.

## Fixture

| Role | Identity |
| --- | --- |
| Surviving parent | L0 `pr333-bb2f-a7p` UUID `68c20b02-3462-48cd-b6e1-5cd2f9f76491` `10.249.1.115` |
| Parent install | review digest `67a0bad11b3ecd49f37be0cde53c5b38fa97c751347046b961e7312460794c3a`, uplink `s25s6host` |
| Ordinary LAN | `192.168.254.1/30` on `s25s6host`, receiver `192.168.254.2` in `s25simwan6` |
| Nested child | parent Box `pr333-a7-child` UUID `ba5555bb-dbb5-47a8-a3be-3cd76c1a54dc` `10.113.86.171`, nesting true, internet true |

## Observed path

- Parent host HTTP to `archive.ubuntu.com` succeeded. Parent ping to `192.168.254.2` succeeded.
- Child ping to parent gateway `10.113.86.1` succeeded. Child ping to `192.168.254.2` succeeded. Child ping to public `1.1.1.1` and Ubuntu archives timed out.
- Parent `from_owner` allows guest traffic only out `s25s6host`. Public guest egress is therefore unavailable on this ordinary-LAN parent. That is a fixture property, not an A7 packet verdict.
- Offline package copy then installed Incus 7.8 inside the child. `incus admin init --auto` failed: `apparmor_parser` exit 243, `Access denied. You need policy admin privileges to manage profiles.` Child profile is `incus-user-1001_pr333-a7-child_</var/lib/incus> (enforce)`. No `incusbr0`. Parent profile observed as `unconfined`.
- Same AppArmor failure was recorded earlier for L2 host `8a1edf15-0e9f-467b-9b07-7956c61ab8ba`. Nesting guidance forbids unconfined/privileged fallback.

## Verdict

A7 extra-layer child controller is **BLOCKED**. Inner guest sender, `--positive` UDP, and child reboot were not started. The surviving parent and child remain retained. Next A7 action is a separate authorized lab endpoint that does not require a third nested controller.

Independent remaining rows continue on a new L1 `pr333-bb2f-l1a` with the same pinned build.
