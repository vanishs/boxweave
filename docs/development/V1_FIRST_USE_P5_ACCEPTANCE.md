# P5 — first-use and client acceptance (interim)

Status: **partial, not complete**. PR #247; candidate source `f440056b74eab6a14fba7b539d2d764227fe9870`, locally built version `1.1.1-dev.p5`, Schema 8. Binary SHA-256 `ce5ed5594acbf9c85bb88c9f5006e7481c2d98d9844df27d3f6b1941fa006e58` independently matched in both development guests. Stable comparison: verified public v1.1.0, source `d49f77ab64daf456a687d48465626c3daaebe9c3`, binary and wrapper checksums matched [historical v1.1.0 release record](https://github.com/vanishs/boxweave/blob/d49f77ab64daf456a687d48465626c3daaebe9c3/CURRENT_STABLE_RELEASE.md). No release, production controller change, public exposure, or claim of vendor-client certification.

## P5.1 — actual preview and installed candidate

Disposable L0 Box `pr247-p5-first-use-lab`, UUID `64c24f86-b67f-4d3c-8b64-b2148435c65a`, original Create `2ced695af1b14f342e73302cac00cbc4` SUCCEEDED. Outer controller 1.0.0-rc.21, inner independent signed Incus 7.7, Ubuntu amd64, dir pool, dedicated restricted Project user-1001, standard service identity. No outer host changes or public route. The initial setup built the exact candidate successfully but its last immediate service check reported activating (exit 3); subsequent observation verified active. Preview was initially refused RESOURCE_BUSY/NOT_ADMITTED; the exact request was admitted only after the setup receipt settled. Both previews used verified exact binaries and matching wrappers, no BoxWeave install files created by preview. Explicit candidate apply used the observed exact host and native review digests. Manifest transitioned staged/restart-required to active/not-restart-required, canonical SQLite created, service and lifecycle active, anonymous HTTP 401. Native storage quota unverified; root-only and packet evidence not covered by restricted Doctor. Stable was previewed, not installed; no eligible forward-upgrade comparison claimed.

## P5.2 — actual local and source protocol cases

| Original receipt | Result |
| --- | --- |
| `ecdf98031ee08a01c6848065076fd49e` | Exact candidate built with Go 1.26.10, matching digest, inner Incus installed; immediate status activating, guest exit 3, later confirmed active. |
| `8e108bcf1b1adb514815a217203a0e31` | Stable wrapper and binary checksums/build-info verified; initialized independent dir pool and confined service account, fresh preview PASS with no installed files, guest exit 0. |
| `023eca0a8f1bb083cc86b8fea555d167` | Exact candidate preview PASS, matching Project/native review, no installed files, exit 0. |
| `6bb52aad4a03fc3cb0ecee9a59bf2d5b` | Real candidate install Stage/Activate, installed build, active service, canonical ledger and loopback anonymous 401, exit 0. |
| `dbab6682d30fa52869b6373d8113c309` | Actual installed loopback Bearer protocol with existing Python testkit: 37 tools, authenticated host_status and empty box_list, two tokens paged by exact ID, revoked token denied 401, successor reconnect after actual service restart, both test tokens revoked. Exit 0. |
| `8f842f03076662d440832eb38afe8a11` (P0/P1 development Box) | Exact source build and five source HTTP/official Go SDK OAuth tests (metadata/DCR, consent callback, method/origin negatives, JSON without SSE, ownership and tool refresh) PASS, 2.174s control package, exit 0. Not installed OAuth or a vendor client. |
| `07ca9ab4a0a0bd9e018805eb749808ae` (development Box) | Actual compiled CLI under nonroot identity, private alternate temporary DB: missing-ledger query refusal, no accidental DB, two-token inventory and revoke, protected OAuth setup, origin/status, empty grant/client inventory and disable, exit 0. Temporary fixture removed. Not installed canonical-path loss test. |
| `d09a584c6d3c44f8f186739a01912bf5` | Installed OAuth fixture stopped at oauth-setup, exit 1, no positive DCR/consent/refresh result. Source requires private service-owned parent directory for secret generation; exact underlying CLI error was not emitted by redacted harness, so the cause is not proved. The finally block was designed to disable OAuth, but independent post-readback was not made. Subsequent attempted corrected execution was blocked by platform safety checks; no admitted receipt was returned, no retry or bypass attempted. |

