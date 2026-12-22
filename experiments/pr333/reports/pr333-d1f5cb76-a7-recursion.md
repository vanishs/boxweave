---
cursor:
  subagentId: "bc-114c4ef2-8175-586b-82ae-04752c3c76b3"
---

# PR #333 A7 recursion comparison and fresh fixture on d1f5cb76

HEAD `d1f5cb76c3268ced87fc08b10eb4992e11df0924`. Owner comment `7932869464`. PR remains draft. A7 parent `pr333-bb2f-a7p` UUID `68c20b02-3462-48cd-b6e1-5cd2f9f76491` was not rebooted. Host and ancestor AppArmor were not weakened. UNKNOWN claims were not touched. Independent receiver evidence on `pr333-d1f5-a3w` remains in `internal/pr333-d1f5cb76-a7-diagnosis.md`.

## Existing A7 parent and child

Parent installed binary remains bb2f `e146e948…` commit `bb2f0294`. Read-only inspect L0 `e6f704fe35c22d9c3c1fe5bde7614b21` used the default Incus project and missed the child. Native config L0 `fff39c06184f5ff95cb00ec705534062` used `--project user-1001`.

Creation intent from `scripts/pr333_bb2f_a7_child_create.py` and native expanded config:

- name `pr333-a7-child`, nesting true, autostart false, cpu 2, memory 4096MiB, disk 24GiB
- no `lxc.apparmor.profile` override, no privileged flag
- create operation recorded on the instance: `532398d737ebc6da7649ecff14e66211`

Runtime labels, child-read helper hash `5585054c06f496beb43d1c91387b598944480a718bf8ca2ef1a1345d0d8dc5b2`, L0 `aee6281fa0e23732db0c6455e9bf1c20`:

- Parent PID 1: `unconfined` (namespace-relative L1 observation). Parent `incus.service` Environment empty. Kernel AppArmor Y.
- Child PID 1 and Exec: `incus-user-1001_pr333-a7-child_</var/lib/incus> (enforce)`
- Child Incus 7.8 Environment empty. No drop-in. `INCUS_SECURITY_APPARMOR` unset.
- Child network: unmanaged `eth0`/`lo` only. Storage `default` CREATED. Guest currently IPv6 only after the earlier parent start; IPv4 ping unreachable.
- Current boot journal: `apparmor_parser` Access denied / policy admin privileges, including `lxc-*` profiles.
- Prior boot: dnsmasq user created; `incusbr0` Link UP then DOWN at 17:38:53–17:38:54. Incusd: per-container AppArmor profiles disabled because Incus is already protected by AppArmor.

Historical RC6 L2–L5 used inherited enforcing labels and `INCUS_SECURITY_APPARMOR=false` on each inner daemon only. The existing A7 child never received that inner-daemon setting. Parent `unconfined` matches the historical first nested host observation, not an authorized unconfined repair.

## Fresh disposable fixture

Parent lab `pr333-d1f5-a7r` UUID `dd2cd058-dca9-4edb-b63c-5aa99a7640ab`. Create L0 `c040246f3322bfd05128225f3665f83f`. `box_wait_ready` L0 `d0eff421b1b02679acd92a012330e7dc` TIMED_OUT on UNKNOWN fence `9a7503d4…`; `box_exec` still worked. Preflight L0 `ce86d351f25f1f3391e86308af939b6b`: PID 1 `unconfined`, IPv4 `10.249.1.19`, ping 1.1.1.1 succeeded.

Nested setup L0 `77c4260a863b893bc9f8721daaa2fa5f` `PR333_NESTED_HOST_SETUP=PASS` Incus 7.8. Image import L0 `e35d933e964f640afacdba473c64185d`. Child launch L0 `4eb2d9148108adc50152b4b13106d4a5`: `pr333-d1f5-a7c` UUID `213da537-f93c-463c-aec7-4c3d5b7f5885`, nesting true, autostart false, no AppArmor override. Child PID 1 `incus-user-1001_pr333-d1f5-a7c_</var/lib/incus> (enforce)`. Later L0 `4be4b570ef123b2019ad0465ee367812`: child IPv4 `10.157.93.181`, ping 1.1.1.1 succeeded.

