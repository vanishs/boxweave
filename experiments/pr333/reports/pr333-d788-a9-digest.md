---
cursor:
  subagentId: "bc-114c4ef2-8175-586b-82ae-04752c3c76b3"
---

# PR #333 A9 LAN digest recomputation on d1f5cb76 a3w

Owner comment `7934415378`. Installed d1f5cb76 / `95fad942172689cc3c7d61ec456af1a262093204ca5f42ee8ea3a90031f24f65`. Lab `pr333-d1f5-a3w` UUID `962448d8-4ce4-49bf-bf08-e7ae7d64e77e`. Product digest is `nativeLANRecord.digest()`: zero `Digest`, then `nativePrepareStateDigest("lan-boundary-v1", r)`.

Record `/var/lib/boxweave/scoped/lan-boundary.json` sha256 `3ebafabf9c6bff6adb38398f3c76fb1e480635bfedf1136ddce8044cba61e655` size 557. Stored digest `9d81e5190aa6aaa1347deb89e34127b5188b87209e61760bb211fbb8c44d488b`. Owner `incusbr-1001` Index 3 Group 31415. Uplink `s25s6host` Index 5 Group 31416 MAC `2a:2b:5f:f3:89:cb`. Protected `10.249.1.0/24` and `fd42:13bd:c9f1:24a3::/64`.

First helper `pr333_d788_a9_digest_recompute.py` hash `41c7ea3b0b747adaded93f15bf9c4426a20da35a740c3db5e804577e700a23f3`. Delivery commit L0 `4ea0dd4ee886c74df61fc357f6054ff6`. Hash L0 `077aab6df51e697982a3404b3c3cb375`. Run L0 `56eaab757dc3dce039ddd2acc0c08e73` guest exit 0 printed `MATCH True` and `RECOMPUTED` equal to the stored digest, but `OWNER None` / `UPLINKS None` because it looked at the top level. `INDEX_PLUS_ONE` stayed equal to the stored digest. Those index-sensitivity lines are not credited.

Corrected helper `/root/pr333/d788/pr333_d788_a9_digest_recompute_r2.py` hash `b7785263d36473efd4def16bb118508ef81cebaf2806a23fdcf159827cbc9382` mode 755. Commit L0 `700b2e96c73b8708c924f297de07d2da`. chmod L0 `f5b81cc6bc6dfd8d73280e6608b09282`. Run L0 `eb75f7702f69a529dde297bf1b153d1f` guest exit 0 `PR333_A9_DIGEST_RECOMPUTE=OBSERVED`:

- LIVE_OWNER_INDEX `incusbr-1001` 3
- LIVE_UPLINK_INDEX `s25s6host` 5
- INDEX_MATCH True
- RECOMPUTED `9d81e5190aa6aaa1347deb89e34127b5188b87209e61760bb211fbb8c44d488b`
- MATCH True
- LIVE_INDEX_RECOMPUTED same as stored
- INDEX_PLUS_ONE `f070907418897193d19e69394394d1fe171aa0b5b8b3bb531e518f408f1764b1`
- EXTRA_PROTECTED `192.0.2.0/24` `d5f8af6b71ef36fa3ce2ca7063b42592be1c3085014c92aabe070ef1877b3f1c`

Local Go recompute of the harvested record also MATCH True. Changing recorded uplink index to 6 recomputed `f0709074…`. Extra Protected prefix recomputed `d5f8af6b…`.

Earlier a9pub nested reboot changed live ifindex while the stored digest stayed. That remains an index-only observation: the digest includes recorded indexes, and live rebind after name/MAC match is the observed runtime behavior. This a3w run adds recomputation equivalence for the current recorded fields, including current live indexes that still match the record. The digest requirement is not waived.
