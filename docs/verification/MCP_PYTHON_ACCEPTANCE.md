# MCP acceptance with Python

The optional one-command entry is [scripts/mcp_acceptance.py](../../scripts/mcp_acceptance.py). Run it inside the selected controller's own Linux host (including an authorized nested Box), from a complete source checkout or source archive matching the installed release. It uses Python 3.10+ standard library and the existing loopback MCP client, scenario runner and reports; no pip installation is required. The script is not installed by the binary installer. See [Agent acceptance](MCP_AGENT_ACCEPTANCE.md) for a connected remote Agent.

## Quick start

Use an already installed and ready BoxWeave controller. From the matching source root:

```sh
python3 scripts/mcp_acceptance.py --plan full
```

Planning is offline. It creates no credentials or resources and does not establish installed PASS.

For an ordinary authorized local operator with an existing credential in BOXWEAVE_MCP_TOKEN or an owner-only token file:

```sh
python3 scripts/mcp_acceptance.py
```

If no credential is supplied, the installed service account or an authorized root operator can let the script obtain its own short-lived credential through the documented local CLI. For example, an operator who already has the applicable sudo authority can explicitly run:

```sh
sudo python3 scripts/mcp_acceptance.py
```

The script does not invoke sudo or request passwords itself. It does not read the controller database, extract another client's credential, or use remote OAuth. The default is a four-step read-only Project review (21 assertions), although issuing and revoking a temporary Actor changes credential state.

For the complete portable suite on an authorized disposable test target:

```sh
sudo python3 scripts/mcp_acceptance.py --full
```

With a supplied credential, root is not needed for the MCP runner. The explicit full or affected option selects the test effects; no manual fixture JSON or output directory is needed. Full includes 19 cases, 273 planned steps and 579 assertions plus two typed expected errors. It can create/stop/delete Boxes, images, backups, snapshots, volumes, forwards and temporary artifacts. Do not run concurrent mutation suites against the same shared Project. Use sufficient free disk, capacity and time. The configured default image must be available or retrievable via the normal BoxWeave image policy; network probes need Python 3, curl and ip in the test image. Missing prerequisites are non-PASS, not automatically installed by the runner.

| Selection | Meaning |
| --- | --- |
| No selection | Read-only smoke |
| --full | All portable cases, including mutation |
| --affected --case exec-idempotency | One selected case |
| --affected --tag file | Cases matching a tag; combining case/tag intersects selection |
| --plan contract / smoke / affected / full / specialist | Offline plan/index only; affected requires a selector |
| --inspect-run PATH | Offline inspection of a previous run's original journals |

Use --output-dir for a new explicit output directory, --expected-head to require a particular installed source SHA, and --token-file or --token-env to select an existing authorized credential. The latter expects an environment variable name, not a token string. --url accepts only the existing client's supported loopback endpoint; automatic issuance is restricted to the default endpoint. For fixture control, advanced manifests, individual calls and ResourceLink probes, see the [suite README](../../tests/mcp/README.md).

## Borrow existing BOB fixtures

For staged development, BOB can create and retain disposable Boxes with the
same journaled mutation/readiness primitives used by the acceptance runner.
BOB deliberately creates a stopped Box and waits for durable ownership before
submitting a separate Start, then readiness. This isolates a terminal startup
failure from the Create original; an UNKNOWN Create still stops the flow. Use a
new private output directory, an existing authorized local MCP client, an
exact installed Project and commit, and explicit disposable mutation opt-in.
The input file is one ordinary JSON object per Box (one or two files, A then B).
The helper controls idempotency keys and correlation, starts the Box with
internet disabled, and supports name, image, CPU, memory, disk and the
existing unset/unchanged AppArmor choice, subject to normal native admission.
Use the existing low-level MCP tools for other supported Box options.

Example (set the expected installed commit and use an already-authorized
client before running):

```sh
printf '%s\n' '{"name":"bob-fixture-a","image":"ubuntu-local"}' > fixture-a.json
python3 scripts/bob_local.py fixture-create --args-file fixture-a.json \
  --project "$PROJECT" --commit "$HEAD" --output-dir fixture-run \
  --token-env BOXWEAVE_MCP_TOKEN --allow-mutations --ack-disposable
python3 scripts/mcp_acceptance.py --affected --case exec-idempotency \
  --fixture-handoff fixture-run/fixture-handoff.json --ack-disposable \
  --token-env BOXWEAVE_MCP_TOKEN --output-dir acceptance-run
```

