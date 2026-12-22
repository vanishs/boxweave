---
cursor:
  subagentId: "bc-114c4ef2-8175-586b-82ae-04752c3c76b3"
---

# PR #333 A4 installed checks on d1f5cb76

Owner comment `7934415378`. Product HEAD `d788c2e461c3901567138fafabc46fcab5601e9e`. Installed identity remains d1f5cb76 / nested binary `95fad942172689cc3c7d61ec456af1a262093204ca5f42ee8ea3a90031f24f65`. Lab `pr333-d1f5-a9e` UUID `0fbb0fda-a94b-4cb4-953f-9911b91402ea`. Receipt `/root/pr333/a6.receipt`. Nested lab Box was not rebooted. A7 parent was not rebooted.

Retained A2 pair: `pr333-d1f5-a2-a` `0bbd2ee1-37e0-4c4c-a6cf-2ed76fc08d9b` `10.136.199.147` and `pr333-d1f5-a2-b` `b60e5cbd-f4c4-4a05-945d-a299240a3333` `10.136.199.125`. Bridge `10.136.199.1`. Nested uplink `eth0` `10.249.1.9`.

Helper delivery L0 `8869915c30c06507a886affe50e2494e` / `d55f769fe1ed80931d2975b3a42a2fc0` / `7416830dc612615a791de395132b6761`. Hash verify L0 `f40a51ad603ada46e44f5d0abadb5d0f`, `0fdb7027312c308974522bfd718084cf` and `6839ef01636cea1322d16048a6b8fe90`.

## Host isolation

Helper `scripts/pr333_d1f5_a4_host.py` `e2cb67e6cc97b363719900a11e4419912955c68b109f98d71fb0504ad4417541`. L0 `67f504039216514e9471a812ec005048` guest exit 0 `PR333_A4_HOST_ISOLATION=PASS`. Host responder succeeded on loopback and bridge port 18090. Both Boxes denied TCP loopback, TCP bridge and UDP bridge. Nested wait_ready A `80419b4220c7a87bb9789bc3b90ba545`, B `964963171d9a5c3d1e6af4ef11f43679`. Nested IDs are not L0-visible.

## Extra address, IPv6, metadata and loopback Forward

Helper `scripts/pr333_d1f5_a4_forward.py` `09a8fdfed4828c5a939517d913f43d5d71d694c75e23ff46b08188e6cd0e05d1`. L0 `f2048d7f5d6ce45b7e4ebab13874cc7b` guest exit 0 `PR333_A4_FORWARD=PASS`. Dummy `pr333a4x` extra address `10.119.8.250` was confined to the nested lab and removed. Host IPv6 listener 18094 and metadata `169.254.169.254:80` were denied to both Boxes. Guest loopback HTTP 18092 marker `A4FWD`. Forward create nested `235130e378e251127541f22d41b42279`, delete `f1ea8385e34ddbc82d68fd90ba62bd9b`. Loopback Forward worked; bridge and owner/peer access on the bridge address were denied.

## Hairpin, alternate exit and permitted uplink client

Helper `scripts/pr333_d1f5_a4_hairpin.py` `6300a8c71ddab7623b658a85b872778f7a2ffd09792564d9465fa51851ff5ca8`. Delivery L0 `7416830dc612615a791de395132b6761`. Hash verify L0 `6839ef01636cea1322d16048a6b8fe90`. L0 `eeb85ca38f1aa54751920d15868ad119` guest exit 0 `PR333_A4_HAIRPIN=PASS`. Nested uplink Forward create `93726e2a83b593ae1e909318ceb94de3` on `10.249.1.9:18096`. Nested Host client succeeded. Owner and peer hairpin probes exited 7. Default IPv4 and IPv6 exits were both `eth0`. `PR333_A4_ALTERNATE_EXIT=PASS`. Delete nested `e11147e31618a7ad97b1e23e0f281ca6`. Nested IDs are not L0-visible.

## Cleanup

Post-A4/A11 inventory L0 `e622d78621ff5379e96eb157429b2311`: dummy absent; isolation pair Running; forwards 0; binary still `95fad942…`. Leftover Host listeners on 18090 and 18094 were stopped L0 `f0672e076545edb3bd1dad38e434baae`. Post-hairpin L0 `c4fc97524b8e1644f4204c38d019e656`: no A4 listen ports; hairpin port gone; pair still Running `10.136.199.147` / `10.136.199.125`; forwards 0.

## Verdict

A4 Host isolation, extra Host address, IPv6 Host listener, metadata, authorized loopback Forward, translated hairpin and single reviewed exit are **PASS** on d1f5cb76. Isolation pair retained.