The exact development guest is `65392b3c-165f-4db8-accc-4b74a342bc22`. The installed lab is retained for review; do not assume a subsequent action ran after the safety refusal. No live token or approval secret was returned in the observed test output. All accepted installed Bearer test credentials were explicitly revoked; verify OAuth status independently before any later authorized use. Do not remove or modify the live lab ledger in order to make a test pass.

## P5.3 — client availability and documentation

Reviewed current official [Codex MCP](https://developers.openai.com/codex/mcp), [Claude Code MCP](https://code.claude.com/docs/en/mcp), [ChatGPT custom MCP](https://help.openai.com/en/articles/12584461-connecting-custom-mcp-servers-in-chatgpt), and [plugin authentication](https://developers.openai.com/plugins/build/auth) documentation on 2026-12-07. Real vendor sessions require supported account/workspace permissions and authenticated client access. Existing connected tools point at older RCs; they do not qualify this exact candidate. No new external connection, tunnel, account authorization, permission change or vendor session initiated. Client-specific refresh behavior remains unproved; preserve scope-free current DCR policy and P1 deferred CIMD decision.

Confirmed against the released v1.1.0 CLI contract that token-list, oauth-list-clients and paged oauth-list-grants flags are not available in that release. Corrected [connection guide](../getting-started/CONNECT_MCP.md) to retain the Stable revocation commands and distinguish candidate-only inventory. Clarify that generic SDK testing is not real vendor-client qualification. No runtime change.

## P5.4 — remaining gates

- Actual installed OAuth registration, inventory/removal, browser flow, refresh and revoke: incomplete. Preserve the refusal and do not bypass safety controls.
- Actual first owned Box lifecycle (create, ready, Exec with exit witness), canonical missing-ledger service startup refusal and eligible stable-to-candidate upgrade: unverified; the nested lab has no independently established ancestor-enforcement/inner-instance witness. Do not loosen native restrictions or disturb unrelated systems. Fresh installation and ordinary restart already passed.
- Actual authorized ChatGPT, Codex and Claude Code candidate sessions: unverified. Do not infer client eligibility from plan or existing connector access. Test only where supported by real authorized access and connection policy.
- Final integrated exact-head CI, installed/native checks and merge review remain P6; P5 is not yet a blanket PASS.

Retain original receipts; no duplicate test after uncertain or blocked effects. No merge or publication.


## P5 CI compatibility follow-up

Exact head `5b61f4824f23be46aa34d7616c1c67c75392fbd8`: quality-gate job 146537462092 reported four format failures in the plan (one trailing space and three tabs in retained Go test output). Native workflow 47792351613 had 32 failed N2 matrix jobs and the S2 aggregate failure; sampled mapped scoped job 146537732661 and independent noquota job 146537731466 both stopped at the first `oauth-status` against an intentionally nonexistent private H3A fixture ledger. S2 aggregate reported N2 failure and S2.5 success. This is consistent with P3's intentional existing-only inventory change, not evidence that all downstream native cases failed independently.

Update the existing H3A test fixture to assert missing-ledger refusal/no creation first, then explicitly initialize its private alternate database using the supported developer `status` command before its original assertions. This changes test setup only, retains all preexisting authorization assertions, and does not weaken installed-path refusal. Normalize the plan's Markdown whitespace. Do not treat these fixes as a completed CI rerun or installed OAuth acceptance. The previously blocked installed OAuth execution is not retried or replaced by this fixture repair.
