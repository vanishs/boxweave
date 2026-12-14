# Endpoint Forward and fresh-install compatibility baseline

Status: active proposal/implementation plan for the topic PR; no runtime or native acceptance claimed yet.
Starting v1 commit: `733664ed1a348bd0d312116bf7af608bcdab875b`.

## Owner decisions and scope

- Generalize the existing instance-owned Port Forward into Endpoint Forward. Expose owned Box services to the current layer's Host only (`bind=host`); no Host-service-to-Box proxy, arbitrary Host path, raw Incus configuration or cross-Box grant.
- This release is a fresh-install compatibility reset. No upgrade or downgrade from/to any older release is required. Refuse unsupported existing installations without changing their data; do not silently uninstall, discard or adopt old state. Record the exact new released version/schema/layout as the next baseline at release preparation, and retain future migration/upgrade/downgrade infrastructure.
- Stop recurring CI that exists solely to prove compatibility with pre-baseline releases/schemas/layouts. Preserve old scripts, fixtures and workflow logic as explicitly historical/opt-in material, with a documented reproduction ref. Retain current-version safety, fresh install/uninstall, restart/recovery, ownership, source, architecture, native and release gates. Do not disable a gate merely because its filename is historical; classify by asserted behavior. No branch protection or release authorization change.
- No GUI protocol tools, raw Socket Read/Write MCP, separate FD or nesting API, shared volume changes, new proxy daemon or arbitrary reverse proxy. FD transfer and repeated nesting are acceptance cases of the same endpoint feature.

## P0 — upstream and current-tree investigation

Source review completed at starting commit; native experiments pending.

- [Incus proxy documentation](https://linuxcontainers.org/incus/docs/main/reference/devices_proxy/) (upstream document blob `9fac78f8b21308cd4f4b88632527937ced818cb5`) lists TCP/TCP, UDP/UDP, Unix/Unix and mixed TCP/Unix, UDP/Unix, TCP/UDP in both protocol orders for non-NAT containers. VM support is NAT only; not in product scope. Native support does not prove equivalent stream/datagram or application semantics.
- [Incus proxy implementation](https://github.com/lxc/incus/blob/main/internal/server/device/proxy.go) (blob `e2c3bd42cf37c7fa3cc3f3717aaf7c6a44c8ed86`) supports hotplug, bind side, pathname listener uid/gid/mode and process security uid/gid. Abstract sockets do not accept pathname permissions.
- [Incus forkproxy](https://github.com/lxc/incus/blob/main/cmd/incusd/main_forkproxy.go) (blob `f74784f30ff87b768ef2edd138a0961e6698df0b`) selects unixRelay only when both endpoints are Unix; unixRelayer uses ReadMsgUnix, ParseUnixRights and WriteMsgUnix. It removes a pathname listener before binding and on shutdown. A check-then-create on caller-controlled Host paths is therefore insufficient. Proxy credentials are not transparent and TCP/UDP conversions do not preserve FD passing.
- BW [native adapter](../../internal/native/forward.go), [MCP tools](../../internal/control/forward_tools.go), [state](../../internal/state/network_forward.go), [recovery](../../internal/state/network_recovery.go), [retired history](../../internal/state/network_scoped_retired_forward.go) and [recovery observer](../../internal/recovery/service.go) encode a single protocol and numeric ports. Schema 9 is exact-fingerprinted and inherits the TCP/UDP constraints/index from schema v8. Existing instance-local device ownership, ETag, original-bound admission/finalization, UNKNOWN and scoped cleanup are reusable.
- [Security](../design/SECURITY.md) forbids arbitrary Host Unix binds. Layout v2 Host Shares is an independent operator-controlled inbound publication; do not repurpose it as a caller-writable listener namespace.

P0 remaining: identify installed Incus version and SDK pin; in a disposable restricted Project verify every intended pair including pathname/abstract target behavior, bidirectional payload, UDP message boundaries, one-hop and two-hop SCM_RIGHTS, credential/UID mapping, AppArmor, listener permissions, conflicts, start/stop/delete and no foreign effects. Record unsupported combinations explicitly; do not weaken Project restrictions to get a pass. Choose a dedicated managed Host pathname root (short enough for sockaddr_un, no guest-controlled parent or symlinks) and trusted exposure policy. Decide whether to offer TCP/UDP cross-protocol pairs in addition to the previously discussed seven pairs, based on tests and scope; not an automatic product expansion.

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

The current required status remains `quality-gate`. The following are first concrete targets, not yet changed:

| Location | Current evidence | Planned treatment |
| --- | --- | --- |
| [schema installed workflow](../../.github/workflows/v1-schema-evolution-installed.yml) | automatic PR `fresh-v9` installed proof, timeout 55 min | separate pre-baseline upgrade/downgrade portions from fresh current-schema and preservation assertions; retain former as historical/manual and move current invariants to baseline checks |
| [Forward installed workflow](../../.github/workflows/v1-forward-install-policy.yml) | automatic PR matrix `fresh, legacy-unset, legacy-exact`, timeout 25 min per job | keep fresh policy and native regressions, retire legacy release rows; keep script modes/fixtures for reproduction |
| [Forward installed script](../../scripts/forward_install_policy_ci.sh) | historical compression/interception v1.2.0/v1.3.0 and legacy refusal cases plus current fresh policy | retain historical code; replace current endpoint assumptions and preserve fresh security refusals |
| [Makefile](../../Makefile) and source Python/Go tests | aggregate test discovery, schema migrations and installer compatibility | inspect each case; use explicit historical opt-in or build tags only for old-version-only fixtures, not blanket skips of current schema/refusal or recovery assertions |
| [Quality policy](../process/QUALITY_GATES.md) and release workflows | source/native/distribution/release evidence and exact-head checks | update compatibility scope without weakening required status, exact-head evidence or release publication gates |

Historical tests must be clearly NOT_RUN, never counted as PASS. Preserve a reproducible starting commit and explicit instructions for running old tests against the compatible historical checkout; a manual trigger against incompatible new code is not itself a valid historical test. After the new baseline ships, add real compatibility lanes for supported newer pairs as releases appear. Compare actual before/after runner minutes and elapsed time rather than using job timeout sums.

## Evidence log

- P0 source inventory recorded; no native experiments, code implementation or CI changes yet. Next: run P0 using a disposable lab and finalize endpoint/path policy.
