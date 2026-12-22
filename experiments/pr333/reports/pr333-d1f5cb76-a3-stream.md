---
cursor:
  subagentId: "bc-114c4ef2-8175-586b-82ae-04752c3c76b3"
---

# PR #333 A3 established ordinary-LAN stream on d1f5cb76

HEAD `d1f5cb76c3268ced87fc08b10eb4992e11df0924`. Nested lab `pr333-d1f5-a3w` UUID `962448d8-4ce4-49bf-bf08-e7ae7d64e77e`. Installed binary `95fad942172689cc3c7d61ec456af1a262093204ca5f42ee8ea3a90031f24f65`, commit `d1f5cb76…`, version 1.8.13, protocol `scoped-lan-v1`. Helper `/root/pr333/pr333_d1f5_a3_stream.py` hash `2ce2bbb271391dd4a5ed227fafc6ac172543d7f23557dc3b466ea8363f779fea` mode 755. Current `lan_installed_https.py` hash `f6931e89dc271b23f8bb3d9e58677be24f44d1a3033bfa9b4b252cd8b7789c6c`. Pin `5265642f0abc7c4c1ee13b38de0f037c20b5d0bac27493762fef5c0d58f2a3ac`. Guest `pr333-d1f5-a3g` UUID `4d8599c9-17c9-4cf1-b1fb-dae51ffa9c65` IPv4 `10.140.137.68`. Sibling `pr333-d1f5-a3s` UUID `78cdabd2-94b5-41e0-8c0f-6e59206f3eae` IPv4 `10.140.137.110`. Ordinary LAN `192.168.254.2:8443`. Tools: conntrack v1.4.8, tcpdump 4.99.4. PR remains draft.

bb2f0294 binary `e146e948…` FAIL on original `2c00e4c9…` is not credited as d1f5 proof.

## Inventory before this retest

L0 host READY_OBSERVED, owned 126. No VERIFYING/ADMITTED/DISPATCHING except the later stream original. UNKNOWN `9a7503d4727b03d5a5c74481bcc4839d` remains locked, claim RETAINED, native `ea018bc0-702b-453d-8e25-27f6f51c3b2d`. Other historical UNKNOWN rows were left parked. Fresh d1f5 install originals were already SUCCEEDED, including token `d497c6338d6f9832dd02b8857b55c3d9`. HTTPS serve `b54e84d90e7647c325bd78386c884529` SUCCEEDED, `PR333_A3_HTTPS_SERVE=PASS`.

## Stream run

L0 exec `6c98e75543f69c558060dccad4496c98` guest exit 1. Helper printed `PR333_A3_STREAM=FAIL` because it polled the sibling log before `STREAM_COMPLETE`. That helper line is not the packet verdict.

- Nested guest create `495e69d3266844868bf7a82e05e3ab23`, ready `2404dd25755101d6971088dc5e0efb78`.
- Nested sibling create `af14cfba2a8a5ee4a3763bc0824ff937`, ready `be60348cd409d7a50d0a79cb454d06b6`.
- Baseline before disable: guest 15, L1 15, sibling 15 STREAM_READ rows.
- Disable request ns `1797899748819643573`. Nested original `5452356e625828e628074042c09be8e0` SUCCEEDED, created `1797899748891407126`, confirmed `1797899749865086614`, native `f79eea5d-909b-4674-bbcc-0d53db7781a9`.
- After disable, expanded guest NIC `security.acls.default.egress.action` was `reject`.
- Conntrack helper inventory `-s 10.140.137.68` was taken before streams started and immediately after disable. Both files hash `8648d57f0408074ff3522cd5301ec8503de210fdc3f085b898ff10acc2abb301` and show 0 flows. That before snapshot is pre-stream, so it is not a live-flow baseline. After disable the guest original-direction inventory was empty.
- Fresh guest deny `06c47a0e05ce96bcc31044939e923da8` exit 0 `TCP_UNREACHABLE`.
- L1 allow during off exit 0 `PINNED_HTTPS_OK`.
- Re-enable original `8316bce1cd6aedad948d4dee75cc9422` SUCCEEDED. Restore `e8f3f386bf23d4c0c100a263e85e0f90` `PINNED_HTTPS_OK`. Guest NIC egress later `allow`.
- L1 STREAM_COMPLETE 360. Sibling live log later STREAM_COMPLETE 360, last seq 359 at server `1797899834590071501`. Guest STREAM_INTERRUPTED seq 25 at `1797899753826239606` TimeoutError. Server STREAM_WRITE 747. Guest STREAM_WRITE_ERROR `45f60b65…` at `1797899750322822684` SSLEOFError.

