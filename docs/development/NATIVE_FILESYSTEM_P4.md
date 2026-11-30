# P4 transfer implementation and evidence (2026-11-29)

Candidate base: be15a84f845ef53de7e38ee68ffcf76e86a171ab (P3). P4.1 native bounded exclusive copy and verified destination digest; P4.2 fresh Schema 8 and reserved private stage; P4.3 25th MCP Tool and durable progress; P4.4 exact local range restart recovery, quota, expiry, cancellation, revocation and stage cleanup implemented. See P0 contract and current MCP contracts. No new download Tool or overwrite capability; no native atomic visibility or power-loss guarantee.

Evidence in the existing isolated development Box:
- Native focused race and local SFTP protocol: 239e9664fe935a31323570d6caeacef5, 9e098933487631415e32810170d33120, guest exit 0.
- State transfer and schema focused race: dab02d855aa24bc5f27c0455952715f8, 324c7b754decce58ca3d2a16108a11c5, guest exit 0. Includes 60% resume, Actor takeover, replay, overlap, capacity, expiration, cancellation, revocation, and reopened SQLite after full/partial/no-effect write.
- Go race short regression Control/State/Native/CLI: 08331cde911aa30570e25825ee67e3e0, guest exit 0.
- Final identity/progress focused race and 66 uninstall tests: 9a73506d4473997ab72b83975aebffcd, guest exit 0.
- Schema and retirement gate tests: 3a6b3392e16392f367a1dffd67c40db0, guest exit 0.

Not final installed acceptance: real restricted Incus copy/upload, fresh Schema 8 product install, controlled abrupt process/disk-full failure and final exact-head CI still require evidence. Existing Schema 7 service and database are not migrated or erased. P4.1-P4.4 candidate implementation is not an R5 PASS until these evidence gaps are resolved.
