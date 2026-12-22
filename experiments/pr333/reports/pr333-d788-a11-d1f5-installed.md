---
cursor:
  subagentId: "bc-114c4ef2-8175-586b-82ae-04752c3c76b3"
---

# PR #333 A11 installed checks on d1f5cb76

Owner comment `7934415378`. Product HEAD `d788c2e461c3901567138fafabc46fcab5601e9e`. Installed identity remains d1f5cb76 / nested binary `95fad942172689cc3c7d61ec456af1a262093204ca5f42ee8ea3a90031f24f65`. Lab `pr333-d1f5-a9e` UUID `0fbb0fda-a94b-4cb4-953f-9911b91402ea`. Receipt `/root/pr333/a6.receipt`. Nested lab Box was not rebooted.

Helper delivery L0 `8869915c30c06507a886affe50e2494e`. Hash verify L0 `f40a51ad603ada46e44f5d0abadb5d0f` matched doctor `306332a2d80e3a47e866c1d956daa9cc87d6f43f5e1a2b2b8df5bfc2eccf92a5`, drift `2ef7d933ecc13f49123b1ed3c908f59a914e92bb9c918cb0de7ea8ca8015d9ea` and CLI/MCP `9ac423f6c1009510f3b252d9aa2b5be409398d31ac4d7b5cfb8ba23a264aead9`, mode 755.

## Healthy Doctor

Helper `scripts/pr333_a11_doctor.sh` `306332a2d80e3a47e866c1d956daa9cc87d6f43f5e1a2b2b8df5bfc2eccf92a5`. L0 `964435cc93f1d960088e1ce3b1c964b1` guest exit 0 `PR333_A11_DOCTOR=PASS`. Units active. Tables `inet incus`, `bridge bw_pg_06fe7546881abc2d`, `inet bw_lan_06fe7546881abc2d`, plus `bridge incus` and `netdev incus`. Issue count 5. Inspection L0 `e21889e8f8d565a074d2d91526b5cca6` showed only HISTORICAL_FAILED_OPERATION from A6 expected refusals `8afe2198b2c8ac383480ce24836b1565`, `4db94211d6af4b99a158e3d75a965f46`, `028974defb207bb2efa5ba8bfea2ef37`, `5e5fe0f86fbc053ddb665738d6cac380` and `d6dbd9706b7bc1afd265885b027e08a4`. Ready True. No `LAN_BOUNDARY_UNVERIFIED`. Doctor did not change the LAN record or ledger.

## Drifted read-only Doctor

Helper `scripts/pr333_a11_doctor_drift.sh` `2ef7d933ecc13f49123b1ed3c908f59a914e92bb9c918cb0de7ea8ca8015d9ea`. L0 `7c34e2201f4e77d14973193237a42810` guest exit 0. Doctor UNVERIFIED. `A11_DRIFT_HAS_UNVERIFIED True`. `A11_DRIFT_NO_REPAIR=PASS`. `PR333_A11_DOCTOR_DRIFT=PASS`. LAN record restored by the helper trap.

## CLI / MCP comparison

Helper `scripts/pr333_d1f5_a11_cli_mcp.py` `9ac423f6c1009510f3b252d9aa2b5be409398d31ac4d7b5cfb8ba23a264aead9`. L0 `2b5f9c2472e01c8e865a1cbd5a79c167` guest exit 0 `PR333_A11_CLI_MCP=PASS`. Version 1.8.13, commit d1f5cb76, peer_mode SCOPED_V2, ready true. host_status description contains `No foreign inventory`. LAN hash `f4c59e0734bf2de60ba8f55ebc6ffa484effc22435633f2007b54131c1c2c568` and ledger hash `6c500fcc91b47962fa915b67dae84f724d83410d5e8f8807a2a657d34a5ba590` unchanged. Required docs phrases present.

## Post-drift restore

L0 `c02ab2bd70545c034acb3e3100df0df6`: digest `7d69377bea0e855685c1f47e04632583a76f71b639b1f1272985a20c42fdde45` not zeros; LAN hash `f4c59e07…`; binary still `95fad942…`; Doctor `HEALTHY_OBSERVED`; READY True; LAN_UNVERIFIED False.

## Verdict

A11 healthy Doctor, drifted read-only Doctor, CLI/MCP comparison and post-drift restore are **PASS** on d1f5cb76. LAN record restored. No repair side effects.
