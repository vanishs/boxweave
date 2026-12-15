# Endpoint Forward and fresh-install compatibility baseline

Status: P0–P6 complete at scoped source acceptance; P7 complete at scoped installed acceptance, including mixed-revision nested FD, exact recovery-candidate matrix, P5 fault protection and live failed-Start recovery; P8 complete at scoped implementation and measured cohort acceptance; P9 source review and MCP guidance update complete locally, final exact-head hosted acceptance pending.
Starting v1 commit: `733664ed1a348bd0d312116bf7af608bcdab875b`.

## Owner decisions and scope

- Generalize the existing instance-owned Port Forward into Endpoint Forward. Expose owned Box services to the current layer's Host only (`bind=host`); no Host-service-to-Box proxy, arbitrary Host path, raw Incus configuration or cross-Box grant.
- This release is a fresh-install compatibility reset. No upgrade or downgrade from/to any older release is required. Refuse unsupported existing installations without changing their data; do not silently uninstall, discard or adopt old state. Record the exact new released version/schema/layout as the next baseline at release preparation, and retain future migration/upgrade/downgrade infrastructure.
- Stop recurring CI that exists solely to prove compatibility with pre-baseline releases/schemas/layouts. Preserve old scripts, fixtures and workflow logic as explicitly historical/opt-in material, with a documented reproduction ref. Retain current-version safety, fresh install/uninstall, restart/recovery, ownership, source, architecture, native and release gates. Do not disable a gate merely because its filename is historical; classify by asserted behavior. No branch protection or release authorization change.
- No GUI protocol tools, raw Socket Read/Write MCP, separate FD or nesting API, shared volume changes, new proxy daemon or arbitrary reverse proxy. FD transfer and repeated nesting are acceptance cases of the same endpoint feature.

## P0 — upstream and current-tree investigation

Source review completed at starting commit; Incus 7.7 native experiments recorded below. Product implementation and installed-candidate acceptance remain pending.

