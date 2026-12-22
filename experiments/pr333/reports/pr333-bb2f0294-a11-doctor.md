---
cursor:
  subagentId: "bc-114c4ef2-8175-586b-82ae-04752c3c76b3"
---

# PR #333 A11 Doctor and CLI/MCP on bb2f0294

HEAD `bb2f0294562df7d4973d6b8dfe0f398ff144c61a`. Nested lab `pr333-bb2f-a9e` UUID `baedfba9-02a6-448c-8f23-53bd7a481bd6`. Installed binary `e146e948d28f81b318285bd3e3b0663150d0586895b5f939d223835732a2b513`, commit `bb2f0294…`. PR remains draft. Nested project stayed empty.

## Healthy Doctor

Pin L0 `0a5126e56a29a9a2bc02fdb48be09ed2` matched the installed binary. Doctor helper hash `306332a2d80e3a47e866c1d956daa9cc87d6f43f5e1a2b2b8df5bfc2eccf92a5` mode 755. Healthy Doctor L0 `d675827993f3e5489479436aebbfc798` guest exit 0 `PR333_A11_DOCTOR=PASS`. Issue count 0. Units active. Tables `bridge bw_pg_06fe7546881abc2d`, `inet incus`, `inet bw_lan_06fe7546881abc2d`.

## Drift without repair

Drift helper hash `2ef7d933ecc13f49123b1ed3c908f59a914e92bb9c918cb0de7ea8ca8015d9ea` mode 755. Drift L0 `cd83a1839a7997e240557712d605f51b` guest exit 0. Doctor reported UNVERIFIED. `A11_DRIFT_HAS_UNVERIFIED True`. `A11_DRIFT_NO_REPAIR=PASS`. `PR333_A11_DOCTOR_DRIFT=PASS`. Restore L0 `8bcf2c86cb46951d07abfa1b0b76846c`: LAN digest `3bd37f67fda3054c24704284ab5cef5c5dd8f341413269edb98c6629e2fea4bf`, binary still `e146e948…`.

## CLI/MCP comparison

Token L0 `a1503e82c5afedba438943344d9790db` PASS receipt `/root/pr333/a11.receipt`. Docs and helper hash L0 `0ff8727acb5c5df3e938d01dc8295ec2`: CLI helper `3ce9530779cdb658ad58a77705e63ce32222726f8905eabf587aa28060dda8cf` mode 755; mcp_testkit `3b00a57d…`; NETWORK.md `ca8af6c7…`; MANUAL_INSTALL.md `056916b4…`; DOCTOR_RECOVER.md `0e0d8dd4…`; MCP_TOOLS.md `c57699b8…`. Comparison L0 `42ca26ec1a44a5eb31d36d10ad5f59a7` guest exit 0 `PR333_A11_CLI_MCP=PASS`. Version 1.8.13, commit `bb2f0294…`, peer_mode `SCOPED_V2`, ready true. host_status description contains `No foreign inventory`. LAN and ledger hashes unchanged. Healthy Doctor did not report `LAN_BOUNDARY_UNVERIFIED`. Required operator phrases were present. No credential-like material.

## Verdict

A11 healthy Doctor, drifted read-only Doctor and CLI/MCP comparison are **PASS** on this pinned build.