Default inner init helper hash `e241aa81848c5821c985beaf98d6b624de68db9ed65b4f22e774f8100811c67e`. Push L0 `d89c5e3941c9172c77f5c984127f4a49`. Run L0 `8765a01e74c6ea1b7c19346951a685b7` `PR333_A7_DEFAULT_INIT=FAIL rc=1`:

```
Failed to create local member network "incusbr0" ... apparmor_parser ... incus_dnsmasq-incusbr0: exit status 243
apparmor_parser: Unable to replace "incus_dnsmasq-incusbr0_</var/lib/incus>". Access denied. You need policy admin privileges to manage profiles.
```

Storage `default` CREATED. No managed network. Child remained enforce. Inner daemon Environment empty.

Inner-daemon-only helper hash `c30a59e987815f8d49898729aa3bcf05d056a1c544e2c114669bd0336503adf6`. L0 `fcc0b013f6559b57af859073675c0f2c`:

- Child PID 1 remained enforce before and after.
- `incus.service` and incusd process Environment `INCUS_SECURITY_APPARMOR=false`.
- Incusd logged `AppArmor support has been manually disabled`.
- Retry of `admin init --auto` failed `Storage has already been configured`. Network still absent.

Network create after that daemon setting, L0 `035de0ee04926d5112a6d037ebaa4b1a`: `incusbr0` CREATED `10.197.208.1/24` and `fd42:d422:8e87:f21f::1/64`. Child PID 1 still enforce. This is functional network creation, not independent per-depth AppArmor isolation.

Grandchild default launch L0 `b2f78c771deb06c89fe9432ee3c5b747` failed first because the incomplete init left the default profile without a root disk. After adding the root device, L0 `81737f920390cbb9d61cca2a18c9a90d` created `pr333-d1f5-a7g` STOPPED; start failed. Log L0 `a3a2a928351711be1166e172049632f2`:

- `cgroup2_devices` BPF program load Operation not permitted
- Failed to change AppArmor profile to unconfined

`lxc.apparmor.profile=unchanged` set/launch L0 `acca6bfc5f029c5aa988b24aafa4d606` and `0abf33a8dd0b65484a1a3ec372b63724` both refused `Unknown configuration key: lxc.apparmor.profile` while the inner daemon AppArmor integration was disabled. Parent PID 1 remained `unconfined`; parent `incus.service` Environment remained empty.

## MCP and guidance review

- `box_create` description warns not to disable host AppArmor and that nesting needs verified Project/AppArmor/UID/GID constraints.
- `security.nesting` schema says it does not automatically authorize safe recursive Incus.
- `lxc.apparmor.profile` schema already says never use unconfined to repair recursion and mentions inner-daemon `INCUS_SECURITY_APPARMOR`.
- `box_clone` / `box_import` descriptions do not mention nesting or AppArmor.
- Server Instructions do not distinguish functional nesting from independent per-depth security.
- Current `NESTING.md` forbade unconfined/privileged fallback but did not name the 243 policy-admin limit or the label checks.

A small `NESTING.md` clarification and a `MANUAL_INSTALL.md` pointer were prepared. They do not advertise the inner-daemon flag as independent security or as a complete 7.8 bootstrap. MCP description/catalog regeneration was not done in this pass.

## Verdict

| Case | Verdict |
| --- | --- |
| Existing A7 child default inner Incus | FAIL / BLOCKED: enforce child, no managed bridge |
| Fresh default init exact 243 | observed |
| Inner-daemon flag then managed network | observed functional network creation; child remained enforce |
| Grandchild default start | FAIL: unconfined transition denied and BPF EPERM |
| Grandchild `unchanged` on Incus 7.8 with daemon AppArmor disabled | FAIL: unknown configuration key |
| A7 extra-layer cold boot | BLOCKED |
| Independent receiver positive path | retained PASS, not cold-boot proof |

Cleanup: disposable fixture `pr333-d1f5-a7r` and its nested child/grandchild records retained. A7 parent not rebooted. Existing `pr333-a7-child` not modified. Independent receiver topology remains the A7 packet path.
