# PR #333 · Cursor handoff and installed acceptance

Codex owns product fixes on [#333](https://github.com/vanishs/boxweave/pull/333)
against v1. Cursor owns long installed tests, failure evidence and cleanup.
Keep the PR in draft while any required case remains open. Do not merge or
publish. Leave UNKNOWN originals and conflicted packet operations untouched.

## Current priorities after 5d9be485

1. **A12 first.** Repeat starts without further grant churn. The
   [13c579ef run](https://github.com/vanishs/boxweave/pull/333#issuecomment-7901985161)
   reported 14.048 s for eight Boxes versus 12.975 s on f04549ad and
   9.951 s on v1.7.1. History alone took 404–515 ms per sampled check.
   These are observations from different histories. Establish a paired
   baseline before attributing a regression or improvement to code.
2. **A9 in parallel.** Use the separate preservation and preparation
   cases below. The [f04549ad report](https://github.com/vanishs/boxweave/pull/333#issuecomment-7901219983)
   confirms a UUID round trip. It does not locate the first change to a claim.
3. **A10.** [Nested evidence](https://github.com/vanishs/boxweave/pull/333#issuecomment-7902473099)
   covers guest lifecycle, foreign isolation after churn and simulated IPv6.
   Docker staging occurs on the GitHub-hosted outer runner. Check the final
   S2.5 job log for both S25_DOCKER_STAGE_FAILURE_CLEANUP=PASS and
   S25_DOCKER_STAGE_SUCCESS_CLEANUP=PASS. Each requires the original DROP
   policy and no run-labelled rule after cleanup. Failure uses child exit 73
   before real bootstrap. NOT_EXERCISED leaves this subcase open. Do not
   install Docker inside L1 for this test.
4. Retain the [A3 IPv4 namespace result](https://github.com/vanishs/boxweave/pull/333#issuecomment-7901985161)
   as baseline. Recheck affected rows on the candidate. It does not prove
   public WAN or physical coverage. Continue A6 VLAN and A8 exceptional
   teardown independently in isolated labs with controlled fault injection.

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
Repeat for each routed family. Use the existing transfer probe for established
flows. This helper covers new connections only.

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
- A12. Reuse existing warm samples, compare equal workloads and report
  SDK call counts and lock waits. Avoid churning retained directions.
  Check L0 output capacity before expensive runs. If prestart quota
  refuses execution, stop creating replacement labs for that same cause.
  Continue independent checks and report the original IDs.

Keep the evidence table current. Give a short update after each resolved
blocker, then continue without waiting. No merge or publication.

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
| A12 | Measure Create, Start, grant and revoke with 2 and 8 Boxes. Compare identical workloads against v1 and the #332 control where supported. | Report cold sample, warm sample count, median, range, failures, SDK call counts by scope and lock waits. Explain material regressions. No new global inventory scan on routine LAN checks. |

For A12 use at least five warm cycles per configuration. Keep hardware,
images and concurrency constant. Separate inherited first-lease and global
identity checks from new LAN work. A missing trace is unknown. Do not infer
zero calls or compare incompatible timing runs.

Use a 9eeb2f08 baseline and the candidate on the same quiescent lab
with identical CPU quota, Box population, active directions, bridge,
binary build options and policy history. Use a reviewed same-protocol
upgrade. Run start/stop only in this comparison. Record policy file count
before and after from the trusted lab and cross-check history_records
on the candidate. Capture BOXWEAVE_TRACE_LAN_PREFLIGHT=1 separately
and restore the lifecycle unit. Report origin_us, history_us, lan_us,
peer_us, original_guard_us, ownership_us, lock_us and scope_reads.
The two readbacks overlap. Report history_us per record only for nonzero
counts. Run grant/revoke workloads separately with matching initial history
and direction order, since every successful change appends a record.
Check rejected corrupt history, cancellation and recovery on the candidate.
Keep any unexplained repeatable slowdown open.

### A9 mandatory release round trip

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
   on the candidate and check real traffic in both directions. Separately
   exercise an already stopped, autostart-off fixture with a retained network
   Forward when available. A live Forward blocks ordinary stop even on the
   candidate. A Unix listener additionally needs live runtime verification.
   If a supported fixture is unavailable, mark that combination BLOCKED.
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
| A1 / guided | pending | pending | pending | pending | pending | OPEN |

**Ready for owner review** requires all rows PASS, no unresolved containment
or recovery issue, green final workflows and documented cleanup. Otherwise
report **HOLD**, the exact failing or blocked IDs, impact, evidence and
remaining action. Separate a merge recommendation from release qualification.
