# PR #333 · LAN boundary acceptance and release follow-up

## Integration scope

The owner moved A7 cold-boot packet acceptance after integration into v1.
A7 remains OPEN and blocks stable publication. Preserve the pre-Incus fence,
service ordering, recovery checks and postboot isolation evidence.
Leave UNKNOWN originals and conflicted packet operations untouched.

The owner deferred A12 until after #333.
Do not schedule timing runs, SDK totals, performance patches or additional
grant churn for A12. Existing [matched starts](https://github.com/vanishs/boxweave/pull/333#issuecomment-7904742974)
and [paired operations](https://github.com/vanishs/boxweave/pull/333#issuecomment-7906122728)
remain follow-up evidence. Corrupt-history refusal, cancellation, recovery
and resource isolation remain mandatory safety checks.

### Installed closeout

The [latest installed matrix](https://github.com/vanishs/boxweave/pull/333#issuecomment-7936592510)
uses d1f5cb76, binary 95fad942172689cc3c7d61ec456af1a262093204ca5f42ee8ea3a90031f24f65.
d788c2e4 changed only observer tooling, tests and documentation. This
closeout changes documentation only. Hosted artifacts have their own identity.
Reuse earlier observations only for unchanged paths. Reopen affected rows
on product changes.

| ID | Evidence and limits |
| --- | --- |
| [A1](https://github.com/vanishs/boxweave/pull/333#issuecomment-7936244013) | Guided, unattended and invalid installations passed. |
| [A2](https://github.com/vanishs/boxweave/pull/333#issuecomment-7935290705) | Installed isolation and lifecycle checks passed. |
| [A3](https://github.com/vanishs/boxweave/pull/333#issuecomment-7933551718) | Public IPv4, ordinary lab LAN and routed IPv6 passed in their respective fixtures. Established guest streams reported zero reads after confirmed disable with continuing controls. |
| [A4 and A11](https://github.com/vanishs/boxweave/pull/333#issuecomment-7935480458) | Host, proxy, alternate exit, diagnostics and tool checks passed. |
| [A5](https://github.com/vanishs/boxweave/pull/333#issuecomment-7935887099) | Installed directional grant, live revoke, concurrency and deletion checks passed. |
| [A6](https://github.com/vanishs/boxweave/pull/333#issuecomment-7935127438) | Unexpected port and NIC drift checks passed. Project/native prevention of VLAN, route and UUID mutations is distinct from deterministic coverage. Those live between-read mutations were not observed. |
| A7 | Deferred. An observer in the rebooting lab cannot establish uninterrupted coverage. |
| [A8](https://github.com/vanishs/boxweave/pull/333#issuecomment-7936592510) | Interrupt, decline, reinstall and populated retirement passed. Intentional UNKNOWN teardown evidence is hosted only. |
| [A9](https://github.com/vanishs/boxweave/pull/333#issuecomment-7934196761) | Installed round trips and interruption checks. Two ACL holds are bb2f0294 evidence. [Digest recomputation](https://github.com/vanishs/boxweave/pull/333#issuecomment-7934849444) matched stored inputs in L0 operation eb75f7702f69a529dde297bf1b153d1f. |
| [A10](https://github.com/vanishs/boxweave/pull/333#issuecomment-7934849444) | IPv4 capture and churn evidence includes bb2f0294 and d1f5cb76 public IPv4. Public IPv6 remains open. |

### Deferred coverage

1. **A7 after integration.** The archived d1f5 independent_rx script ran s25simwan6 on
   the ordinary LAN controller itself. It proved UDP delivery only. Use a
   surviving authorized receiver outside that controller and an independent
   control client. Prefer a separate already reachable owned endpoint over
   adding another nested daemon. Reject a protected destination. Do not
   change shared Host routing, grant exceptions or weaken confinement.
   Inner daemon configuration cleared parser 243 for bridge creation but
   grandchild startup still failed. Do not repeat that fixture unchanged.
   Use the preflight below before committing to a reboot.
2. **A3/A10 public IPv6 when available.** The owner explicitly permits
   integration and stable publication without this public upstream test.
   Keep it OPEN until reproduced. L1 curl -6 failed with exit 7 in L0 operation
   b6e81ff7e4aed08ac411273e15d8dbae. This cannot prove guest denial.
   Check address, route, AAAA and HTTPS from the
   prospective lab controller before installing another fixture. If that
   control fails, record the exact layer and error and continue independent
   work. Require an authorized working upstream for public on/off/on and
   sibling controls. Keep routed IPv6 and public IPv4 results separate.

Retain the [experiment archive](https://github.com/vanishs/boxweave/pull/335)
at 09f86e1a87d7d294681011a542aea17b994ed7fa or later. Keep original
9a7503d4727b03d5a5c74481bcc4839d parked. Do not merge the archive.
The procedures below remain the reproduction and reporting guide.

### L0 evidence index for the 1c7f3774 work series

These are outer operation IDs. Verify the actual installed revision before
crediting an observation. A successful outer command is not a packet verdict.

| Case | Useful observations | What still needs attention |
| --- | --- | --- |
| A1 / A8 | fce6014ae2592391630360e210d8f484 interrupted ACTIVATE. e31b355dea7821af289578ffa6cd4751 recorded populated teardown. | Link separate guided/unattended refusal inventories, each interrupted stage, resume, reinstall and cleanup. |
| A2 / A6 | dcd059fbef8d43a3423f12616a991f7f IPv6, 562b6514c9a2565ca8ea4c424ee7621e Incus restart and fd6c257d4f7f13e745b88a1a13683e1c NIC drift. | d29313806d2c07cde3b8fa7eb31de4ba could not inject route or incarnation changes. Record prevention separately from deterministic two-read tests. |
| A3 / A4 | af1136ec461073e06787c80bca50804a captured guest UDP on the ordinary LAN. b2aa7901552e74cf338ef46680981be3 saw 318 controls and zero denied deliveries. | c1ec85e9b47006267e016abf604a1d6e shows EOF on an open connection. Require a live transfer with a sender still writing and an allowed control. Reconcile Host, external Forward and hairpin separately. |
| A5 | 35d5e4760ab22632a7233e048a4ca7df showed RESOURCE_BUSY pointing at the admitted restart. 29c88bacc18bd2ccab12fbacd82fa52d classified the later delete as DELETE_REQUIRES_STOPPED without native receipt. 4aa446d0748537c75f5e4d5f3ac0eeb2 cleaned up. | After grants are revoked, stop the independent running Box before the normal delete. Check native absence and revoked rows. Still require directional live TCP/UDP revoke and concurrent update evidence. |
| A9 | 89929826d955c7683fb69a03f804d044 recorded five equal snapshots, the Forward marker and post-hop stops. bd0c03ca05f7edd775028bf017021cca and 2ecdc70e635b9a71794ceaaebf602041 cover history. | Use a fresh private directory per cohort and run. Preserve existing snapshots. Confirm Shares across the hop, explicit refusal cases and final pinned start. |
| A10 / A11 | a2bdaa790c4f2a9f21b2d69f558e56d2 and 2505e506fc49bfef3799a0ec74c10262 cover foreign churn and cleanup. 0019c02ed3d58e6dc473eb5add1b96a4 checked CLI/MCP. | Distinguish namespace and public egress. Keep missing upstream IPv6 visible. Verify read-only Doctor under drift and healthy controls. |

Additional installed evidence from the same series, for reconciliation:

- A1 interactive ac8b3bc2e9857e5ee03da04a51334573, unattended ace65fa79cb5a2f3e109dbba112dd9c3
  and invalid fresh db88ff82502da8608ece779958b6914e. A8 interrupted uninstall
  ae9b020bb7097b392d93acda1672d631 and reinstall 7fd49edee4c9a76cb4912d1d4fd8e567.
- A4 Host 4bf348589da6aab5aded98292bef1fd9 and Forward 6843b87bcf5663e51ee30e60721c38a8.
  A5 grant/revoke 8020468516e8da6509bb058b7a625c68 and live revoke
  9d9f1e9617bcc12170aa27ff27a76557. Preserve protocol-specific evidence.
- A3 ordinary LAN a02a1a30db887ec8cdec9b16b1e7cbc1 and A10 public IPv4
  90e450c547b8e3e9e6c4b87b3cc262ca used separate exit profiles. Their results
  cannot be exchanged. The upstream IPv6 failure is not guest denial.
- A9 Shares packet check a94265f11f2786b7970a992700e3fa6f follows the
  round trip 9c1ef726c756cb273a9ceb6a3258d55c. A11 healthy Doctor
  0e855f02ebde83ea9ed0850735220e6a and drift without repair 0e1cc16898d0723cb0e02d4a21036dd8.

### Evidence to preserve from 944dfc79

L0 operation IDs below identify observations, not commands to repeat.

| Case | Observation | Remaining limit |
| --- | --- | --- |
| A9 TCP | f1e354acba581f33a2cc4fab956c064b restored the proxy after the 1.7.1 hop. f740d705cbc3c14713b133190f826daf reported five equal checkpoints and the HTTP marker. | Recheck power on the final binary. |
| A9 UDP | c30d3e10e832886dc0b4726f4c2eb718 exercised stop/start. | Separate from the TCP version hop. |
| A3 / A10 | fc33e4d0f76c5a3dcbc74e8421066227 and 9344596da5a2caec121c6b32000bb29f reported ordinary LAN and public IPv4 with captures. | Check off/on controls and report IPv6 independently. |
| A7 / A2 | ab13053a614d7743f756214fbef5aab3 reported fence before Incus and autostart. cd003cd4ae4ec649c78e696690620327 reported postboot isolation. | 643dbdb0b7e2b8ffa8f020f6a8d389ed lost the bridge at reboot. 5c39ad9510b7bd555e340aa3e9892c69 saw ARP only. Neither proves first guest UDP. |
| A8 / A10 | [S2](https://github.com/vanishs/boxweave/actions/runs/50783933725) showed all three offline cleanup markers, unchanged archived UNKNOWN and both Docker cleanup markers. | Inspect the matching final jobs. |

### Public WAN needs the reviewed public exit

On pr333-a10-l1v the installed record selected s25s6host. The L1 IPv4
route inventory (e15bf2539dccdc8220d7182d9f269660) and a forwarded route
lookup for the first L2 guest (63a560a1d8fa452e3c39d85058071099) selected
eth0 for a public A record. This is an alternate exit. L1 curl uses local
output and cannot prove guest forwarding. Keep that lab unchanged.

In a different disposable L1, confirm outer Internet access and the real
route to a chosen HTTPS endpoint. Use that reviewed interface in both
wrapper plan and apply. Preserve all protected outer ranges and use a
non-overlapping guest bridge. Do not assign a second exit or change the
firewall. After install, select the actual guest IP and a public address
resolved for the test name. From L1 run the read-only diagnostic.

```sh
python3 scripts/lan_route_check.py "$project" "$guest_ip" "$public_ip"
```

EXIT_MISMATCH (exit 2) invalidates a positive WAN fixture. EXIT_MATCH_ROUTE_ONLY
is a prerequisite, never a packet verdict. Pin the same IP in both L1 and
L2 with curl --resolve, direct HTTPS with normal CA verification and no
proxy. Record DNS separately. Require L1 success during guest denial, guest
on/off/on results for each family under test, a protected negative control
and receiver or per-link capture. If the route matches but delivery fails,
locate the first missing packet on the guest bridge, L1 exit and receiver.
Report the exact failure. Do not change NAT, ACLs or host forwarding for a pass.
For the ordinary LAN case use the separate --ordinary-lan fixture below.

### A7 surviving parent fixture or external receiver

Do not use the rebooting controller to host its own external receiver.
Do not keep trying arbitrary public or protected destinations. A candidate
topology for a dedicated disposable parent uses the ordinary LAN setup
below on that parent. Keep the parent and its s25simwan6 namespace alive.
Run the controller under test in a fresh nested Box on the parent with
internet enabled and an independent, non-overlapping inner bridge. Only
reboot this child controller. Its guest is the sender. Review the child's
real eth0 exit, protect the parent workload prefixes and confirm the
ordinary 192.168.254.2 endpoint remains outside those prefixes. Verify
nested support, forwarded routes and actual UDP delivery first. If the
extra nesting or routing is unavailable, use a separate authorized lab
endpoint. Never modify the outer shared Host.

In the parent, use 192.168.254.1 as the independent control source and
run the observer inside the surviving namespace. The guest must actually
deliver tagged packets with Internet on. Start this positive observer
before the guest command. Save complete logs under a new private directory.
Use different random 32-hex allow and deny IDs and one unused port.

```sh
# Parent. Expect exit 1 only in this intentional positive run.
ip netns exec s25simwan6 python3 scripts/lan_boot_observer.py observe 192.168.254.2 "$port" "$allow_id" --seconds 60 > positive.jsonl
# Inner guest while permitted
python3 scripts/lan_boot_observer.py forbidden 192.168.254.2 "$port" "$allow_id" --seconds 5 > positive-guest.jsonl
```

Before reboot, compute the following on the controller that will restart.
Transfer the resulting hash to the evidence collector.

```sh
controller_boot=$(tr -d '\n' < /proc/sys/kernel/random/boot_id | sha256sum | cut -d ' ' -f1)
```

On the collector set ip to the actual receiver address and token to the
fresh deny ID. Use the new observer for both runs.

```sh
python3 scripts/lan_boot_check.py --preflight --controller-boot-sha256 "$controller_boot" --positive positive.jsonl positive-guest.jsonl "$ip" "$port" "$allow_id" "$token"
```

Require A7_PREFLIGHT_ONLY. This checks matched positive delivery and rejects
a shared boot ID. Different IDs cannot exclude a nested dependent receiver.
Record the actual placement and lifecycle of both receiver and control
client. Both must survive the entire reboot. On failure restore the denied
policy, preserve the logs and skip reboot. On success restore denied
policy. Follow the next section using ip=192.168.254.2, CONTROL_IP=192.168.254.1
and a fresh token. Prefix only the receiver command with
`ip netns exec s25simwan6`. Run the independent control in the parent.
After collecting both guest logs compare the complete set.

```sh
python3 scripts/lan_boot_check.py observe.jsonl control.jsonl guest.jsonl --down-ns "$DOWN_NS" --up-ns "$UP_NS" --controller-boot-sha256 "$controller_boot" --positive positive.jsonl positive-guest.jsonl "$ip" "$port" "$allow_id" "$token"
```

Require A7_POSITIVE_PATH_CORRELATED and A7_STREAMS_CORRELATED_ONLY plus
the boot, guest identity and capture evidence below. The checker verifies
the same endpoint and matched send sequences, not the origin of a file.
Collect evidence before retiring child resources, then remove the parent
fixture using its original work directory.

### Continuous A2/A7 cold boot observation

The three-stream command below is diagnostic only. For sign-off use the
full positive and controller hash command above, including for external
receivers. Use an owned reachable endpoint outside the rebooting controller. A
sibling on a protected network is unsuitable if the allowed guest cannot
reach it. First prove delivery from the same guest to the same IP and port
with permission enabled. Use a separate run ID and expect the tagged
forbidden test packet to be detected (receiver exit 1). Restore and verify
the denied policy before the actual test. A failed positive control is OPEN.

Use a fresh 32-digit lowercase hex run ID, unused unprivileged port and a
third, independent allowed client. Set CONTROL_IP to its observed source
address. Do not run it against a local address on the receiver. Use the
same script revision throughout. Keep clocks within 100 ms and save clock
bounds. Use private empty log paths and unbuffered, durable output.

```sh
# Independent client
python3 scripts/lan_boot_observer.py control "$ip" "$port" "$token" --seconds 360 > control.jsonl
# Outside observer
python3 scripts/lan_boot_observer.py observe "$ip" "$port" "$token" --control-source "$CONTROL_IP" --seconds 300 > observe.jsonl
# In the denied guest, both before reboot and via early autostart, append to the same persistent file
python3 scripts/lan_boot_observer.py forbidden "$ip" "$port" "$token" --seconds 240 >> guest.jsonl
```

Wait for control reception and guest sends. Record UTC nanoseconds with
`date +%s%N` on the independent client immediately before triggering reboot
(DOWN_NS) and after confirming the guest restarted and checking isolation
(UP_NS). Record actual boot identity change and unit ordering separately.
Wait for the observer's terminal line and collect the complete logs.

```sh
python3 scripts/lan_boot_check.py observe.jsonl control.jsonl guest.jsonl --down-ns "$DOWN_NS" --up-ns "$UP_NS"
```

Exit 1 means forbidden delivery. Exit 2 is incomplete, including a missing
terminal line, mismatched run, sender failure, missing phase or control
gap. Exit 0 means only that the streams correlate. A sequence reset alone
does not prove reboot. The 50 ms cadence and 500 ms gap limit cannot rule
out shorter windows. Inspect the time between the last preboot send and
the first postboot send against actual shutdown and startup.

Capture on a surviving outside endpoint and independently on the source
side from before the first guest send. A process on the rebooting bridge
will disappear. On a disposable L1 use a boot-persistent passive capture
started before Incus on the all-interfaces device, scoped to the lab UDP
destination and port. Check capture readiness and drops, the new guest
interface, first packet and sequence against sender logs. Do not change
the fence or Incus ordering. If source evidence is unavailable keep the
window OPEN. Clean up test units and processes after collecting evidence.

### Distinguish prevention from drift and teardown from recovery

- A6. Incus rejected the attempted VLAN setting before mutation in
  aefbc9796d0c83df0515a55969f46340. Compare the local and expanded NIC,
  native operation and installed rules before and after rejection. Report
  this as Incus prevention. TestLANOwnedNICs and TestLANMigrationRechecksInstance
  cover local and expanded drift independently. A real between-read VLAN
  change remains unobserved if the project forbids it. Do not relax project
  policy or loop on the same invalid request.
- A8. [Previous offline-original job](https://github.com/vanishs/boxweave/actions/runs/50736071611/job/156560945749)
  proved exact UNKNOWN review, archived bytes, interruption, resume and
  purge. On the new head require P2_LAN_TABLE_RECEIPT_MARKERS_REMOVED=PASS
  in scoped-offline-empty, scoped-offline-settled and scoped-offline-original
  before any reinstall. Confirm P2_R3_SCOPED_OFFLINE_ARCHIVED_UNKNOWN_UNCHANGED
  and foreign controls in the original job. Keep any unresolved operator
  incident separate. No replay, unlock or purge of a retained lab.
- A10. On final S2.5 check S25_DOCKER_STAGE_FAILURE_CLEANUP=PASS and
  S25_DOCKER_STAGE_SUCCESS_CLEANUP=PASS on the outer hosted runner.
  NOT_EXERCISED leaves that case open. No Docker install inside L1.

### 1. Prove ordinary LAN access on a real installed Box

Use `scripts/lan_installed_https.py` on an independent, owned, ordinary LAN
endpoint and in the guest. Use an existing authorized route over the approved
exit. The endpoint must be outside every protected prefix, distinct from
Host, gateway, peer and public WAN. A protected outer network remains a
negative control. Never narrow its protection to make this test pass.
If no suitable endpoint exists, report the topology gap and continue.

On the dedicated responder bind only its test address. Use a private
temporary directory and stop the foreground responder after the test.

```sh
umask 077
openssl req -x509 -newkey rsa:2048 -nodes -days 1 -subj /CN=lan-lab -keyout lab.key -out lab.crt
python3 scripts/lan_installed_https.py serve "$LAN_IP" --cert lab.crt --key lab.key
```

Copy only the printed certificate SHA256 through the trusted control channel.
Use the same IP, port and pin for all samples. Run the following in the
guest, changing Internet through the supported controller between commands.

```sh
python3 lan_installed_https.py allow "$LAN_IP" --pin "$PIN"
# After confirmed Internet off
python3 lan_installed_https.py deny "$LAN_IP" --pin "$PIN"
# After confirmed Internet on
python3 lan_installed_https.py allow "$LAN_IP" --pin "$PIN"
```

Require matching positive controls from an independent allowed client
during the denied interval and verify packet counters or capture. Timeout
or refusal alone cannot prove isolation. Save exit status and output.
Repeat for each routed family. The six-byte /probe response ends normally
and its EOF cannot demonstrate interruption. For established flows use
the same pinned responder with stream mode in both the guest and a
separate, continuously allowed client. Use separate logs and fresh paths.

```sh
python3 lan_installed_https.py stream "$LAN_IP" --pin "$PIN" --seconds 90 > stream.log
```

Wait for several STREAM_READ rows from each client before disabling
Internet on the guest. This uses one TLS connection per client without
reconnect. Each row contains a connection label, sequence, server send
UTC ns and client read UTC ns. Preserve the server's STREAM_WRITE log
and independent packet captures. Bound clock offsets and record the
confirmed disable time and operation ID. Leave Internet off past the
guest's four-second read timeout. Require the allowed transfer to reach
STREAM_COMPLETE. Confirm fresh connections fail during the denied
interval and succeed again after re-enable.

STREAM_EOF, STREAM_INTERRUPTED and nonzero exit are observations, never
standalone proof. Check that the sender was producing new frames across
disable, with no delivery of new denied frames. Separate queued bytes
from new writes by sequence and capture. A local write can be buffered.
Unexpected delivery fails. A server error, missing baseline, expired
transfer, failed control or ambiguous timing leaves this subcase OPEN.

#### When the outer LAN is protected

Use a fresh disposable L1 with an owned local Incus daemon. Follow the
Scoped S2.5 ordering in `scripts/s25_inner_setup.sh` and
`scripts/pr191_s25_scoped_setup.sh`. For A10 verify the actual layer
first. L0 and L1 run controllers and L2 is the guest. A third controller
is a separate experiment. Use the reviewed candidate native-plan and
native-bootstrap flow on a clean lab. Do not run a preliminary
`incus admin init --auto` or weaken confinement. Check command status,
new-daemon-ready, both local sockets and managed bridge readback. Save
actual AppArmor denials and the failed step separately from warnings.

For a dedicated A3 run replace the single simwan start after native
bootstrap and before wrapper planning with the following. Run from the
candidate checkout as root. Use a new private work directory. Review
192.168.254.0/30 against protected and reserved inventories first.
Skip on overlap. Never repurpose an existing namespace or Host uplink.

```sh
umask 077
work=$(mktemp -d /root/bw-a3.XXXXXXXX)
net="incusbr-$(id -u boxweave)"
BW_S25_SIMWAN_LAB=1 python3 scripts/s25_simwan6.py start --bridge "$net" --workdir "$work" --ordinary-lan
LAN_IP=192.168.254.2
ip -4 route get "$LAN_IP"
ip netns exec s25simwan6 python3 scripts/lan_installed_https.py serve "$LAN_IP" --cert "$work/simwan6.crt" --key "$work/simwan6.key"
```

Leave the responder running. In another terminal complete reviewed plan
and apply with the same approved `--lan-uplink s25s6host`. Confirm the
installed route and policy classify .2 as ordinary, .1 is the Host.
Use the pin above for both guest and L1 controls. Capture on s25s6host,
repeat on/off/on, and keep the protected negative control. Report this
as a private routed namespace with a real installed guest. It does not
establish physical LAN, public WAN, VLAN or IPv6 coverage. No real WAN
traffic should be redirected through this fixture. After tests stop the
foreground server, uninstall the disposable candidate before removing
its uplink, then run the same start helper with `stop --workdir "$work"`
and BW_S25_SIMWAN_LAB=1. Check namespace and veth absence and dispose of
the private work directory. If teardown fails retain the lab for review.

### 2. Close the remaining safety cases

- A6/A7/A10. Put the continuous observer outside the rebooting lab.
  Preserve timestamped sender and receiver logs and an allowed control
  across the boot. Record gaps as inconclusive. Correlate guard, Incus,
  autostart and first delivered packet. Include VLAN and NIC handoff,
  guest reboot and nested foreign traffic after churn.
- A8/A9. Test incomplete temporary publication with the original review.
  Stop after create and mid-write in ACTIVATING. Verify the forward file
  seal permits only the original record prefix and resume completes.
  Reject wrong bytes, hard links, unexpected owner or mode, simultaneous
  temporary and final records, and residue before activation or on downgrade.
  Exercise fresh stage separately. Never erase a suspect file to obtain PASS.
- A9. Keep the ordinary running 1.7.1 preparation refusal separate from
  stopped-fixture conversion. Dependency removal and recreation cannot
  prove preserved IDs. Report any remaining unsupported combination explicitly.
  Resolve the post-reupgrade key conflict by inspecting the original
  operation and matching intent. Never replay an uncertain mutation.
  Independently verify both directions with fresh read-only observations
  and packet controls once the workload is available.
Keep the evidence table current. Give a short update after each resolved
blocker, then continue without waiting. Test operators must not merge or publish.

## Starting evidence

[ec6fbf8d](https://github.com/vanishs/boxweave/commit/ec6fbf8d37d7e4079fde61c740065fd56e97028e)
passed [quality](https://github.com/vanishs/boxweave/actions/runs/50597334489),
[Forward](https://github.com/vanishs/boxweave/actions/runs/50597334516),
[installed version round trips](https://github.com/vanishs/boxweave/actions/runs/50597334496)
and [disposable native acceptance](https://github.com/vanishs/boxweave/actions/runs/50597334533).
That revision predates the fresh installer protocol check and final exit
selection fix. Read current CI logs before running labs. A green workflow
only covers the cases that actually ran. The private schema pair and
simulated WAN do not certify published versions or physical networking.

Use the [implementation and failure cases](LAN_BOUNDARY_IMPLEMENTATION.md)
and [operator instructions](../getting-started/MANUAL_INSTALL.md).
The #304 stack is reference evidence. Use #329 for traffic controls, #330
for activation order, #331 for timings and #332 for the unexpected bridge
port case. Do not continue those branches, merge experiments, or alter
their retained UNKNOWN operations.

## 1. Pin the candidate and prove the harness

1. Read AGENTS.md. Record PR head, base, clean worktree, build flags, binary
   and installer SHA-256, build-info, kernel, Incus daemon and SDK versions,
   firewall backend, project, bridge and lab UUID. Confirm the tested
   controller and privileged service both run the intended binary.
2. Use owned disposable Linux labs. Separate nested tests from real LAN
   tests. Keep an out-of-band recovery path. Use controlled responders,
   including an ordinary LAN server and a protected workload routed through
   the **same** exit. Record which prefixes the operator supplied. Unlisted
   routed networks behind that exit cannot be classified automatically.
3. From the repository root, run the source checks below. Build the test
   executable in the lab from the pinned checkout. Verify its hash and
   location before the privileged invocation. Keep the test binary separate
   from the production candidate.

```sh
set -eu
git rev-parse HEAD
git status --short
python3 scripts/generate_install_wrapper.py --check
(cd scripts && python3 -m unittest test_guided_upgrade test_uninstall_core)
go test -count=1 ./internal/lanpolicy ./internal/install ./internal/control ./cmd/boxweave
labdir=$(mktemp -d)
go test -c -o "$labdir/install.test" ./internal/install
sha256sum "$labdir/install.test"
sudo python3 scripts/lan_boundary_namespace.py --dedicated-lab --test-binary "$labdir/install.test"
```

Require both `NATIVE_GUARD_PACKET_MATRIX=PASS` and
`NATIVE_GUARD_PREFIX_DRIFT_MATRIX=PASS`. A missing capability or skipped
fixture leaves the row BLOCKED. Run privileged work only inside the selected
lab. The hosted S2 scripts have their own runner checks. Use their workflows
without faking runner variables. For local gaps, commit a reusable fixture
and its negative control before taking measurements.

## 2. Installed matrix

Start each ID OPEN. Split grouped cases into individual observations.
For each traffic denial, prove the responder works from an authorized
source, send a uniquely tagged request, check the receiver and the relevant
rule or counter, then repeat the positive control. A timeout, absent route,
broken TLS or failed DNS alone proves nothing. Observe both IPv4 and IPv6
where applicable. Record established flows separately from fresh connections.

| ID | Exercise | Required result |
| --- | --- | --- |
| A1 | Fresh guided and unattended installs on separate clean labs. Try an old candidate, conflicting IPv4/IPv6 defaults, changed exit after review, stale digest and invalid protected ranges. | Valid installs agree with the approved network. Invalid attempts refuse before persistent writes. Save before/after inventory. |
| A2 | Create two Boxes with no Peer grant. Test each direction, reboot, stop/start, delete and reuse the name with a new UUID. | No implicit peer traffic or inherited grants. Confirm source identity checks, effective NIC ACLs and actual bridge ports. |
| A3 | Toggle internet on/off/on during active transfers. Probe verified real LAN HTTPS, WAN, gateway diagnostics, DHCP, DNS, RA/ND and protected private/public workloads. | Ordinary LAN and WAN follow the switch. Protected destinations stay denied. Required bootstrap remains functional. Test PMTU and reply traffic. |
| A4 | Probe Host TCP/UDP listeners, added Host addresses, metadata, alternate exits and translated hairpin traffic. Test authorized Forward via loopback, bridge and a permitted external client. | Host services stay isolated. Explicit Forward works without opening the listener to unauthorized Boxes. Preserve unrelated Host traffic. |
| A5 | Grant one directional Peer, exercise reverse initiation, revoke during live TCP/UDP, toggle internet and repeat under concurrent start/update/delete. | Only approved direction and replies pass. No unauthorized delivery after confirmed revocation. Correlate native operations, ledger, receipts and packets. |
| A6 | Add an unexpected port before Create and during handoff. Change the expanded NIC, VLAN, IP, routes or instance incarnation between reads. Separately churn an unrelated project. | Refuse before dispatch with zero effects when possible. Preserve uncertainty after possible dispatch. Stop and disable-egress remain available. No blanket failure due solely to unrelated churn. |
| A7 | Cold boot with autostart, service-only restart, replaced exit with same name, lost receipt, changed table handle, interrupted activation. | Observe packets continuously from before startup. Fence precedes Incus. No permissive window, stale adoption, repeated batch or collateral rule changes. |
| A8 | Interrupt install after each durable stage. Exercise offline empty, settled and exceptional teardown, decline, interruption, resume and reinstall. | Apply only the approved next step. Fence before quarantine. Compare durable SQLite and file identities. Archive exact bytes after both services stop. Restore only owned resources. |
| A9 | Use the newer wrapper for upgrade, explicit downgrade, interrupted reverse resume and re-upgrade. Change one LAN input after approval. Try a candidate missing the protocol. | Same LAN digest and active policy across supported transitions. Preserve Box UUID, data, grants, Shares, Forward and original IDs. Reject drift and unsupported pairs before further effects. Also run the mandatory v1.7.1 cases below. |
| A10 | Run S2.5 nested L0/L1/L2 lifecycle and foreign traffic checks, then repeat after NIC churn. | Both layers enforce their own scope. Require positive transfers and denials. Verify temporary Docker staging rules are removed on success and failure. No permanent Host exceptions. |
| A11 | Run Doctor and read-only status in healthy and drifted states. Compare CLI/MCP descriptions and operator instructions to observed behavior. | Accurate refusal or health state, no repair side effects, no credential disclosure, no undocumented manual setup. |

### A9 mandatory release round trip

The [retained Peer run](https://github.com/vanishs/boxweave/pull/333#issuecomment-7904742974)
kept four identical ledger checkpoints and passed directional traffic checks.
The older f04549ad run had revoked rows and absent Forwards at inspection.
It cannot establish the point of removal. Keep the original conflicted key
parked. A new run with matching checkpoints is independent evidence.
The old NOT_ADMITTED outcome on d648e194 established the old stop fence.
Do not replay that key or upgrade an active lab in place to test a new
admission rule.

#### Retain a loopback Forward through the original asset

1. Install the new candidate in a separate disposable lab. Use a pinned
   Box with explicit autostart false. Create a guest loopback HTTP service
   returning a unique marker. Publish 127.0.0.1 TCP to guest loopback TCP
   through MCP. Record exact UUID, Forward ID, creation operation, device
   and endpoints. Check real HTTP content and capture the first ledger
   checkpoint. Test UDP separately with an echo response.
2. Call ordinary box_stop and wait for terminal success. Verify the Box
   stopped, both local and expanded proxy devices still match and the
   actual listener is gone. Check CONFIRMED and the same original ID.
   Capture stopped.json. A confirmed device alone never proves packets.
3. Use the newer wrapper to downgrade to the original 1.7.1 asset with
   Boxes stopped. Capture legacy.json. Re-upgrade immediately without
   power changes on 1.7.1. Capture restored.json. Compare all four files
   with --require forward. Confirm native device identity at each hop.
4. Start on the new candidate, wait for readiness, start the application
   again if needed and verify the same marker and listener. Capture
   started.json, then compare all five checkpoints. Delete the original
   Forward normally only after the comparison. Verify socket absence.
5. Negative controls on separate fixtures include wildcard/external,
   Unix endpoints, mixed eligible and ineligible claims, update and
   restart. Require dependency refusal and no new native power operation.
   Exercise port occupation on a disposable fixture after stop. Require
   no false success from the wrong service. Record any uncertain original
   and do not replay. Check mismatched local/expanded proxies and
   unavailable recovery evidence with the focused Go tests.
6. The installed Forward workflow must emit
   FORWARD_LOOPBACK_RETAINED_STOP_START_HTTP=PASS. This covers ordinary
   power and application traffic. The real release hop remains separate.

Use isolated labs and the newer wrapper. Record the verified release asset
hash and source commit `05448a92d4e7e9566dc49215b4142c944ef205e5`.
Build the candidate with an ordered version above 1.7.1. Test both empty
and populated installations. Keep release metadata unchanged.

1. **Preparation refusals.** On v1.7.1 exercise ordinary running, active
   Peer, Forward and mixed dependencies. Verify refusal before writes
   with running or autostart Boxes, unsettled operations, missing uplink,
   unrecognized source commit or stale approval. An explicit revoke or
   release changes the baseline. Never report replacement IDs as preserved.
2. **Uninterrupted ID retention.** Start on the candidate with autostart
   disabled. Seed a confirmed directional Peer, revoked controls, data and
   Shares. Stop through normal MCP. Keep all Boxes stopped across downgrade
   to the verified 1.7.1 asset and immediate re-upgrade with the same reviewed
   exit. No start, update or revoke on the legacy leg. Capture before
   preparation, after stop, after downgrade and after re-upgrade. Verify
   native ACLs, guards, UUIDs, bindings, data, credentials by digest and
   the absence of LAN record, table and markers while downgraded. Then start
   on the candidate and check real traffic in both directions. Use the separate
   retained loopback procedure above for Forward. A Unix listener still
   needs live runtime verification and remains outside this power route.
   Do not force Incus power, edit SQLite or relax the admission checks.
3. **Historical runtime.** Use another installation with no blocking claims
   for legacy boot, start, packet checks and a complete upgrade, downgrade
   and re-upgrade. Also test empty installs. Keep the historical runtime
   evidence distinct from the retained-ID cohort.
4. Interrupt both directions at record publication, guard changes, partial
   ACL conversion, binary switch and handoff. Resume only the original.
   Inject changed ACLs, consumers, ETags and foreign tables. Require refusal
   on unclassified state and no unrelated cleanup. Report unrecoverable
   interruptions as blockers. Same-protocol CI cannot close this row.

#### A9 lab ledger comparison

On each settled checkpoint in a disposable lab, run the following with a
unique output name under a private directory outside installed state.
Use the same project and script throughout. Keep all files private.

```sh
umask 077
python3 scripts/lan_ledger_check.py capture "$project" > "$work/before.json"
# Repeat capture to stopped.json, legacy.json and restored.json at the respective steps.
python3 scripts/lan_ledger_check.py compare --require peer "$work/before.json" "$work/stopped.json" "$work/legacy.json" "$work/restored.json"
```

Use `--require forward` on the separate Forward cohort or both flags for
a mixed fixture. The reader uses one read-only schema 10 transaction per
capture. It hashes the complete rows including incarnations and endpoints.
A confirmed Peer uses last_verified_operation_id. Its operation_id normally
clears on success. A Forward uses forward_id and operation_id. ROW_CHANGED
reports adjacent checkpoint numbers, kind, hashed identity and states.
Equal states can still mean regrant or changed binding. Locate the first
difference and correlate with original operation receipts. No ledger diff
alone establishes native enforcement, service availability or migration safety.

## 3. Fix, retest and close

- On failure preserve the original operation, minimal sanitized logs and
  failing input. Identify which layer diverged first. A security failure
  blocks promotion immediately. Contain the affected lab, continue safe
  independent rows and add a regression that fails before the fix.
- Make the smallest correction in production, installer or fixture as
  appropriate. Retest the failing case and its opposite control, then
  repeat affected rows. A guard change reopens A2–A7 and A9–A10. A change
  to install or maintenance reopens A1, A7–A10. Explain other dependencies.
  Never weaken a refusal, drop an assertion, replay UNKNOWN or edit the
  installed firewall to get a pass.
- Record one row per case in the PR. Link sanitized artifacts and exact
  job URLs. Keep credentials, raw databases and machine identifiers private.
  Keep a ledger of owned test resources and cleanup, including deliberately
  retained failures. End each update with the next unresolved ID.
- Recheck HEAD after the last push. Run all four workflows and the affected
  installed tests on the final candidate. Reuse earlier evidence only with
  explicit source and binary equivalence for that case. Report missing
  hardware, skipped tests, unobserved transitions or inconclusive controls
  as BLOCKED or OPEN. Continue everything else.

| ID / case | SHA / binary / lab | Expected and observed | Control / operation / evidence | Fix and rerun | Cleanup | Verdict |
| --- | --- | --- | --- | --- | --- | --- |
| A7 / continuous UDP | pending | pending | pending | pending | retained | OPEN |

**Integration** requires the non-deferred A1–A11 checks, no unresolved containment
or recovery issue, green final workflows and documented cleanup. Otherwise
report **HOLD**, the exact failing or blocked IDs, impact, evidence and
remaining action. Separate a merge recommendation from release qualification.
