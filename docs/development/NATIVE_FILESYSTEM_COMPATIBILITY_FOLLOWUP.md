# Native file compatibility follow-up

Base: RC16 / 086d650d4c9f9d6c8d36b3dde5779ee276100944. Owner reported STOPPED list/read refusal on Incus 7.7/Btrfs after an upgrade from 7.6.

## Evidence and scope
- Authenticated RC16 host status reported Incus 7.7, Btrfs default pool, ready controller. Disposable rc16-smoke remained Stopped. Native instance had one owned root disk and NIC.
- Running file list/read succeeded; the same stopped file and unrelated /etc/hostname, stat and list returned SAFE_NATIVE_PREFLIGHT_DENIED. Search returned incomplete directory_unavailable.
- Owner independently ran read-only Incus CLI as the restricted boxweave OS user: file list rc16-smoke/var/tmp succeeded, file pull returned RC16_INCUS77_OFFLINE_OK, and instance stayed STOPPED. This establishes native list/read, not installed candidate write/transfer or all driver/version combinations.
- Original PR #202 restricted installed witness covered 7.7/dir. Do not reinterpret that historical evidence as a permanent version/driver requirement.

## Implemented candidate
Use the shared CompatibleIncusVersion baseline (7.5+) and observed exact ready root pool with nonempty driver. Actual bounded, confined native SFTP admission remains required. Compare observed server version and pool driver across session rechecks as well as power/start/pool. No new endpoint, permission, schema or tool. Maintain rootfs-only ordinary container checks, identity, project confinement, original mutation claims, exclusive create and existing unsupported unsafe replacement/deletion.

## Related restrictions review and next acceptance
- Patch/minor versions and storage driver allowlists: same hard-coded predicate covered by this change. Unit eligibility is not native certification.
- Additional disks, custom raw.lxc, saved state, ephemeral instances, privileged instances and non-NIC devices: retain for now; stopped runtime mounts may differ from rootfs and isolation/semantics require separate investigation. Do not broaden from one rootfs witness.
- File payload, scan/depth, wire/time budgets: retain explicit bounded coverage and transfer workflows; assess measured usability rather than abolishing bounds. A search incomplete result must not imply absence. Generic native error labels should expose safe actionable reason where possible; separate follow-up.
- Storage quota verification: do not infer enforcement from a successful file read; not a compatibility whitelist for these operations.
- Historical purge 1 MiB receipt bound (#206) and noisy maintenance preview (#205) are separate deferred defects; do not combine destructive maintenance changes with this file candidate.

Acceptance before merge: run focused/full regression and actual restricted installed tests on 7.7/Btrfs (never-started and stopped-again list/stat/read/search, exclusive write with collision and readback, copy/transfer, power/ownership rechecks) and retain 7.7/dir regression. Exercise available supported 7.6 and patch-version candidates without asserting untested backend support. Keep unrelated drivers as eligible for native attempt, not certified. If a native operation fails, preserve original evidence and diagnose the specific backend; no implicit Box start, privilege change or host storage migration. 