- [Incus proxy documentation](https://linuxcontainers.org/incus/docs/main/reference/devices_proxy/) (upstream document blob `9fac78f8b21308cd4f4b88632527937ced818cb5`) lists TCP/TCP, UDP/UDP, Unix/Unix and mixed TCP/Unix, UDP/Unix, TCP/UDP in both protocol orders for non-NAT containers. VM support is NAT only; not in product scope. Native support does not prove equivalent stream/datagram or application semantics.
- [Incus proxy implementation](https://github.com/lxc/incus/blob/main/internal/server/device/proxy.go) (blob `e2c3bd42cf37c7fa3cc3f3717aaf7c6a44c8ed86`) supports hotplug, bind side, pathname listener uid/gid/mode and process security uid/gid. Abstract sockets do not accept pathname permissions.
- [Incus forkproxy](https://github.com/lxc/incus/blob/main/cmd/incusd/main_forkproxy.go) (blob `f74784f30ff87b768ef2edd138a0961e6698df0b`) selects unixRelay only when both endpoints are Unix; unixRelayer uses ReadMsgUnix, ParseUnixRights and WriteMsgUnix. It removes a pathname listener before binding and on shutdown. A check-then-create on caller-controlled Host paths is therefore insufficient. Proxy credentials are not transparent and TCP/UDP conversions do not preserve FD passing.
- BW [native adapter](../../internal/native/forward.go), [MCP tools](../../internal/control/forward_tools.go), [state](../../internal/state/network_forward.go), [recovery](../../internal/state/network_recovery.go), [retired history](../../internal/state/network_scoped_retired_forward.go) and [recovery observer](../../internal/recovery/service.go) encode a single protocol and numeric ports. Schema 9 is exact-fingerprinted and inherits the TCP/UDP constraints/index from schema v8. Existing instance-local device ownership, ETag, original-bound admission/finalization, UNKNOWN and scoped cleanup are reusable.
- [Security](../design/SECURITY.md) forbids arbitrary Host Unix binds. Layout v2 Host Shares is an independent operator-controlled inbound publication; do not repurpose it as a caller-writable listener namespace.

### P0 native findings (2026-12-14)

- SDK pin: BW `go.mod` uses Incus v7.7.0. Native host and client observed 7.7; Zabbly package `1:7.7-ubuntu24.04-202612061645`. Upstream source blobs above also match tag v7.7.0.
- Authorized existing lab `pr293-recursive-fresh-lab` (L0-owned UUID `de771cf7-0569-4948-80f0-32c619059a30`); only new disposable local Projects/instances were mutated. The lab's own visible AppArmor label was unconfined relative to its namespace; ordinary child label was `incus-pr296-p0-native_endpoint-fixture_</var/lib/incus> (enforce)`, UID map `0 1000000 999000000`.
- Original native probe [script](../../scripts/pr296_endpoint_native_probe.py), commit `1d89f10fd2f3d28a3f545ddf9e727b6b94ad3acd`, blob `e6750b251425a0eefd15fa503d983887366d2fc7`; external Exec `b1aad60f7b00f04a25d897fa98db8085`. The wrapper exited 1 at cleanup because native Unix listener pathnames remained. Do not report this entire original as PASS. Individual payload and lifecycle results were emitted before that exception. Two earlier preparation failures (local image copy required listening server; split image metadata/rootfs order) are retained as original operations `2a178fdf33abe3a1193677670fdcff6a` and `6abaa7433b96a244ad561f6dba67a31d`. Local export/import resolved them without exposing a daemon endpoint.
- Native follow-up [script](../../scripts/pr296_endpoint_native_followup.py), original Exec `1a6446b640cceb4f74d5a5cd5aab8c6e` (exit 1 at nested image unpack AppArmor policy load). It independently confirmed six stale socket pathnames were not listening and removed only those exact disposable socket inodes. An intentionally colliding regular file in a private test directory was replaced by Incus at listener creation; independent sentinel preserved. Listener UID 1001/GID 990/mode 0660 permitted the boxweave host user and denied nobody (EACCES). The before/after foreign project and instance identity inventory matched. The independent L2 daemon was successfully installed and initialized, but default L3 image unpack failed AppArmor policy admin (exit 243); no outer protection was modified.

| Host listen | Box connect | Native 7.7 observation |
| --- | --- | --- |
| TCP | TCP | Bidirectional short payload PASS |
| UDP | UDP | Bidirectional payload and two datagram boundaries PASS |
| Unix stream | Unix stream | Bidirectional payload and bidirectional memfd SCM_RIGHTS PASS; pathname and abstract target PASS |
| TCP | Unix stream | Bidirectional short payload PASS |
| Unix stream | TCP | Bidirectional short payload PASS |
| Unix stream | UDP | Bidirectional short payload PASS; no general framing guarantee |
| TCP | UDP | Bidirectional short payload PASS; no general framing guarantee |
| UDP | Unix stream | Native rejects at device start: Proxying from udp to non-udp protocol is not supported |
| UDP | TCP | Same native rejection |

The source's UDP listener branch explicitly handles UDP/UDP only. Host Unix listener mode 0660 and root UID/GID were observed in the first probe. The server saw peer credentials (0,0,0) in its namespace, not the original Host client PID. Native stop/delete/remove left stale pathname nodes; start recreated the listener. These findings establish primitive behavior, not BW candidate security or full application compatibility.

### P0 design decisions for implementation

- Keep the existing fixed direction `bind=host`, non-NAT, exact owned instance proxy. Model independent typed `listen` and `connect` endpoints rather than a shared protocol. Include the seven proven combinations above; reject UDP listener to non-UDP connect before admission, with an explicit native capability error. For stream-to-datagram conversion document that generic message boundaries are not preserved. No new reverse/Box-to-Box API. Preserve existing guest loopback defaults; no arbitrary target IP.
- Unix means SOCK_STREAM; no promise of Unix datagrams or seqpacket. Allow absolute guest pathname, and a bounded explicit guest abstract name subject to native proof; validate length, no embedded NUL, and canonical components. Host Unix listener must be a generated pathname under a dedicated managed directory, not an arbitrary requested absolute path or abstract listener. Proposed fixed layout v2 root `/var/lib/boxweave/endpoints/<forward_id>.sock` (short enough for Linux sockaddr_un). Return exact usable path in verified receipt/list. A later outer layer can connect to the path as an ordinary guest target.
- Installer must create/check dedicated directory under the existing root-owned immutable layout root. Only the trusted controller and root may write it, never a guest or arbitrary host client. Candidate default listener owner is service UID/GID with 0660; directory traversal/access policy must be verified against actual local operator use and nesting. If broader Host client access is required, expose only an explicit trusted Host policy, not arbitrary uid/gid/mode or a caller-controlled directory. Verify exact native spec, directory identity and listener inode; refuse existing foreign entries, symlinks, mounts, ambiguous native state or unexpected type. Do not blindly unlink on an uncertain operation. Native absent device plus exact original stale listener identity and proof that no live listener remains are required before scoped cleanup. Persist evidence for recovery/Doctor; preserve current TCP/UDP conflict and exposure rules. No new daemon. Use current layout v2, not Host Shares.
- FD passing is native for Unix/Unix only. It can transfer access to resources beyond the socket itself; authentication and granted descriptor authority remain application/Host operator concerns. Do not advertise transparent peer credentials, cross-machine FD support or full Wayland/D-Bus support. One-hop and repeated-layer SCM_RIGHTS are acceptance cases, not extra features.

### Nested native acceptance — PASS at the recorded topology

- After the initial nested image-unpack failure, used the documented [inherited-enforce configuration](../history/verification/S25_BH019_INCUS76_INHERITED_ENFORCE_RECURSIVE_L5_2026-11-14.md): a newly created inner Restricted Project explicitly opted into lowlevel for the existing exact unchanged-profile option, inner daemon-only `INCUS_SECURITY_APPARMOR=false`, and exact enforced ancestor/descendant label readback. No changes to an existing Project's permissions, outer kernel security, or outer daemon. Both independent daemons were 7.7. Inner child UID map was `0 1000000 998000000`; inner host and child shared the enforced label. This is not independent per-depth AppArmor policy isolation.
- Preserved failed original `da3334613400b487d8ad3bd95c5aa10d` (exit 1, no returned FD). Diagnostic original `6c4df2039085ef16cd07e2af0f382f7c` (exit 1) proved the outer-only plain and FD round trips; inner and chained plain connections reset. Inner native log identified target pathname ENOENT, not an FD-specific error. The earlier nested exec-stream server did not have independently proved sustained service availability. Do not infer an upstream proxy defect from those failed runs.
- Final [follow-up probe](../../scripts/pr296_endpoint_native_followup.py) commit `e63205eaae843187d8269aba1d374d6c899b575b`, blob `e0b0906d204b971852b6bb6d777ead48df62a167`, delivery `12821574d9ee6bc4eaaf780f407225b1`, identity/py_compile `2c8e6f04fa5669291567e49744f4f396`, Exec `23bbc43b3f9f1d056294e0f9de6c7781`, guest exit 0. Uses detached systemd test services inside disposable fixtures, independently observes pathname and abstract listeners with stat/ss and same mount namespace as instance PID 1, then runs direct and proxied connections. Changed server lifetime and pathname together; the exact cause of the prior ENOENT is not isolated.
- Final topology: existing L0-owned disposable L1 lab host -> fresh L2 container / independent Incus 7.7 -> fresh L3 container. L1 listener -> L2 pathname proxy -> L3 service. Tested pathname target and abstract target. Every case below returned exact plain echo and one real returned FD whose memfd contents matched; server independently checked incoming memfd contents, and journal showed received SCM_RIGHTS in both directions. All five proxy logs reported Started without the preceding connection error. Before/after project and instance identity inventory matched; test containers, projects, images and scoped stale pathnames cleaned. Earlier permission/collision findings repeated.

| Final case | Plain round trip | Bidirectional memfd |
| --- | --- | --- |
| L3 direct pathname | PASS | PASS |
| L3 direct abstract | PASS | PASS |
| L2 inner proxy pathname | PASS | PASS |
| L2 inner proxy abstract target | PASS | PASS |
| L1 outer-only proxy | PASS | PASS |
| L1 two-hop pathname target | PASS | PASS |
| L1 two-hop abstract target | PASS | PASS |

P0 exit: native protocol matrix, pathname/abstract target, permission and overwrite behavior, single-hop and two-hop FD transfer, lifecycle residue and independent cleanup observations are sufficient to begin P1. The native listener cleanup flaw is an explicit P3/P5 implementation obligation, not an assertion of Incus cleanup success. P7 must verify the actual BW candidate and installed/nested behavior, including safe stale-path cleanup, operational failures, exact identity, approved exposure, and live application/FD limitations. No assertion of universal Wayland/D-Bus, arbitrary depth, physical LAN or hostile-tenant isolation.

## P1 — typed endpoint model and clean schema baseline

P1 complete at scoped source acceptance; no new UDS native or MCP admission is exposed yet.

- [Endpoint model](../../internal/endpoint/endpoint.go): independent Listen/Connect typed union; seven supported combinations; reject UDP listener to a non-UDP target; canonical network addresses and port ranges; guest Unix pathname/abstract name validation; managed Host listener derives only from the exact Forward ID. Guest network connect remains IPv4 loopback, preserving the existing boundary.
- [Schema 10](../../internal/state/schema_endpoint_v10.go): one canonical set of listen/connect columns, per-type SQL shape constraints, independent network/Unix active listener indexes, frozen fingerprint `11011909da36450c6bdbc10512702def255dcb7b3378c19c9d4709398e9c62e7`. Existing transactional reservation and wildcard collision rules preserved; old Schema 8/9 definitions and migration engine retained without a route to or from 10.
- [State](../../internal/state/network_forward.go): reserve/read typed claims within the existing transaction. The old Port Forward API still uses a temporary in-process same-network projection; mixed or Unix claims cannot be interpreted as old TCP/UDP claims. P2–P6 replace this transitional projection and integrate native, security, lifecycle and operation intent. Doctor/maintenance observations use canonical fields. UNKNOWN provenance remains active in Schema 10.
- Go/Python installer identity is now `scoped-v2-schema10-endpoint-forward-v1`, schema 10; both refuse old active identities and routes. Historical route metadata is retained but not registered for the new baseline. Full installer behavior and CI historical retirement remain P5/P8 obligations.
- Source lab: L0-owned `pr276-s1-source-lab`, UUID `2b4bbe5f-4f3c-4b10-bb4d-680012cce070`, isolated checkout `/tmp/pr296-p1.gMrBeP/repo`, Go 1.26.10. No existing installed controller or ledger was upgraded.

### P1 verification

| Original Exec | Result |
| --- | --- |
| `58823ff42145a09c352911da3f707c14` | Exact fingerprint computed |
| `d5d88810872bd55902dc51a4c91933d7` | Endpoint matrix/invalid shapes, typed claim round trips, wildcard conflict, schema fingerprint, byte-preserving old-schema refusal at all four entrypoints, existing Forward atomic admission and schema drift tests PASS |
| `945e9c5b0e3f6c3657bde8b523d28553` | First complete state suite FAIL (exit 1): old Doctor SQL column and current recovery tests using historical fixtures; recorded and repaired |
| `826faf03f937efe53f9089fefa901c67` | All first-suite failing test families rerun PASS (36.462s state); control/native/install compile PASS; current closure/repair assertions retained on Schema 10 |
| `60a7610eedc7b9b7d252c56451b7d3ee` | Exact committed tree `d85abefb05990f43076fc5e4404e32f5b9979388` verified, diff check PASS |
| `cbcd364103e8bc30836ba084e0698737` | Go and Python current baseline identity and pre-baseline refusal PASS |

Initial implementation commit `bcb5afc720ff9a16788fd52567ad47684ae5c89e`; Doctor/recovery repair commit `e72f1322da315e88004e210506ba951a4ddfe13a`. Current test fixture changes remove duplicate pre-baseline variants while keeping positive and corrupt-history controls. No second complete state run claimed; historical installer tests/CI expectations remain to be inventoried in P5/P8, and full source/native acceptance is P9.

## P2 — native adapter

P2 complete at scoped source acceptance. Native device compilation and exact observation use the same canonical endpoint pair. No new public endpoint admission or installed candidate acceptance is claimed.

- [Native adapter](../../internal/native/forward.go): normalize the remaining flat TCP/UDP callers into one typed pair. A typed claim binds the full Forward ID to the reserved native device name; mixed old/new fields are invalid. Compile independent listen and connect addresses into the exact instance proxy map, fixed `bind=host`, implicit non-NAT (unchanged TCP/UDP configuration), and no caller-supplied native options. Unix pathname and abstract guest targets are supported by compilation; a managed Host Unix listener has provisional mode 0660.
- [Policy](../../internal/native/forward_policy.go): external exposure acknowledgement and trusted Host IP policy apply to the **listen** endpoint, irrespective of the connect protocol. Both create and delete of a Host Unix listener remain refused before native dispatch until P3 binds trusted ownership, path and collision checks. No Unix listener mutation is enabled in this phase.
- Mutation retains exact owned Box and Restricted Project checks, conditional ETag and original operation/postread contracts. Check both local and expanded device maps before updating: refuse inherited-only occupied names, missing effective devices, or local/expanded drift. Existing profile shadowing and filesystem identity/cleanup require P3/P5 checks; metadata equality is not reachability proof.
- Control claim-based observations/deletion, Doctor and offline maintenance now construct the typed Native spec directly from canonical ledger fields. The old Port Forward admission adapter and old recovery intent remain temporary; P4/P6 replace them. No additional daemon or raw native API.
- [Adapter tests](../../internal/native/endpoint_forward_test.go): all seven native-supported protocol pairs (including both forms of guest Unix target), two refused protocol directions, exact map equality, IPv6 formatting, old TCP/UDP parity, full ID binding, acknowledgement/policy, arbitrary Host path refusal, provisional Unix mutation refusal, local and expanded device mismatch and extra native options.

### P2 verification

Source lab: L0-owned `pr276-s1-source-lab` UUID `2b4bbe5f-4f3c-4b10-bb4d-680012cce070`, independent checkout `/tmp/pr296-p2.BtDCUy/repo`, exact starting commit `1cea4da2f5fea8e419b136de1130c2e96f3f7220`, Go 1.26.10.

| Original Exec | Result |
| --- | --- |
| `985ba860044b801fb3432b29ffbc6345` | Exact starting source and compiler checked |
| `6e59990d287bacf9fbdba44f9d1af8a5` | Targeted endpoint/native matrix and previous TCP/UDP policy tests PASS; control/diagnostic/install/recovery compile PASS |
| `9a7ff06640dece93b18e53f4234274f0` | Full native and endpoint source packages PASS (3.167s/0.005s); selected control/diagnostic/recovery Forward/DependentDelete/Observation/Doctor tests PASS; diff check PASS; code tree `84d42ccf4135271a1a997d274e840ad4b78b5699` independently matched remote Git tree before documentation addition |

Native runtime and installed-candidate tests gated by disposable runner prerequisites are not counted as PASS. P0 primitive evidence is not a substitute for P7.

### Known prior-head CI failures (retained work, not P2 acceptance)

Inspected the completed P1-head runs and representative failing original job logs. The PR is not merge-ready; do not retire current-version safety assertions along with historical lanes.

- [Required quality gate 49425094957](https://github.com/vanishs/boxweave/actions/runs/49425094957): [Python job 152135254782](https://github.com/vanishs/boxweave/actions/runs/49425094957/job/152135254782) fails historical demo source anchors, installer review expectations, Doctor witness/CLI fixtures and receipt tests. [amd64 Go job 152135488352](https://github.com/vanishs/boxweave/actions/runs/49425094957/job/152135488352) fails historical migration/downgrade/layout expectations and UNKNOWN tests with historical fixtures (`no such column: f.listen_type`); arm64 job 152135488215 also failed full regression. P4 must retain/port current UNKNOWN witness tests; P5/P8 must distinguish current installer/refusal/CLI invariants from obsolete compatibility tests.
- [Schema workflow 49425094897](https://github.com/vanishs/boxweave/actions/runs/49425094897), job 152135405197: candidate build-info mismatch in historical fresh-v9 lane. P8 must fix current build-info consumers and replace pre-baseline lanes.
- [Forward install 49425094752](https://github.com/vanishs/boxweave/actions/runs/49425094752), fresh job 152135509651: candidate staged/active manifest and Doctor reported Schema 10, but uninstall refused with `unrecognized controller database schema`. This is a current fresh lifecycle regression, not a historical-only gate; P5 must fix it and P7 verify it. Both historical policy rows succeeded; no claim of current candidate installed acceptance.
- [S2 native 49425094713](https://github.com/vanishs/boxweave/actions/runs/49425094713): representative jobs 152135794723 and 152135423430 failed preflight because `test_pr191_s2_witness_map.py` expects a literal numeric `const SchemaVersion` declaration. This is a current invariant; update the version witness in P8 rather than bypass it. Other failing jobs remain to be classified from their own logs.

## P3 — managed Unix endpoint security and admission primitives

P3 source implementation and scoped verification complete. Public typed admission and durable operation binding remain P4/P6 work. Do not treat a valid pathname or a matching device map as proof of an original listener.

- [Managed namespace](../../internal/hostlayout/endpoint_linux.go): fixed `/var/lib/boxweave/endpoints`, beneath the root-owned Layout v2 root. Fresh Stage creates a new, non-adoptable directory with mode 0700, owned by the dedicated `boxweave` service UID/GID resolved locally. Only that service identity and trusted Host root have traversal/write authority; sharing the Incus group is insufficient. The native proxy explicitly uses the same UID/GID and 0660 for its socket. No API-provided owner, permissions, directory or Host Unix path. Operator root can access this local path; arbitrary local users cannot. Same-UID processes and Host root are within the trusted boundary.
- No-follow, no-magic-link, no-cross-mount fd-relative observation of the fixed directory and leaf; root ancestors must be trusted. Reject absent/untrusted directory, wrong owner/mode, symlink, mount, unexpected leaf type, hardlinked socket or changed leaf identity. Capture directory and socket device/inode/ctime as observation data. Reject **all** occupied listener pathnames on creation, including a structurally valid but stale socket. No unlink on refusal. No socket connection is used merely to inspect it.
- [Native admission](../../internal/native/forward.go): guarded Host Unix create checks current service identity, dedicated namespace and pathname absence; checks the scoped current-instance inventory for another local/expanded proxy listening on the same pathname, even if stopped; repeats pathname absence and directory identity immediately before the existing ETag update. This depends on the existing trusted root/controller and same-layer SQLite serialization, not a cross-daemon atomic filesystem reservation. IP listeners retain the existing external acknowledgement and exact Host policy, including mixed-protocol targets.
- [Endpoint resolution](../../internal/endpoint/endpoint.go): a Unix listen request contains only its type; the server resolves the original Forward ID to its fixed pathname. Bounded canonical listener keys are derived from the resolved endpoint (Unix key uses the full ID, IP keys preserve the previous encoding). Reject active native-device prefix collisions within the same Box/incarnation in the transaction. The old delete path uses the canonical key. New typed public admission is still not wired.
- [Filesystem postread](../../internal/native/forward.go) exposes a read-only exact socket observation for P4 to bind to the original operation. Host Unix deletion is deliberately refused before dispatch until durable original identity/terminal proof is wired. No stale socket is adopted or removed by P3. Stopped/restarted socket inode changes, exact scoped cleanup, service writable namespace (including any systemd self-bind verification), Stage interruption recovery and uninstall inventory belong to P4/P5; P7 must exercise the installed candidate. The P3 guard refuses all endpoint-directory/leaf mount crossings at present.
- No changes to reverse proxy policy, guest isolation or Host Shares. No native or public UDS operation was run against an installed production controller in this phase.

### P3 verification

Source lab: L0-owned `pr276-s1-source-lab`, UUID `2b4bbe5f-4f3c-4b10-bb4d-680012cce070`, isolated checkout `/tmp/pr296-p3.P5DriN/repo`, Go 1.26.10, exact starting head `a93e587970f01a84ef51dea21607dd6fe25b4bce`.

| Original Exec | Result |
| --- | --- |
| `722af59c531f0e27dacb0d7f43338251` | Exact source and compiler identity |
| `0bc7b00e095b4a8f2ca1839e6bf121a6` | Initial unused Go import caused Native compile failure; corrected |
| `67ea0ce9e9d82c368c7f3359e11018ee` | Real isolated filesystem tests PASS (including actual bind mount refusal, no skip); Native/Endpoint packages PASS; State typed-matrix fixture reused the same 16-character device prefix and correctly hit new collision protection; fixture corrected and explicit collision negative added |
| `1efd74da0cde74c7acc61d6e90bc75c6` | Full Hostlayout/Endpoint/Native packages PASS; focused State/Control/Install/Diagnostic regressions PASS; Recovery compiled (no matching tests); diff check PASS; code tree `9795d5569056998217f33f1a61a00a651badc7a1` matched remote Git tree |

Negative controls cover ordinary file preservation, dangling symlink, existing live/stale socket, wrong mode, untrusted parent, directory symlink, real bind mount, malformed ID, caller-defined Host Unix path, same-prefix active claim conflict, inherited/foreign same-path proxy and external exposure. No full installed-candidate or all-package CI PASS is asserted.

### P2-head CI follow-up

The P2-head required gate [49427574725](https://github.com/vanishs/boxweave/actions/runs/49427574725), schema lane [49427574720](https://github.com/vanishs/boxweave/actions/runs/49427574720), native lane [49427574768](https://github.com/vanishs/boxweave/actions/runs/49427574768) and Forward policy lane [49427574740](https://github.com/vanishs/boxweave/actions/runs/49427574740) remained failing. Representative original job logs 152143885726, 152144048413, 152144027155, 152144039203 and 152143991731 reproduce the already recorded Python/Go historical-fixture and current witness/UNKNOWN issues, candidate build-info mismatch, and current uninstall refusal `unrecognized controller database schema`. They remain P4/P5/P8 obligations; not retired or counted as PASS. All existing CI gates remain unchanged.

## P4 — original-bound endpoint operations and recovery

P4 complete at scoped source acceptance. The public typed tool surface remains P6; installed lifecycle and native acceptance remain P5/P7.

- [Typed admission and evidence](../../internal/state/endpoint_operation.go) serializes an immutable independent listen/connect request before allocation, derives the managed Unix pathname from the admitted original ID, and inserts the resolved listener resource key in the same SQLite transaction. Replay uses the stable request and preallocation keys, never allocates another listener. Exact owned Box name, UUID/incarnation, listener keys, operation lineage and exposure acknowledgement are checked. The old in-process TCP/UDP admission adapter remains for P6.
- [Schema 10](../../internal/state/schema_endpoint_v10.go) now includes four private observations in the canonical claim: before create, created socket, before delete, and deleted/absent. The unreleased clean baseline remains 10; the current exact fingerprint is `f86dccd3c4f7ff08dba6844e3ac533950a882416313604c36bb05d762053c770`. Earlier P1 fingerprint is historical development evidence, not an accepted migration route.
- [Shared control execution](../../internal/control/endpoint_forward_operation.go) binds the pre-dispatch observation to the original while DISPATCHING. The [native adapter](../../internal/native/forward.go) refuses Unix mutations through the old evidence-free entrypoint and rechecks the recorded pathname state/directory/inode before the ETag update. Delete requires the original successful create and exact recorded socket, and rejects competing scoped proxies. No new public admission yet.
- [Terminal and recovery settlement](../../internal/state/network_forward.go), [canonical recovery](../../internal/state/network_recovery.go) and [read-only observer](../../internal/recovery/service.go) require the original native receipt, exact device poststate, and the appropriate socket observation. For Unix create the original recorded absence and verified new socket must share the directory identity; for Unix delete the original socket identity must match pre-dispatch and the pathname must be absent after terminal success. Changed or missing evidence, stale socket, and missing native acknowledgement remain unresolved. Claim/operation/event and terminal observation commit together. Existing no-effect settlement and no-blind-replay behavior retained. UNKNOWN recovery never mutates the listener.
- [Offline history](../../internal/state/network_scoped_retired_forward.go), [maintenance](../../internal/state/maintenance_observe.go), [Doctor ledger](../../internal/state/diagnostic_ledger.go) and [linked child deletion](../../internal/state/delete_dependencies.go) consume canonical endpoint identity and recorded evidence. Successful retired Unix history without the required observations is refused. The current UNKNOWN system/CLI/developer provenance, closure integrity and replay tests now exercise schema 10, with old-schema refusal preserved. Historical migration definitions are retained.
- Deliberate boundary: P4 does not remove a pathname or renew a recorded inode after stop/start. Incus can leave a stale pathname even after a successful native delete; P4 conservatively retains UNKNOWN instead of declaring a completed deletion. P5 must implement scoped, identity-bound cleanup/lifecycle and reconcile the service namespace/install/uninstall contract. P6 exposes the typed request and receipt/list. P7 must prove the actual installed candidate, not infer live native success from source fixture evidence.

### P4 verification

Source lab: L0-owned `pr276-s1-source-lab`, UUID `2b4bbe5f-4f3c-4b10-bb4d-680012cce070`, isolated checkout `/tmp/pr296-p4.FsBEPE/repo`, exact starting head `74f36485367d9bc984118800e871a2c8d0036537`, Go 1.26.10.

| Original Exec | Result |
| --- | --- |
| `15e79f8f6a044f8459f22bfc78100192` | Exact starting source and compiler identity |
| `2eadb7b79c82ba8ebc438b5015ecd660` | Initial unused Go import compile failure; corrected |
| `a6d2427f667560e750939b85e7b0cf2f` | Exact new schema fingerprint computed |
| `efe61c8bd4d64d6f677b600eaa94f1a0` | Focused existing state/recovery/control/install/diagnostic tests PASS, including current UNKNOWN regression |
| `cad461fc17c17e6305f7967b6b37c298` | Evidence-bound native and shared control integration; targeted regressions PASS |
| `06c9dc97c95141bd812c49744ff78052` | New endpoint original/replay, mixed network recovery, inode/receipt/atomicity, missing evidence, stale socket and offline history tests plus focused existing regressions PASS |
| `36fb82945137d0008866d438d3a6c3b9` | Complete state (267.929s), native, endpoint, hostlayout, recovery, diagnostic and control packages PASS; diff checks PASS; local tree `cb91733c3830ba3aeabdf9818217d72f6314f3bf` matches exact committed source tree |

Implementation commit `b9b3a743d5059a605c68bba2596f334ce5176d21`. The filesystem observations in state tests are controlled test fixtures, not live native socket evidence; full install package and native installed candidate are not signed off. Prior P3-head quality gate [49428769887](https://github.com/vanishs/boxweave/actions/runs/49428769887) failed on old UNKNOWN fixture families and historical installer expectations (amd64 job 152148211081); the former now pass in the full current state suite. Uninstall schema recognition, witness anchors, historical install/schema/native CI lanes and remaining current installer expectations are still P5/P8 obligations. No CI gates have been disabled.

## P5 — lifecycle, managed pathname retirement, installation and Doctor

P5 normal lifecycle and installation source implementation complete at scoped source verification; installed behavior remains P7. Preserve the existing Forward dependency contract rather than introduce automatic proxy recreation or inode adoption.

- [Cleanup](../../internal/hostlayout/endpoint_cleanup_linux.go), [original verification](../../internal/control/endpoint_forward_operation.go) and [Native](../../internal/native/forward.go): after the original native delete has succeeded and both device views are absent, the live VERIFYING original may complete its local residual Unix pathname cleanup. The ledger verifies original operation/receipt and exact pre-delete socket identity. Recheck scoped competing native listeners, directory/leaf identity, no matching kernel Unix socket and nonblocking ECONNREFUSED; unlink only the exact stale socket through the pinned directory FD, sync directory, then independently verify absence before atomic terminal settlement. No blanket unlink, arbitrary path, new native dispatch or replay. Live/replaced/foreign/unverified entries retain their existing protection.
- [Lifecycle](../../internal/state/endpoint_operation_test.go): keep ordinary stop/start/restart/update/rebuild/snapshot-restore dependency refusal until the Forward is revoked. The linked delete child uses the same cleanup continuation as explicit delete. An out-of-band stopped Unix proxy is no longer reported verified just because its stale inode matches. Out-of-band replacement/restart is drift, not permission to refresh a recorded inode. [Archive and image guards](../../internal/native/archive_children.go) reject proxy configuration in either local or expanded devices for root archive, image publication/clone source and rebuild preflight; portable import uses the existing root-only conversion rather than adopting Host endpoint metadata.
- [Doctor](../../internal/diagnostic/native.go), [Box/Forward observation](../../internal/control/forward_tools.go) and [maintenance](../../internal/install/maintenance_observe.go) compare the exact native proxy and recorded Unix socket identity for confirmed claims. Observation remains a bounded point-in-time identity check, not guest-service reachability. The existing TCP/UDP policy remains unchanged.
- [Install unit](../../internal/install/local.go) retains ProtectSystem=strict and adds only the fixed managed endpoint directory to ReadWritePaths. [Mount guard](../../internal/hostlayout/endpoint_mount_linux.go) permits the exact service-local canonical self-bind on the parent filesystem; no alternate mount source or leaf crossing. Root inspection remains strict. Fresh manifest must identify the current unit and directory; [Stage recovery](../../internal/install/stage_recovery.go) binds empty namespace identity to original fresh intent and refuses unexpected contents, with an explicit missing-directory step before state publication. No existing install or directory is adopted.
- [Uninstall](../../scripts/uninstall_core.py) recognizes Schema 10, requires matching current manifest, includes typed claims and all four private observations in the read-only SQLite witness, retains UNKNOWN evidence, and binds an exact empty managed namespace to the retirement plan. It rechecks after archive and removes only the empty reviewed directory; any foreign/mounted/nonempty directory refuses retirement. The namespace is independent from Host Shares and artifact delivery. Historical parsing helpers remain available for retained evidence, not a new installation migration route.
- Deliberate limitation: cleanup is authorized only in the live VERIFYING worker after independent native success. If the process dies before cleanup, the existing UNKNOWN recovery remains read-only: no automatic unlink on an UNKNOWN original, even if its stale pathname remains. The installed interruption case must be classified in P7; a separate reviewed continuation may be needed if the normal operation cannot complete. Out-of-band restart/inode replacement likewise remains protected rather than automatically adopted. The default product path is revoke then recycle; no automatic UDS renewal has been added. The current installer/uninstaller, systemd self-bind, actual native terminal receipt retention and residual cleanup on Incus are not yet installed-candidate proof.

### P5 verification

Source lab: L0-owned `pr276-s1-source-lab`, UUID `2b4bbe5f-4f3c-4b10-bb4d-680012cce070`, independent checkout `/tmp/pr296-p5.zVDamf/repo`, starting commit `69141dafe0a57530676fe177d318e8f36b9cdf95`, Go 1.26.10.

| Original Exec | Result |
| --- | --- |
| `51d87593b94494c6f79439d5270fd9e7` | Exact source/compiler and current uninstall failure inventory |
| `2017c961ac67f77d760863a6fe45ecb2` | Initial core source checks passed Hostlayout/Native/Control/State; install selection failed five already-known historical layout/schema upgrade receipt tests; no current failure concealed |
| `90c654d1f0ab2c618c02a9ace8274d8b` | Scoped Go regressions and four Python schema/retirement tests PASS; real isolated filesystem live socket refusal, replaced inode refusal, exact stale unlink, foreign preservation, mount-shape tests and cold ledger byte preservation |
| `fead790d8693945e8011febd5dd72e03` | Expanded endpoint/UNKNOWN/dependent delete/Stage/manifest/lifecycle focused source regression PASS |
| `36a1239be063210f6ae897a70662d4a0` | Complete Hostlayout, Native, Control, Diagnostic, Recovery packages PASS; full Python uninstaller suite 89 tests PASS; diff checks PASS; tested tree `bbc5e201ab90291b23573e6aa53b366deff2be1b` matches remote commit exactly |

Implementation commit `ce4b3c1d877a66c228c12dcea5d0b8f855386c6d`, 24 files. No second full state run after P4, no all-package install regression claim, no new installed candidate, no CI gate retirement in this phase. Previous historical upgrade/receipt test failures remain P8 work; the current Schema 10 uninstaller regression is fixed at source level, with real fresh installation and retirement required in P7.

## P6 — canonical MCP and client contract

P6 complete at scoped source and wire acceptance. Implementation commit `d7738adbe559e4e5db71e4872cdf4cfb0b666eff`; exact tested tree `2f3e878b73a0bfd09668e7aa928116ab5e155383` independently matches the remote Git tree.

- Replace all three public `port_forward_*` tools with `endpoint_forward_create/list/delete` (no compatibility aliases). Keep 37 tools. Closed nested `endpoints.listen/connect` schemas advertise seven supported pairs; Unix Host listen accepts only its type. The operation and recovery action names are canonical across the active ledger, CLI, drain and uninstall clients. Schema 10 fingerprint is unchanged. Historical release probes remain for P8 classification.
- Successful create receipts expose the original `forward_id` and resolved endpoints. Pending or uncertain operations do not expose a created-resource result. List exposes typed endpoints and current identity checks, not connectivity. State admission and read projections no longer use flat port fields. The internal native flat test/policy adapter remains; the public and recovery paths use canonical typed specs.
- Update current SDK/CLI fixtures, MCP coverage registry, scenario, generated catalog and schema, and usage examples. The seven-pair wire test uses a real SDK transport and SQLite with seeded native evidence; it is not real Incus dispatch, listener or FD acceptance.

| Original Exec | Source evidence |
| --- | --- |
| `f74392c6cccbcefd9360416a6133f006` | Focused control/state/recovery/native/CLI regression PASS |
| `3358cbd0a066715a26de705de4c8f8fc` | SDK seven-pair wire test PASS; subsequent make invocation unavailable (overall Exec 127) |
| `c7a4d33e32aaf7c93ab9ed8e4a76e995` | Direct catalog generation/check PASS, 37 tools; six Go packages PASS; 141 Python tests PASS |
| `41ca9a83f2a4f5bd57da016858e95d5b` | Diff check PASS; tested tree recorded |

P7 must prove actual installed native dispatch, all advertised pairs and FD transfer, lifecycle/cleanup and UNKNOWN behavior. No new full state run, all-package regression or installed-candidate claim. Historical compatibility gates are P8 work.

## P7 — nested fixture startup failure and recovery gap

The operator's BOB fixture Create `97fc6271db7d008c072513c3ceac378c`
recorded `VERIFY_CREATE_START_TERMINAL_FAILURE` after native Create ACK
`1227c6ac-5f36-4166-b08d-6daf6d37ad77`. The exact L3 native instance
`pr296-p7-l3` is Stopped; the LXC log reports a denied AppArmor transition
and a device BPF permission error. The three Root lifecycle files for the
same original, Project and UUID are present with root ownership, mode 0600
and single links (L1 Exec `7b8f25c49ccb0800bdecd8dc135a2b34`). This proves
record presence, not that the complete current native postcondition holds.
The original requested Start and the original Root records agree.
Authenticated inspect blocks with SCOPED_LIFECYCLE_ROOT_PROOF_REQUIRED;
CLI normal review and pre-lifecycle discard also block. The original is
UNKNOWN with five claims retained. No manual adoption, ledger mutation,
guard removal or native replay is justified.

BOB now separates stopped Create, Start and readiness into distinct durable
originals. It retains historical Create receipts on non-PASS, with no live
handoff until all stages and identity checks pass. This prevents this
particular compound Create/Start failure in future BOB runs; it does not
retroactively settle the existing original or change the product's
compound Create contract or the hosted CI fixture shape.

The product recovery implementation distinguishes fully verified
Create ownership from the requested Start's failure. An eligible recovery
must bind exact original, actor/Project, completed immutable Root journal,
native UUID/incarnation, original intent and stable stopped poststate,
independent native quiescence, ACL/Guard, Shares, address history and
collision-free inventory. An original requested-running Create cannot be
reported SUCCEEDED while stopped. The existing explicit MCP reconcile route now has a distinct
`SCOPED_CREATE_START_FAILED_NO_REPLAY` reason, only for a plain Create with
the original real terminal Start failure incident and the fully verified
Root/native stopped residue. It commits a FAILED original (not SUCCEEDED),
owned UUID, exact ACL and address fences, linked recovery receipt and audit
atomically. Consumers distinguish proved ownership from successful Start:
native inventory, lifecycle pin, Delete, Shares, diagnostics and retired
history require the failed-start lineage and do not accept FAILED alone.
Ordinary successful Create and the preboot lease exception are unchanged.
Automatic reconcile does not settle the failed-start branch. Clone/import
and arbitrary UNKNOWN remain outside this branch; existing original and
caller credential checks remain. The pre-lifecycle discard route is
unchanged. No synthetic proof, state edit or security policy relaxation is
used to recover the installed L3. Source tests and installed proof remain
separate; mixed-revision double-hop FD evidence is recorded below.

## P7 — installed acceptance evidence

The P7 laboratory has actual installed evidence. The outer L1 test
controller is `51db23ee24a424b6bbc6655c82d28430dbef8740`; the fresh
independent restricted L2 is `bfb94b589d4d7d0df382aa5854dfa6d84a65b4bf`,
Schema 10 / Incus 7.7. Forward-specific source paths are unchanged
between these builds (comparison `c25771982a33742d91a7f0a999049488`);
shared lifecycle/recovery paths changed. Mixed-revision results are not
identical-build acceptance.

| Scope | Actual evidence |
| --- | --- |
| Single-hop seven advertised pairs, eight payloads, Unix pathname/abstract FD, TCP/UDP regression, permissions and idempotency | [Single-hop witness](https://github.com/vanishs/boxweave/pull/296#issuecomment-7720539954), prior L1 build PASS |
| Normal revoke, lifecycle isolation, snapshot/clone/rebuild/backup/import, approved bridge payload, fresh Schema 10 retirement | [Lifecycle witness](https://github.com/vanishs/boxweave/pull/296#issuecomment-7720954105), prior build PASS |
| Fresh recovery candidate install and independent restricted nested lab | [Install witness](https://github.com/vanishs/boxweave/pull/296#issuecomment-7722258750), current L2 build PASS |
| Actual bidirectional two-hop SCM_RIGHTS and exact memfd contents, pathname and abstract | [Payload witness](https://github.com/vanishs/boxweave/pull/296#issuecomment-7722523116), mixed-revision PASS |
| Confirmed-forward process SIGKILL/restart, unchanged socket identity and full-chain payload; conflict/foreign-layer refusal; actual ACK-before-cleanup crash and UNKNOWN protection; inode drift refusal; normal outer revoke | [Fault witness](https://github.com/vanishs/boxweave/pull/296#issuecomment-7722814653), protection PASS, not automatic repair. |
| Current L2 preserved state | `a1c305671c4aff3ae756a44875d30091` exit 0: exact build bfb94b5, L3 Running, test service active, both inner sockets unchanged (592514/592518), mode 0660 UID1001 GID990, Doctor ready / HEALTHY_OBSERVED, two confirmed and verified forwards, zero unresolved and unsettled. |

The intentionally interrupted Delete on L1 remains UNKNOWN after native
receipt expiry and retains its exact stale Unix pathname. Out-of-band
native restart produced an inode replacement which remains unverified.
Both behaviors are the specified P5 fail-closed limitation; neither is
a successful repair. Do not force unlink, adopt, replay or blanket-unlock.
The earlier failed-start L3 remains protected with an inactive original
credential. The new failed-start recovery now has both source transaction tests and
live settled-original evidence on the independent current L2 below.

P7 exit witnesses (installed binary bfb94b5, exact SHA256
`1432d22e96848e86dc3554fa74783d38a1bf01049571a0fd3d12a27214d221b6`):

| Scope | Actual evidence |
| --- | --- |
| Current candidate protocol matrix and inner revocation | [Operator run and independent postflight](https://github.com/vanishs/boxweave/pull/296#issuecomment-7723448831): BOB tool revision 5156ca8, 33.74 seconds, 8/8 actual payloads, both Unix FD directions, UDP datagram boundaries, 10/10 prior and new forwards revoked; independent Exec `f6036b6af949e0df8a3cc1593d85bc89` exit 0, no proxy devices or managed path residue. |
| Real compound Create terminal Start failure | [Original and inspection](https://github.com/vanishs/boxweave/pull/296#issuecomment-7723600485): original `f1e92e0a9c9d1832dfff259fdc6cf3ca`, native ACK `fa2a58ca-d3d1-4096-8392-14c9fb195fcd`, SYSTEM nonsynthetic UNKNOWN, SAFE_RECOVER / SCOPED_CREATE_START_FAILED_NO_REPLAY, exact stopped UUID `ad9966ad-de02-46a2-ac5a-09f798dcd5fd`. |
| Live recovery and ordinary owned-residue Delete | [Final recovery and independent postflight](https://github.com/vanishs/boxweave/pull/296#issuecomment-7723701915): reconcile `222769e3180557337f7cfb98c8cbf7c8` SUCCEEDED/SETTLED without native replay; original FAILED/SCOPED_CREATE_START_FAILED_OWNED_STOPPED and original ACK retained; ordinary Delete `48d4716fcd9777bd7aa1086ea3873458` SUCCEEDED. Independent read-only ledger and native inspection `0ce4ab9b069ab35beea9810c56dcf1e3` exit 0. |
| Final current L2 state | Doctor HEALTHY_OBSERVED, owned/native 1/1 (existing L3 retained), unowned/native orphan bindings/fences/unsettled/confirmed forwards/unresolved forwards all zero, retired identity 1 by design. |

The operator used an independently authorized local L2 client; the
agent performed independent postflight via the outer owned Box.
The reusable BOB matrix and explicit verified prior-forward revocation
are installed-acceptance proven. The compound Create recovery witness
was operator-run, not a claim of automated fault injection. Historical
L1 fault samples and the earlier inactive-credential original remain
protected. No identical-revision nested-chain proof, quota, complete CI,
or automatic repair of those retained incidents is claimed. P7 complete
within its scoped acceptance; P8 historical CI consolidation and P9
final review remain separate.

## Implementation and acceptance

| Stage | Work | Exit evidence |
| --- | --- | --- |
| P1 | Canonical typed listen/connect Endpoint model and fresh schema baseline | Exact schema fingerprint; per-endpoint constraints; preserve future migration framework; old schema refused without writes |
| P2 | Native adapter | Compile exact instance-owned non-NAT proxy spec, immutable bind=host, verify local and expanded native devices, unchanged TCP/UDP defaults |
| P3 | Security/admission | Host managed pathname and collision identity, safe guest path, permissions, explicit external IP exposure, bounded resource keys, no arbitrary Host targets; reject stale/foreign files and inherited devices |
| P4 | Operation and recovery | Durable canonical intent, idempotency, pending/confirmed/revoked/UNKNOWN, original native evidence, no blind replay; historical and offline audit agree with new baseline |
| P5 | Lifecycle and installation | Box stop/start/restart/delete dependencies, clone/import/snapshot/rebuild non-inheritance, Doctor and uninstall, current layout/Host Shares separation; no old-state adoption |
| P6 | MCP/client contract | Candidate endpoint_forward_create/list/delete replace port_forward_* for the fresh baseline; update schemas, generated catalog, SDK/client acceptance and examples; final names and endpoint fields review |
| P7 | Real acceptance | Exact candidate in independent Incus restricted Project and nested BW, every advertised combination, FD transfer, conflicts, restart, crash, UNKNOWN, ownership, negative tests, old TCP/UDP regression |
| P8 | CI and baseline consolidation | Inventory all source/native/release compatibility assertions, retire only pre-baseline lanes, preserve historical tests, update docs/Skills/BDH and current acceptance; measure actual job/runtime savings |
| P9 | Review and CI | Source, native and installed evidence, current required quality gate, architecture and release-preparation checks; no PASS from skipped history |

## CI inventory and retirement method

The current required status remains `quality-gate`. The following inventory describes the original targets before P8:

| Location | Current evidence | Planned treatment |
| --- | --- | --- |
| [schema installed workflow](../../.github/workflows/v1-schema-evolution-installed.yml) | automatic PR `fresh-v9` installed proof, timeout 55 min | separate pre-baseline upgrade/downgrade portions from fresh current-schema and preservation assertions; retain former as historical/manual and move current invariants to baseline checks |
| [Forward installed workflow](../../.github/workflows/v1-forward-install-policy.yml) | automatic PR matrix `fresh, legacy-unset, legacy-exact`, timeout 25 min per job | keep fresh policy and native regressions, retire legacy release rows; keep script modes/fixtures for reproduction |
| [Forward installed script](../../scripts/forward_install_policy_ci.sh) | historical compression/interception v1.2.0/v1.3.0 and legacy refusal cases plus current fresh policy | retain historical code; replace current endpoint assumptions and preserve fresh security refusals |
| [Makefile](../../Makefile) and source Python/Go tests | aggregate test discovery, schema migrations and installer compatibility | inspect each case; use explicit historical opt-in or build tags only for old-version-only fixtures, not blanket skips of current schema/refusal or recovery assertions |
| [Quality policy](../process/QUALITY_GATES.md) and release workflows | source/native/distribution/release evidence and exact-head checks | update compatibility scope without weakening required status, exact-head evidence or release publication gates |

Historical tests must be clearly NOT_RUN, never counted as PASS. Preserve a reproducible starting commit and explicit instructions for running old tests against the compatible historical checkout; a manual trigger against incompatible new code is not itself a valid historical test. After the new baseline ships, add real compatibility lanes for supported newer pairs as releases appear. Compare actual before/after runner minutes and elapsed time rather than using job timeout sums.

## Evidence log

- P0 COMPLETE: native findings and caveats retained above.
- P1 COMPLETE at scoped source acceptance: typed endpoints, fresh Schema 10, baseline identity and affected regressions.
- P2 COMPLETE at scoped source acceptance: canonical native adapter and exact device guards.
- P3 COMPLETE at scoped source acceptance: managed private namespace, typed request/key resolution, guarded native create and collision refusal.
- P4 COMPLETE at scoped source acceptance: canonical admission, evidence-bound dispatch, atomic settlement, read-only UNKNOWN recovery and audit. Full relevant source packages PASS.
- P5 COMPLETE for normal lifecycle at scoped source acceptance: exact stale cleanup, lifecycle guards, canonical unit/Stage, Schema 10 uninstall and Doctor. Crash-before-cleanup and out-of-band inode drift retain protection, not auto-adoption; installed P7 must verify and classify. P6 completed at scoped source acceptance; P7 installed fault behavior verified.

- P6 COMPLETE at scoped source/wire acceptance: canonical tools/actions, typed receipts/list, generated catalog and current client fixtures. Actual native and installed acceptance recorded in P7.

- P7 COMPLETE at scoped installed acceptance: exact recovery-candidate matrix and normal inner revocation, mixed-revision two-hop FD, actual process interruption and drift protection, real failed-Start UNKNOWN inspection/reconcile and ordinary owned-residue Delete. P8/P9 pending; retained fault limitations above remain explicit.


## P8 implementation record

Owner decision: the first published Schema 10 / Layout v2 endpoint-forward
release is the clean compatibility baseline; earlier releases are outside
its supported upgrade/downgrade matrix. Retain historical code, schema
definitions and fixtures. For historical reproduction, use an isolated
checkout of the pre-PR base
`733664ed1a348bd0d312116bf7af608bcdab875b` and the exact historical
release inputs named by its workflows. Do not run those positive legacy
fixtures against Schema 10 and interpret a skip as success.

- Forward installed PR matrix: fresh only (three jobs to one).
- Schema installed proof: fresh-v10; preserve same-schema upgrade,
  interruption, original/native identity and SQLite preservation checks.
- Explicitly skip pre-baseline-only Python/Go positive compatibility
  fixtures; retain current-schema and incompatible-state refusals.
- N2 PR matrix: distinct candidate B only for scoped-retirement; the other
  32 of 33 lanes use candidate A for existing refusal checks. Controlled
  release lanes retain their original distinct candidates and requirements.
- Update current candidate identity, native evidence marker, SDK catalog
  and BOB lab checks to Schema 10 and the canonical endpoint tools.
- Required quality, dual-architecture, native and publication gates are
  not removed. Skipped history is NOT_RUN.

Baseline observations at original PR head
`0107477e3f9106968f34b96262baf587dae6942b`: Forward run 49464694098
fresh 5.027 minutes, legacy-exact 1.483 minutes, legacy-unset 1.755 minutes
(first-to-last timestamp in each job log). Removed rows total about
3.24 log-span runner minutes for that cohort, not wall time or billed
minutes. Schema and N2 original runs failed before completing their
current native proof, so they are not valid full-duration comparisons.
The first completed exact-head cohort (`0f4154b9abf9820e58701e0b070195584eca461b`)
passed all four workflows: quality 49466986705, schema 49466986674,
Forward 49466986690 and native 49466986684 (all 37 jobs including 33 N2
lanes and the S2 crosswalk). Full local Python regression ran 1484 tests
(13 skipped) plus 9 OAuth wrapper tests. The Schema 10 normal drain and
offline retirement defects were corrected without relaxing original
claims, identity or native evidence constraints.

Complete GitHub Jobs API inventory (100/page, checked total_count,
executed non-skipped job intervals) compared with successful PR #293
head `518158d20c0184a59734c46e7c924b36faa6c384`:

| Workflow | Before / after run | Runner seconds | Execution window seconds |
| --- | --- | ---: | ---: |
| Quality | 49247451198 / 49466986705 | 941 → 983 | 582 → 574 |
| Schema | 49247451196 / 49466986674 | 131 → 125 | 134 → 128 |
| Forward | 49247451182 / 49466986690 | 516 → 361 | 334 → 364 |
| Native | 49247451217 / 49466986684 | 7585 → 7836 | 908 → 1054 |

Aggregate 9173 → 9305 seconds (+1.44%); execution windows exclude initial
queue and are not additive. Different revisions and runner conditions
are not a controlled benchmark. Forward cost decreased, but total
performance acceptance remained open. See the
[completed-cohort PR record](https://github.com/vanishs/boxweave/pull/296#issuecomment-7724436573).

### Native follow-up

The previous native cohort's two longest mapped jobs started 359s
(scoped, 487s execution) and 376s (scoped-s2-native, 641s execution)
after the first job began. The latter's independent historical P2/P4
advisory research stage consumed 79s; those results are not product
acceptance witnesses. Do not remove any product or current negative
assertion to improve the timing.

- Start these two mapped jobs directly after exact impact scope as
  `n2-critical`, with local N3/N4 builds. Other mapped and independent
  lanes may still use the optional verified same-run build. All 33 N2
  lanes and S25 remain independent disposable VMs; the final crosswalk
  requires successful critical, mapped and S25 groups plus each exact
  producer job/receipt. The reporting parser supports both historical
  two-group and current three-group committed routes.
- Ordinary PRs retain the original full common-suite route in 11 lanes
  (principal lifecycle, retirement, all three offline variants, three
  distinct storage modes, tagged UNKNOWN lab, SDK and auth races).
  Other 22 standard-configuration fault lanes execute their own native
  bootstrap, fresh installer/refusals, N3 guard, root/restricted Doctor,
  absent issue check, original stop/start and authenticated MCP/catalog
  preflight, followed by all lane-specific assertions. Only repeated
  H3A OAuth, H1A/H1B empty maintenance and H3B/H4B summary/capacity
  checks are omitted in those 22 lanes. The per-lane gate independently
  derives the route and requires real markers; NOT_RUN cannot satisfy
  full-common evidence. Controlled releases and manual development
  retain the original common fixture coverage.
- The P2/P4 historical advisory native research is explicitly NOT_RUN
  for ordinary PRs, preserved for manual development and release;
  P3 native research and all S2 product/foreign/ledger checks remain.
  Timings of common OAuth, maintenance and authenticated fixture
  stages are emitted separately. No actual hosted runtime improvement
  is claimed until the next complete cohort settles.

The early-start hypothesis targets elapsed time, while the common
fixture consolidation targets aggregate execution. Runner placement
is not guaranteed. P8 performance acceptance remains open pending
actual current-head timing and full correctness verification.

Future versions: declare exact supported post-baseline release pairs and
exercise both upgrade and reviewed downgrade before publication, including
fresh install, exact source/target identity, forward/reverse migration,
preservation of original receipts and native ownership, interrupted
transaction resume, and incompatible-state refusal. Same-schema synthetic
candidate tests are useful but not a substitute for released-pair
acceptance. No pre-baseline compatibility promise is reinstated.

### First critical-lane run: bounded capacity observation repair

On source `26b6ceda3e07ef3d0ebdd4ac00ef6deb0310cc11`, native run
[49470903441](https://github.com/vanishs/boxweave/actions/runs/49470903441),
critical scoped job
[152290795288](https://github.com/vanishs/boxweave/actions/runs/49470903441/job/152290795288)
failed after two successful native Box deletions and independent ACL
and empty-inventory checks. H4B's Doctor read lacked the
`address_capacity` member and the fixture raised KeyError. The
transcript did not capture Doctor's exact reason, so the underlying
observation failure is not proved. The product intentionally omits
capacity when the bounded native observation or ledger epoch recheck
cannot prove it. The same-head complete local Python suite ran 1487
tests (13 skipped) and 9 OAuth wrapper tests successfully; Schema and
Forward hosted workflows succeeded.

Repair the installed fixture only: at most five fresh read-only
host_status/Doctor pairs, one second between attempts, and only on
explicit UNVERIFIED capacity absence with the existing Doctor reason.
Preserve readiness, exact durable identity counts, capacity parity,
root policy and all arithmetic checks. No mutation replay, no retry
of contradictory observed data, and no success if uncertainty
persists. Emit sanitized observation state/reason on each uncertain
pair. Source-only positive/negative fixtures cover both independent
sources, persistent failure, malformed absence and mismatched counts.
Actual hosted correctness and performance remain open.

### P8 documentation, Skills and BDH closeout

At exact source `3afa6c9a4d4e00cbfd0e4313a29e8f965ee36599`, all four ordinary PR workflows reported success: [Quality](https://github.com/vanishs/boxweave/actions/runs/49471899389), [Schema](https://github.com/vanishs/boxweave/actions/runs/49471899404), [Forward](https://github.com/vanishs/boxweave/actions/runs/49471899409), and [Native](https://github.com/vanishs/boxweave/actions/runs/49471899387). The observed jobs include the fresh-v10 and fresh Forward fixtures, full quality, both architecture builds and both critical lanes. The connector exposed only the first 30 Native jobs and no job timestamps. Workflow success is observed; independent complete job/step inventory, crosswalk inspection and the final performance comparison remain open. Do not use timeout sums or estimate the missing runner intervals. The earlier failed H4B observation remains recorded above.

The baseline's release identity is deliberately not a guessed version: record the actual first published tag/source, Schema 10, Layout v2 and lineage `scoped-v2-schema10-endpoint-forward-v1` at release preparation/closeout. No release metadata is changed by this documentation work. Versioning, networking, quality policy and the CI developer guide now distinguish the reset from supported future paired maintenance. Historical test fixtures and evidence remain retained.

BDH bounded review (start `3afa6c9`): update existing canonical usage, diagnostics, MCP-development, dev-environment, verification and CI measurement guidance and the optional registry only where the new compatibility boundary, endpoint identity, current CI route or incomplete acquisition evidence makes the old guidance misleading. Reuse the existing endpoint matrix, native reporter and optional registry; no new helper, automatic dispatch, mandatory checkpoint, duplicated skill body or product/acceptance-oracle change. The observed connector pagination/timestamp gap is a client evidence limitation, not a defect in the existing reporter. Comparative benefit is unmeasured; no BDH performance improvement claimed. Current-head documentation checks and P9 remain separate from the successful preceding source cohort.

### P8 completed-cohort performance and evidence reconciliation

Complete attempt-1 Jobs API records for source `3afa6c9a4d4e00cbfd0e4313a29e8f965ee36599` were independently retrieved in the owned source lab (Exec `28169aba1a38399e59e4eb71654674d0`, guest exit 0). Verified exact run source, successful workflow conclusions, total_count and unique job IDs, completed success/skipped jobs and actual execution timestamps. This resolves the earlier connector coverage limitation. A skipped job is not counted as executed.

| Workflow | Run | Jobs total/executed | Runner seconds | Execution window seconds |
| --- | --- | ---: | ---: | ---: |
| Quality | 49471899389 | 17/9 | 981 | 589 |
| Schema | 49471899404 | 2/2 | 159 | 163 |
| Forward | 49471899409 | 2/2 | 336 | 339 |
| Native | 49471899387 | 37/37 | 7153 | 665 |

Total 8629 runner seconds, compared with the earlier completed P8 cohort's 9305 (-7.26%) and PR #293's 9173 (-5.93%). Native execution window is down from 1054 to 665 seconds (-36.91%) relative to the earlier P8 cohort and from 908 to 665 seconds (-26.76%) relative to PR #293. Native runner seconds fell from 7836 to 7153 (-8.72%). These are observed job intervals, not billed runner minutes, additive wall time or a controlled performance benchmark; no general runtime guarantee.

All 33 N2 lanes and S25 succeeded. Native final join job [152298807748](https://github.com/vanishs/boxweave/actions/runs/49471899387/job/152298807748) independently reported success for Require all mapped producer dependencies and Exact Scoped S2 evidence across original successful native jobs, plus negative evidence validation. The standalone native setup route skipped in this join is not counted as a second installed PASS. No historical or reduced-common omitted assertion is promoted to PASS. P8 performance and scoped implementation acceptance complete; P9 must still review and verify the final source.

## P9 — final review and MCP guidance consistency

Starting exact source `e86286dd4f5ef6dbe7c3ba72be54fac0ba35edfb`. Review the actual 37 registered descriptions, official initialize Instructions, generated catalog/schema, product behavior and clean compatibility boundary. Update seven descriptions (box_clone, box_delete, box_import, endpoint_forward_create/list, operation_get/recover) and the global Instructions; leave the other 30 tool descriptions unchanged. Clarify current Host-only endpoint publication, noninheritance, cleanup dependencies, original FAILED versus proved stopped ownership, and native identity versus application reachability. Preserve standalone mutation fallback for clients that ignore Instructions. No tool names, parameter constraints, output schemas, annotations or runtime behavior changed. Total tool-description characters 16312 to 16586; this is an accuracy review, not a token savings or client behavior claim. Generated documentation comes from authenticated source discovery, not hand-edited schema output.

The preceding P8 head's [Quality run 49475184086](https://github.com/vanishs/boxweave/actions/runs/49475184086), [job 152304919512](https://github.com/vanishs/boxweave/actions/runs/49475184086/job/152304919512), failed Complete offline Python regression on the standalone product Skill link (test_canonical_identity_and_portable_references). Fix the reference to use the matching-source documentation path as text, rather than a relative link escaping the portable package. Preserve the existing test and package policy. Schema and Forward workflows succeeded on that head; its Native workflow was in progress at review. No superseded or cancelled run counts as final acceptance.

Local evidence in owned PR296 source checkout: actual SDK discovery regenerated both catalog files (Exec `84c27f6976fab33837d1140bfaac2f82`, exit 0); recursive comparison excluding description fields equal for 37 tools, official handshake and generated catalog check, tracked format and full-PR whitespace checks passed (Exec `e61fd9f8c972428c97f42fbbfc3ec0e6`, exit 0). Product Skill portable package test 5/5 passed (Exec `afec0098f4b33d8a8e83dc163b2a30f2`). Full local offline Python suite 1491 tests (13 skipped) and all nine OAuth wrapper tests passed (Exec `34d71d30a44a1755bb1e0aab4f2b5cde`, guest exit 0). Initial make invocation was unavailable in this lab; the repository Python generator and equivalent direct test commands were used. Current baseline lineage in source matches policy; the old tool names were not found by the targeted active documentation/client search. The exact released version remains deliberately deferred until release preparation. Final current-head hosted checks and release/merge decisions remain separate; do not claim an identical-revision installed nested-chain witness or repair of the retained fault samples.