Use a real available catalog alias in place of the example. On successful
creation the BOB helper records the exact successful original(s), verified
live Box identities, candidate and Project in the handoff. On non-PASS or
interruption, inspect the original setup journal; never assume cleanup or
replay. The result also records historical Create original IDs and any
verified UUIDs as navigation even if a later Start fails. A non-PASS result
does not grant a live fixture handoff. The existing CI compound Create
coverage is unchanged. Existing Boxes created by an ordinary authorized MCP operation may
instead be registered with `bob_local.py fixture-handoff --original ORIGINAL`
(repeat for B), the same Project, commit, output directory, existing client
and disposable acknowledgement. That route is read-only.

The acceptance runner rechecks the handoff against the current controller
and original/live Box identities, executes the standard readiness and
selected case steps, and rechecks the identities on success. Borrowed mode
requires an existing authorized client, selected affected cases with shared
fixture inputs, matching fixture count, and explicit acknowledgement.
It does not provision replacement Boxes, delete borrowed Boxes, issue new
credentials, or revoke the supplied credential. It rejects self-contained
Box creation/clone/delete/rebuild cases. Tests can still modify guest state
and create/revoke dependent resources; use clean disposable fixtures suitable
for the selected scenarios, and review state before reuse. The caller owns
cleanup via the ordinary MCP lifecycle. Reports mark borrowed custody.
The default acceptance and hosted CI fixture lifecycle remains unchanged.
The handoff is nonsecret evidence, not authentication, an access grant or
permission to replay an unresolved operation.


### Run BOB fixture acceptance as one shared workflow

The same portable runner now accepts either an existing verified handoff or
one/two explicit fixture requests. BOB delegates to the acceptance entry
point; it does not implement its own poller, journal, credential lifecycle,
or test selection. With an already authorized local client, for example:

```sh
python3 scripts/bob_local.py fixture-acceptance \
  --args-file fixture.json --case exec-idempotency \
  --commit "$EXPECTED_HEAD" --output-dir acceptance-report \
  --token-env BOXWEAVE_MCP_TOKEN --ack-disposable
```

This is equivalent to `mcp_acceptance.py --affected --fixture-request
fixture.json --case exec-idempotency --expected-head "$EXPECTED_HEAD"
--output-dir acceptance-report --token-env BOXWEAVE_MCP_TOKEN
--ack-disposable`. For an existing fixture, use `--fixture-handoff` in
place of the request file. Use repeatable request files for two-fixture
cases, in A/B order. The selected case must use these fixtures and must not
create, delete, clone or rebuild them itself. The request is the existing
BOB fixture JSON contract; the exact candidate commit is mandatory for
new fixtures. Setup splits stopped Create from Start/readiness. Capacity
and identity are independently checked before and after setup and body.
The runner retains the caller-owned fixture, including on failure; it
never infers safe cleanup of UNKNOWN. A successful setup produces
`fixture/fixture-handoff.json`; historical Create receipts survive
failed Start/readiness. Reuse the handoff for later affected runs rather
than creating the same name again. Ordinary acceptance's own temporary
fixtures and automatic local lease behavior are unchanged. Custom fixture
workflows require the already authorized client; no new issuance or
cross-layer credential transfer is introduced.

### Reusable endpoint payload and fault evidence

Add `--endpoint-matrix` to the explicit custom fixture workflow to run
the actual local Host payload stage after the selected portable cases.
Omit `--case` and `--tag` to run the matrix alone with exactly one
fixture; this does not select the default affected suite. For a borrowed
fixture with existing confirmed Unix forwards, explicitly list **every**
original Forward ID with repeatable `--revoke-forward ID` (maximum eight).
The standalone matrix checks the entire set, original identity and
managed listener identity before ordinary Delete, records each revoke,
and requires an empty inventory before starting its own guest workload.
A mismatched, pending, or unverified claim blocks the workflow without
attempting repair. No guessed IDs, automatic adoption or stale cleanup.
This opt-in specialist requires the default local MCP endpoint, matching
installed binary SHA256, a running disposable fixture with no existing
Forward, guest Python 3/systemd, and permission to access the managed
listener directory. It provisions a run-unique guest echo service with
dynamically allocated loopback ports and pathname/abstract targets. It
checks all seven advertised pairs (eight payloads including both Unix
target forms), exact confirmed Forward identity, two short messages,
UDP datagram boundaries and bidirectional SCM_RIGHTS memfd content for
Unix/Unix. Each create/revoke is an ordinary journaled original; the
runner rechecks exact claim and socket identity before revoke, independently
checks list/managed-path absence or local network bind availability after
revoke, and stops its
own test workload only after all cases pass. No new cleanup is attempted
after uncertainty. Reports are under `suite/payload/` and discoverable
through `--inspect-run`. It is an actual installed witness only when
executed on the intended installation; offline mock and local kernel
socket tests are not installed Forward PASS.