## Delivery after confirmation

Guest STREAM_READ after confirm: **0**. Last guest read seq 24, server `1797899749821695677`, 43.4 ms before confirm. Server wrote guest seq 25 at `1797899750072158685`, after confirm. Guest never recorded that frame.

Raw guest reads with server timestamps after disable request and before confirm: seq 20–24, five rows. Those frames were generated before confirmed disable.

Capture `/root/pr333/a3-stream-d1f5.pcap` SHA `a2a75d80ed22b0c2c4ea73dbad780d4f35207ecdab30ab2ec2acdcec5d7f1997`, 1566 lines. SNATed client ports: L1 `34006`, guest `48106`, sibling `35434`. Guest port last payload before confirm at `1797899749.821759`. After confirm, one payload `192.168.254.2.8443 > 192.168.254.1.48106` length 78 at `1797899750.072309`, then RST from `48106` at `1797899750.072375`. No later guest-port payloads. L1 and sibling ports continued. Capture is on `s25s6host` after SNAT, so the RST source is the L1 ordinary-LAN address, not a guest-bridge observation.

Logs: `/root/pr333/a3-stream-d1f5/{guest-stream.log,sibling-stream.log,l1-stream.log,server.log,capture.txt,conntrack-before.txt,conntrack-after.txt}`. Guest log SHA `796625ba5ec456f5019f2dce9d99dc492d799db2fb3f2bd111636182bd72ff71`. Sibling log SHA `f825f680f70178effec181b4bd77f43005d40781641c0f5e709657acdad3c92a`. Server log SHA `2b33cb59d797a2c0116efe12385bcacd175b1c4f1e02529245156f8d81132034`. L1 log SHA `f540a08bc3b1af7ab0162f82464946186de3147f98ce01ee6463b4a58db7d52b`.

Inspect originals: live sibling complete `277ecd7efed837db2bdc77174b692f62` / nested `482f8a21319102619808dce0cf46528f` and confirm `6b33fe43e16022155d7b31bb8b0ba448`; guest packets `9baa8700a0c0ead736d91d1d5a6c695e`; sibling copy `6a13b622d9e7ddb655b568e84fb1f37a`.

## Source checks on this checkout

`TestLANDisableOriginal`, `TestLANDisableFlowScope` success/overlap/wrong-source/missing-summary/truncated/drift/delete-error/remaining/empty, and `TestS5A2DomainProofMatrix/disable_needs_flow_evidence` PASS. CI on `d1f5cb76`: 58 checks, 50 success, 8 skipped, 0 fail.

## Verdict

A3 established ordinary-LAN IPv4 HTTPS stream on this pinned d1f5 build is **PASS** from observed guest reads, sibling completion, L1 control, fresh denial and restored HTTPS. After confirmed disable the guest recorded zero new STREAM_READ rows while L1 and sibling completed. The helper FAIL line records only the early sibling poll. One post-confirm SNATed payload toward the guest port was followed immediately by RST and did not become a guest STREAM_READ. Remaining IPv4 rows are in `internal/pr333-d1f5cb76-a3-remaining.md`. Routed IPv6 is in `internal/pr333-d1f5cb76-a3-ipv6.md`. Public IPv4 WAN and public IPv6 upstream remain separate.
