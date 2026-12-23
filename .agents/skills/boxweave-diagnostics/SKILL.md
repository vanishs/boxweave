---
name: boxweave-diagnostics
description: "Diagnose live BoxWeave controller or owned Box problems: readiness, operations, guest execution, capacity, storage, networking, connection or version mismatch; inspect before supported repair."
---

# Diagnose BoxWeave

Use for a runtime symptom, not ordinary workload setup, repository development, CI failure analysis or merely continuing a task. Diagnose the reported failure before changing anything; investigation alone is not authority to repair.

- Bind the affected controller and exact owned resource or original Operation. Reuse current observations. Select the relevant read-only evidence in [symptom routes](references/symptoms.md); distinguish a partial, historical or ledger-only observation from live verified state. Inspect the first failing layer, not every possible layer.
- On the fresh LAN baseline, inspect `LAN_CREATE_PREFLIGHT_UNVERIFIED` before retrying. Check the exact original, Root service log, reviewed bridge and uplink, live ports and Doctor kernel evidence. A preflight refusal occurs before quarantine. A later UNKNOWN requires original recovery. Table presence alone cannot prove packet isolation. Never flush nftables or reassign link groups as a diagnostic shortcut.
- For pending or uncertain effects, read the original receipt and actual guest outcome/output when relevant. A read timeout is not cancellation; UNKNOWN is uncertainty about an effect, not a resource state. Do not replay or start a competing effect merely to make progress. If later work is blocked, inspect the original, then unlock only that original when the installed contract supports it. Unlock retires protection; it does not settle or replay the original.
- For a material mismatch, distinguish version, client cache, unknown/optional observation and actual refusal using [scope and recovery](references/scope-and-recovery.md). Reuse known build and discovery; no routine version scan.
- Identify the proved cause or smallest remaining uncertainty. Offer a supported remedy only within the owner's actual authority and installed review requirements; verify its independent postcondition and retain original evidence. If no repair is required or possible, say so. Continue useful independent work.
- For nested Incus or child-start failures, read `host_status.native.host_apparmor`, Project nesting/lowlevel, and `box_get` AppArmor configuration. Keep `apparmor_parser` 243, unconfined-transition and BPF denials as original errors. Do not disable Host or ancestor AppArmor, and do not use unconfined or privileged guests. A deeper lab path needs explicit user confirmation.

This standalone skill does not require another skill, repository checkout, private host access or developer harness. When changing ordinary workload choices rather than diagnosing a symptom, use the product usage guidance if available. Optional existing-note tag: `skill.boxweave-diagnostics` + material evidence.