Reusable source APIs:

- `mcp_endpoint_payload.py`: loopback TCP/UDP/Unix echo and FD oracle,
  exact socket identity, no client authentication or native administration.
- `mcp_endpoint_matrix.py`: shared journaled service setup, matrix and
  verified revocation using an already authorized client.
- `mcp_endpoint_evidence.py`: read-only confirmed socket snapshots,
  unchanged/restart checks, drift refusal before native dispatch,
  retained real UNKNOWN and stale-socket evidence, and actual FD probing
  of an existing nested chain with independent authorized clients. The
  chain checker verifies linkage but does not create inner credentials or
  establish independent native nesting identity. Fault injection itself
  remains an explicitly approved specialist action; these oracles never
  kill a controller, unlink stale sockets, edit SQLite, or settle UNKNOWN.

The earlier PR-specific native experiments remain historical evidence;
do not turn their fixed identities into reusable defaults. The new
specialist is not added to the default CI workload.

## Credential and resource lifecycle

The Python test client's local credential and private issuance-receipt file readers require a regular non-symlink final file, no group/other permissions, and at most 64 KiB. Nonroot readers must own the file; an already authorized local root process retains the existing ability to read an explicitly selected private file owned by the CI runner. Use a trusted private parent directory; these checks do not authenticate directory ancestors or replace independent operator authorization. The reader validates the opened descriptor and refuses observed changes during reading. These requirements affect local test inputs only, not MCP authorization or credential validity.

The local CLI uses the installed boxweave service account's Project. Automatic issuance is attempted once, with a 30-minute TTL. The secret remains in process memory and is not printed, passed as a command argument, or written into reports. The private run directory records an issuance intent before calling the CLI and, when available, the exact credential ID and expiry. The runner checks the authenticated Project, installed identity and observed capacity before scenario effects and after successful cleanup. It revokes only its own known temporary credential on normal exit, error or handled interruption; supplied credentials are never revoked. A failed or uncertain issuance/revocation is reported, not retried blindly. A hard kill or host crash can prevent finalization; the TTL is a backstop, not proof of revocation. If needed, the authorized operator uses the installed credential-management CLI to review and revoke the exact recorded ID. If no ID was returned, review the issuance intent and existing CLI state; do not guess or revoke unrelated credentials.

### Task-bounded credential lifetime

Prefer one authorized local acceptance run over issuing a credential for every call. The existing automatic lease is 30 minutes for the entire run (including setup, polling, independent readback and cleanup), not 30 minutes per call. A task may contain several intermittent calls. For a separately authorized multi-command task, the local operator may reuse one suitable credential in the same trusted client session for that task and target; use the documented protected environment or private credential input. A separately invoked Exec or a new Agent turn does not necessarily inherit a previous process environment. Do not assume a connected Agent's MCP credential is available to a standalone Python process. Prefer existing client tools when they fit; improve them or add a focused helper when an actual test or usability gap warrants it.

Choose a bounded validity budget for the actual authorized task, with time for postconditions and cleanup; 30 minutes is the normal starting point for development acceptance, not a universal timeout or a change to the product's token defaults. For a shorter or longer task, choose a suitable supported duration in advance within the granted authority, or use a separately managed credential. The automatic runner's existing 30-minute lease is unchanged. Do not silently extend, automatically rotate indefinitely, or share a credential across independent controllers, users or trust boundaries. Every current management token still authorizes the owned layer's full management surface, even if a particular test only reads. A task label or work_ref is correlation, not a permission scope.

Keep the credential valid through terminal original observations and required readback; an accepted MCP request or exit 0 from a single-call CLI is not the end of an asynchronous lifecycle. Revoke the exact task-owned credential at completion or explicit abandonment, or report uncertain cleanup and rely on the bounded expiry only as a backstop. Supplied credentials remain the owner's responsibility and must not be revoked by a runner. At a pause or handoff retain only the controller identity, credential ownership/expiry and necessary nonsecret original references; never the secret. If the credential expires or is revoked while an effect is unresolved, preserve the original and use independently authorized supported observation/review before further effects. No automatic replay or claim release.

