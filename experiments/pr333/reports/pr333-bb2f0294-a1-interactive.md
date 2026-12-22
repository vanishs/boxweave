---
cursor:
  subagentId: "bc-114c4ef2-8175-586b-82ae-04752c3c76b3"
---

# PR #333 A1 interactive fresh install on bb2f0294

HEAD `bb2f0294562df7d4973d6b8dfe0f398ff144c61a`. Nested lab `pr333-bb2f-a1i` UUID `c93a043a-fac1-48bb-b67a-ed19e64e38ac`, L1 `10.249.1.79`. Candidate binary `e146e948d28f81b318285bd3e3b0663150d0586895b5f939d223835732a2b513`. install.sh `b64780bf54155a0d702e47c55b81f00f247c06074854bfa1d879ecba5c878a80`. install.test `4797a5f638c6e2ae8c097072e6180e992a6a21e2614085ee15e18083c83e3e11`. Helper `/root/pr333/pr333_a1_fresh_apply.sh` hash `66de334d779a8a7adef60b2a9ccfb070d1793fdf11000ce0b30956901aa926b7` mode 755. PR remains draft.

## Run

Create L0 `58d6a1b6d98bfd561d08a49dae75f117` SUCCEEDED. Nested setup `4bc436ee7871a95e5a182f049fca50f0` `PR333_NESTED_HOST_SETUP=PASS project=user-1001 bridge=incusbr-1001 incus=7.8`. Candidate copy pin `12d4fb318305a87c616cce7be3f7c70d` matched the three hashes above and commit `bb2f0294`. Interactive install L0 `3ee8068db5ce6b79cad5085afa104424` guest exit 0. Typed `INSTALL SCOPED user-1001`, declined OAuth password, `GUIDED_INSTALL_COMPLETE`, `PR333_A1_FRESH_APPLY=PASS mode=interactive`. Review digest `94e3a680707bd0d34aa3d3bdc5c525e8b36a47b4813ba6a3af6f7e83ebce1a6a`. Host machine `f8bb82aa4b5dfcaec0210bcd1fe3e08a80d28330400ca5cbca02219173e7cea3`. Gateway4 `10.171.71.1/24`. Protected prefixes unchanged. Units active. Tables `inet incus`, `bridge bw_pg_06fe7546881abc2d`, `inet bw_lan_06fe7546881abc2d`.

Post-install pin `fad07e1576f2951f3b7024853fef2c21`: installed binary `e146e948…`, commit `bb2f0294`, digest `94e3a680…`, uplink `eth0`.

## Verdict

A1 interactive fresh install is **PASS** on this pinned build and this separate clean lab. A1 unattended remains the earlier empty A9 lab `pr333-bb2f-a9e` PASS. A1 invalid refusals remain the earlier a9e PASS.
