---
cursor:
  subagentId: "bc-114c4ef2-8175-586b-82ae-04752c3c76b3"
---

# PR #333 A6 Peer retention across power on bb2f0294

HEAD `bb2f0294562df7d4973d6b8dfe0f398ff144c61a`. Nested lab `pr333-bb2f-l1a` UUID `a2a43477-96c8-4e8f-abf4-0e0ba15eb81c`. Installed binary `e146e948d28f81b318285bd3e3b0663150d0586895b5f939d223835732a2b513`, commit `bb2f0294…`. Helper `/root/pr333/pr333_bb2f_a6_peer_retain_r2.py` hash `a17a807b7af69e73776c76f027eceece0a5eb907358c137f4394e303da393093` mode 755. L0 exec `c106645308423ca67eb2997fd85fab90` guest exit 0 `PR333_BB2F_A6_PEER_RETAIN=PASS`.

Pair `pr333-bb2f-a5a` `e0b26642-8156-4718-9a8e-443ef19509b5` `10.101.185.249` and `pr333-bb2f-a5b` `0dd6b348-04c6-40e1-b53d-c54f7cf4be33` `10.101.185.240`. Regrant `f31e7f62606a1bd7abf877f1b1cca931` CONFIRMED.

Baseline A→B `3f66608d18782922230697fdfd64bc9b` `TCP_OK PEER-OK`. Reverse `67e1f353fb70bdc4b243331f8bb8e1fa` exit 7 TimeoutError.

Stop `0b031e9355dbf5449c010671974042e3`, start `437fb0d6b74c527aad51469f885cac64`, ready `086ffad7c3a3f4997f9c4d306aa6f282`. Grant remained CONFIRMED. A→B `d3ae1ad962a2d2acdd423513868b313e` `TCP_OK`. Reverse `b5d39044175f0ef8526270a49c6997c2` exit 7.

Restart `23443e129c4fde8fcc77f49dcbc810a2`, ready `a540ea126e72991c1a9a4192e56efe65`. Grant remained CONFIRMED. A→B `821c3807cdb1d7216d4d54b47ea81337` `TCP_OK`. Reverse `12759bb05f7fa33ea9177d461df0863a` exit 7.

Ordinary stop `5db39dac75227c98330458702fde2da3` then start `bb68cf16173d4fd4167f134d0daee90a`.

## Verdict

A6 Peer retention across ordinary stop/start and restart: **PASS** on bb2f0294. Ordinary pinned power, live Forward restart refusal, stop without claims and installed NIC drift were recorded earlier on this lab. TestPowerNICReadback remains separate source evidence.
