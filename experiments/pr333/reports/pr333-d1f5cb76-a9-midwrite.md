---
cursor:
  subagentId: "bc-114c4ef2-8175-586b-82ae-04752c3c76b3"
---

# PR #333 A9 mid-write publication on d1f5cb76

HEAD `d1f5cb76c3268ced87fc08b10eb4992e11df0924`. Candidate binary `95fad942172689cc3c7d61ec456af1a262093204ca5f42ee8ea3a90031f24f65`. PR remains draft. UNKNOWN `9a7503d4727b03d5a5c74481bcc4839d` remains parked. Untracked helpers were not committed.

## Fresh empty v1.7.1 lab

Lab `pr333-d1f5-a9mw` UUID `5b842f30-7b6b-410d-bcd0-6aa5b1c15ea0`. Create L0 `1f7460cadfc34694b7ca699dd2781d00`. Nested setup L0 `f279f47f286afb15b52b96a36d852abc` `PR333_NESTED_HOST_SETUP=PASS`. Fetch L0 `5e3d891b5049cdd7422440d50e3d4acd`. Apply L0 `11edf14481bc9ce57fd1eaee32031d1c`. Candidate build L0 `c8e82eb3f6bd834088d0c0a842289700` `PR333_LAB_BUILD=PASS` binary `95fad942…`. Hash verify L0 `5745c5c1c5f18eed02467eead0c28a2d`. Post-resume `build-info` L0 `64ad493e1b8591349342c81d1ef1d1ce` commit `d1f5cb76` version 1.8.13.

## Mid-write hold and original resume

Helper `/root/pr333/pr333_d1f5_a9_publish_midwrite.py` hash `bfef7fa61cc8ed57ca467961aec3f8ba3a85d773ef5a4a20f0956d13e428a32e` mode 755. Delivery L0 `813d4cf478f3fbeda9471a62f6c94e51`. Hash/mode verify L0 `5745c5c1c5f18eed02467eead0c28a2d` and stat mode 493.

Run L0 `e78178cb1ca25ad8a54a751c0f8b2255` guest exit 0 native `6dcabbc6-e422-43a6-a833-ae3d209e8d2c` `PR333_A9_LAN_MIDWRITE_D1F5=PASS`:

- INSTALLED 1.7.1 commit `05448a92`. RECORD_BEFORE final False tmp False.
- Plan review `dd38d2f8304ad76f011ecaec847a7c7b42de7906774c14886a0f403ab07e6303`. lan_sha256 `b45faa5fc2ef715c149d6f360bebffe586cfaf7c21a399a99b786e1f3a4b5eb8`. Uplink eth0 Index 241. Protected unchanged. Target commit `d1f5cb76`.
- TMP_SEEN uid=0 mode=0o600 nlink=1 size=277 sha256 `d1d0d406ad7e94afb18645c106f18597ceb466cf4c8d22b8f78ee6f507111138` complete_json=False.
- STATUS_WHILE_FROZEN and STATUS_AFTER_INTERRUPT phase ACTIVATING.
- TMP_AFTER_KILL size 277 same sha. MIDWRITE_PREFIX True.
- Original `--upgrade-resume` COMPLETE. Installed 1.8.13 `d1f5cb76`. FINAL_SHA `7f84252243feeaca44d69e25d84a6a4b4a55f10ba97de44758b061db942c6669`.

The earlier a9pub hold observed a complete 552-byte tmp and remains the after-write/before-rename case. This run is the mid-write prefix.

## Verdict

| Case | Verdict |
| --- | --- |
| Mid-write publication prefix hold | PASS |
| Original resume after mid-write hold | PASS |