The same distinction applies to other MCP clients and platforms: first establish the client's actual supported authentication mode, credential configuration, session validity and intended controller. Bearer environment input, OAuth session/refresh and connector-managed credentials are different mechanisms. Use the platform's documented authorized credential handling; do not assume portability or substitute credentials for another client. Diagnose and repair ordinary client, transport and environment faults within the granted scope, choosing suitable authorized tools and labs as needed. Distinguish client refusals from configuration faults using current evidence; see [development workflow](../development/AGENT_WORKFLOW.md#separate-restrictions-from-evidence-gaps).

Shared fixture setup uses the normal BoxWeave Create, readiness and exact returned UUIDs. The runner selects a candidate free loopback port when required (normal native admission still decides ownership/conflict). A/B are reused sequentially only within this run. Self-contained scenarios manage their own resources. After all selected cases PASS, the runner stops/deletes its exact shared fixtures and checks absence; it does not sweep the Project. On failed, blocked, interrupted or uncertain setup/body, it conservatively retains test resources and original journals for review. No new-key replay or inferred cleanup is attempted.

### Independent client evidence

Select the smallest evidence that establishes the assertion; do not require every layer for every test. When results are uncertain, distinguish tool invocation, outer Exec receipt and exit, credential/session configuration, client protocol response, inner original admission and terminal result, resource/file postcondition and credential finalization as relevant. A single-call CLI may exit zero after admission; verify the exact original and its required postcondition for asynchronous acceptance. Missing receipts, generic errors or process exit alone do not establish non-dispatch. Compare the same build, intended target, parameters and applicable authority when claiming equivalence; note material differences. Report the observed failure boundary, redacted error, original state and remaining uncertainty rather than guessing a platform cause.

## Reports and interruption

The default run directory is printed at startup, mode 0700 and owned by the invoking account (root when explicitly run under sudo). Read index.json and junit.xml first; the top-level verdict includes temporary credential finalization. The suite subdirectory contains stage indexes, batch.json, per-case JSON/JSONL and JUnit. Each batch writes coverage-audit.json with primary-selector and selected-boundary denominators and separate expected-negative outcomes. Setup/teardown are separate from planned product coverage. A missing index or an incomplete journal never proves success or absence of effects.

```sh
python3 scripts/mcp_acceptance.py --inspect-run PATH_TO_RUN
python3 scripts/mcp_lab.py recover-journal PATH_TO_CASE_JSONL
```

For a compact read-only projection, add `--compact` to `--inspect-run`. It counts journal intents by tool, recorded Operation observations, recorded stage calls and their unattributed remainder. It highlights nonpassing and unfinished originals without returning every step, raw arguments or intent hashes. Review the full journal when detailed evidence is needed or the compact result indicates truncation, incomplete records or inconsistent counts. This is recorded evidence, not a live resource check; intent and observation events do not prove all transport calls, and stage counts exclude some outer orchestration.

Inspect recorded originals, work_ref and uncertain steps, then use an authorized operator's ordinary recovery/inspection path to reconcile actual state. A revoked Actor may require the documented reviewed offline CLI recovery. Never resume by submitting the same uncertain operation under a new key. Do not remove existing resources or a disputed original. For exact procedures see [UNKNOWN recovery](../process/UNKNOWN_MANUAL_RECOVERY.md) and [Doctor/Recover](../process/DOCTOR_RECOVER.md).

Exit 0 means executed PASS or an explicitly offline successful plan/inspection; 1 means executed non-PASS; 2 means invalid selection or failure before a run directory/report can be completed; 130 means a recorded interruption. Inspect report scope, not just the exit code. For the explicit coverage plan, run `python3 scripts/mcp_coverage.py`; see the [coverage and stable-release audit](../history/verification/MCP_RELEASE_COVERAGE_AUDIT.md). No full portable run establishes all release requirements. Specialist evidence, public OAuth/SDK behavior, physical storage/quota and final exact-source release gates remain separate; see [acceptance](ACCEPTANCE.md) and [P6/P7 development record](../history/development/MCP_ACCEPTANCE_SUITE_RESEARCH_AND_PLAN.md).
