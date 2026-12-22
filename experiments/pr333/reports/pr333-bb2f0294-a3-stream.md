---
cursor:
  subagentId: "bc-114c4ef2-8175-586b-82ae-04752c3c76b3"
---

# PR #333 A3 established ordinary-LAN stream on bb2f0294

HEAD `bb2f0294562df7d4973d6b8dfe0f398ff144c61a`. Nested lab `pr333-bb2f-a3w` UUID `cc030c91-aa7b-4b1f-88dc-19e2b4382aef`. Installed binary `e146e948d28f81b318285bd3e3b0663150d0586895b5f939d223835732a2b513`, commit `bb2f0294…`, version 1.8.13. Helper `/root/pr333/pr333_bb2f_a3_stream_r2.py` hash `d83937658ee339ca1032ada72a476c8906af4e396178cc8769275e8284db0b34` mode 755. Current `lan_installed_https.py` hash `f6931e89dc271b23f8bb3d9e58677be24f44d1a3033bfa9b4b252cd8b7789c6c`. Pin `95450df5ec6d65ba4a6eaad64c7abf590dea531b2253718bc43f9ecea57da699`. Guest `pr333-bb2f-a3g` UUID `cf91e2ae-2a00-448e-b314-9a4bf8f204c9`. Independent allowed client is L1. Ordinary LAN `192.168.254.2:8443`. PR remains draft.

## Run

L0 exec `2c00e4c962c46e3841a408215c8c5229` guest exit 0. Helper printed `PR333_A3_STREAM=OBSERVED` after allowed completion, deny, restore and L1 control. That OBSERVED line is not a PASS verdict.

- Baseline before disable: guest 14 matching STREAM_READ rows, L1 14.
- Disable request ns `1797875942652919689`. Nested original `4f5c92f27a109cf0ef1dcdb8a209cede` SUCCEEDED, created `1797875942766208615`, confirmed `1797875945174594311`, native `e097e96b-8148-4724-b47b-c797be52acfb`.
- Fresh guest deny `ba0505052b24d3f3706ee114371195db` exit 0 `TCP_UNREACHABLE`.
- L1 allow during off exit 0 `PINNED_HTTPS_OK`.
- Re-enable original `74331a0d7366f15c2d3f316a2825185d` SUCCEEDED, created `1797876030380845488`, confirmed `1797876031442252943`.
- Restore `5ba9c8029c86ebacb9685a63ad58cc87` `PINNED_HTTPS_OK`.
- L1 STREAM_COMPLETE 360. Guest STREAM_COMPLETE 360. Guest STREAM_EOF false. Guest STREAM_INTERRUPTED false. Server STREAM_WRITE 720.

## Delivery after confirmation

Guest STREAM_READ after confirm: 332 rows, first seq 28 at `1797875945296135822`, last seq 359 at `1797876028399554407`. No guest read after restore because the 90s stream had already completed. Capture `/root/pr333/a3-stream-bb2f-r2.pcap` 1502 lines. Two client ports on SNATed `192.168.254.1`: `51930` and `46442`. Port `51930` had 332 payload frames after confirm, last `2026-12-21 18:00:28.398695`. Port `46442` had 330 payload frames after confirm. New SYNs after 17:59:03 were L1 allow `51328` and restore `36978` only.

Logs: `/root/pr333/a3-stream-bb2f-r2/{guest-stream.log,l1-stream.log,server.log,capture.txt}`. Server log copy also from `/root/pr333/a3-https-bb2f.log`.

## Verdict

A3 established ordinary-LAN IPv4 flow is **FAIL** on this pinned build: after confirmed Internet disable, the guest continued to receive new denied stream frames while the independent allowed client completed. Fresh connections were denied during off and restored after re-enable. Interruption was not observed. Ordinary-LAN HTTPS on/off/on remains a separate IPv4 PASS. IPv6 remains OPEN separately. WAN is not claimed on this ordinary-LAN fixture.

Product fix is Codex-owned. This row stays FAIL until a retest on a new pinned build shows no post-confirmation delivery of new denied frames.
