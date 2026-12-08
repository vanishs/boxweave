# Build, installation and recovery

Use [Develop BoxWeave](../../../../docs/development/README.md), [CI developer tools](../../../../docs/development/CI_DEVELOPER_TOOLS.md), [installer guide](../../../../docs/getting-started/MANUAL_INSTALL.md) and [nesting](../../../../docs/design/NESTING.md) as current authority.

## Choose the actual proof

For source-only changes, use the appropriate direct test or Make group; a missing optional utility is not a reason to rebuild the entire environment. Before Go work compare go.mod with the available toolchain and check CGO prerequisites. For a clean local candidate follow the developer guide's existing build recipe, binding VERSION, commit and actual binary digest; verify build-info. A dirty build is not an exact committed candidate. Prefer an isolated output path, not overwriting an installed controller. Existing ci_native_build.py profiles may help when the actual Linux/Go/CGO prerequisites are met; they produce development inputs, not released artifacts.

For installed/native assertions use an owned suitable lab host or nested Box with actual nesting and independent Incus/Root lifecycle prerequisites. Verify which controller owns the target. Do not infer inner privileges from the outer controller or modify the outer host. When the environment lacks required tools or capability, continue independent source work and retain the exact native evidence gap; do not manufacture a host or native PASS.

## Install, upgrade and interrupted work

Use the current matching source installer wrapper and verified candidate for fresh installation; use the supported reviewed upgrade route for an existing installation. Read actual help, candidate version/build/digest, project and current installed state. Keep the original reviewed plan and exact candidate. Do not use fresh install, deletion or downgrade to repair a blocked upgrade. Consult current upgrade status/resume guidance on interruption; no blind repeat or substitute target. Preserve local approval requirements and separate release authority.

After activation observe actual installed build and authenticated client; rediscover tools if needed. Tool presence, a local build, local Doctor or controller reachability alone is not native/remote acceptance. Prefer relevant existing acceptance scripts. When a new feature introduces an assertion that no current fixture covers, add a focused regression or extend the existing test harness; avoid duplicating the installer or building a second general-purpose harness. A new test does not confer new runtime authority or replace existing required acceptance.

P3 reused a non-nesting research Box with Git/Python, Go 1.22.2 and no Make or Incus; source required Go 1.26.10 at the measured revision. It was suitable for BDH source checks and real MCP file operations, not current Go/native installation. This is an example of capability-relative selection, not a fixed profile or version allowlist.
