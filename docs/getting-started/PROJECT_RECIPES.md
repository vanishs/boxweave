# Practical BoxWeave project recipes

[README](../../README.md) ([简体中文](../../README.zh-CN.md)) · [Quick start](QUICK_START.md) · [Connect a client](CONNECT_MCP.md) · [Usage guide](USE_BOXWEAVE.md)

Give your AI agent a goal, an authorized Linux environment and a way to
check the result. These recipes show how to use one persistent workspace
or several independent Boxes for real projects. They are examples of
ordinary Linux workloads, not built-in AI applications or background
scheduling services.

Start with a verified installation and an authenticated client. Use
[installed discovery and release compatibility](RELEASE_COMPATIBILITY.md)
to choose available tools. Host Shares and the TCP/UDP/Unix Endpoint
Forward examples are in the published Schema 10 lineage; device examples require v1.11.0 or later. Confirm installed discovery.

## 1. Keep one development workspace across sessions

**Useful for:** a personal coding environment, a package experiment, a
compiler or a test suite that you do not want to reinstall tomorrow.

> Find my existing development Box by its identity. If no suitable Box
> exists, create one. Prepare the project's dependencies, run its tests
> and report the actual exit code, relevant logs and Box UUID. Keep the
> workspace and tell me what changed.

- Start by listing owned Boxes and inspecting the selected environment.
  Use nonsecret project/role metadata when advertised by the installed
  server; verify the exact UUID.
- Let the agent use ordinary guest tools, the project's actual package
  manager and an approved Git access path. Do not assume client connector
  credentials are available inside the Box.
- Ask it to retain the workspace and any test results. Return to the same
  Box next session. Stopping preserves files, not live processes or shell
  variables.

**A useful result:** the exact Box identity, a reproducible command, its
actual exit code, and the location of retained files. A completed MCP
operation alone does not prove the guest test passed.

## 2. Preview a multi-Box application

**Useful for:** a frontend and API, an application with a database, or
a disposable integration test that should not disturb a development Box.

> Prepare separate app and database Boxes. Verify both services locally,
> grant only the required app-to-database Peer direction, and test the
> application connection. If I need a preview, create a loopback Host
> forward for the app, verify it from the Host, and report the endpoint.
> Keep the database private.

Start with private services. Peer access is denied by default and a grant
applies to an owned Box pair in one direction, not to one selected TCP
port. Internet access is a separate policy. For a browser preview use an
available Host loopback TCP listener and the actual guest listener. The
new Endpoint Forward contract can also allocate a private managed Unix
stream listener for a compatible Host client; no arbitrary Host pathname
is accepted. A separately approved SSH/private proxy or HTTPS route may
be necessary for a remote browser.

**A useful result:** passing application-level tests, the exact Peer and
forward identities where used, the verified preview endpoint, and an
explicit plan to revoke temporary access. Do not confuse the MCP URL with
the application URL. Remove the exact forward when no longer needed.

See [connect workloads](USE_BOXWEAVE.md#connect-workloads) and
[Endpoint Forward policy](../design/NETWORK.md#native-forwarding).

## 3. Work on a dataset without granting Host filesystem access

**Useful for:** preparing a report from a local dataset, reference files
or an approved source archive.

On a matching Layout v2 installation, ask the Host operator to publish
only the selected data into the intended Box generation's
[Host Shares](HOST_SHARES.md). For other releases, use a supported
file-transfer route. Never assume the MCP client has permission to read
arbitrary Host paths.

> Read the approved input from /mnt/shares in my analysis Box. Validate
> the input, process it using Python, save the report to a separate output
> directory and tell me how to retrieve the result. Leave the source
> unchanged.

The Box's share is read-only. Keep derived work in the guest root or on an
independent Volume. A bind mount may take time to converge, and existing
permissions still apply. Copying input into the guest makes another
copy; withdrawing publication cannot recall that copy.

**A useful result:** the input provenance, actual analysis result,
retained files and a verified delivery route. Only publish data you
intend that authorized workspace to read.

## 4. Test changes in a disposable environment

**Useful for:** comparing dependencies, running a headless browser
test, rehearsing a service change or reproducing a failure.

> Preserve my reference environment. Create a separate test Box from a
> suitable image or a stopped compatible source, run the baseline and
> changed tests, and report the difference. Keep the source and retain
> failure logs before cleaning up the test environment.

Prefer a private image or clone for reusable root environments. A clone
gets a new managed identity; do not assume network grants, Host Shares,
forwards or independent Volume attachments follow it. Use independent
test data and verified backups. Guest browser automation depends on the
installed browser and native runtime; BoxWeave does not provide a live
desktop or browser-specific tool API.

**A useful result:** two distinct environment identities, exact tested
versions and actual results. Use the [reuse and storage
guide](USE_BOXWEAVE.md#choose-the-right-storage-primitive) for data you
need to preserve.

## 5. Deliver a result to the right destination

**Useful for:** a build output, chart, PDF, data export or a portable
backup that needs to leave the workspace.

> Generate the output in my Box, check the file exists and record its
> digest. Seal it using the supported Artifact route. Tell me the size,
> SHA-256 and exact destination; do not claim it is on my laptop unless
> the delivery there was verified.

| Destination | Choose the appropriate mechanism |
| --- | --- |
| Keep working inside this Box | Retained root files or an independent Volume |
| Other owned workspace | Supported native copy or sealed Artifact transfer |
| Controller Host | Authorized Artifact local delivery where supported |
| Desktop, chat client or separate controller | A verified handoff appropriate to that recipient |

Host-local delivery is not a browser download or automatic cross-layer
copy. Follow [Artifact handoff](ARTIFACT_HANDOFF.md) for supported limits
and recipients. Root snapshots, independent Volume archives and controller
disaster recovery solve different problems.

**A useful result:** a verified file or archive, original operation and
artifact identities, digest and a clearly established destination.

## 6. Continue after an interrupted session

**Useful for:** a disconnected client, a long build or an uncertain
operation result.

> Resume my original Box and Operation. Check whether the operation
> completed, retrieve retained command output if available, and continue
> only from verified state. Do not create a duplicate environment or
> repeat an uncertain native effect.

Accepted operations have durable original IDs. Read the original and its
next action. For Exec, inspect the guest exit status independently of
operation settlement. If an effect is UNKNOWN, preserve the original, inspect it, and unlock
if later work must proceed. Use [supported recovery](../process/DOCTOR_RECOVER.md);
do not blindly replay it. Unrelated safe work may continue where the installed contract
allows it.

**A useful result:** the original operation, actual outcome and a
specific next action or remaining limitation, not a guessed success.

## 7. Connect a service to real hardware

Use a dedicated Box for a known serial adapter or storage/network lab.
Have the operator approve the exact source through the Project policy.
For an initial exercise, use the harmless null character device instead
of valuable storage or the management network.

> Identify my disposable test Box. With the operator's existing device
> grant, configure the approved device, wait for the original Operation,
> start the Box and demonstrate real guest I/O. Report the exit code,
> device configuration and any unresolved Operation. Stop and detach it
> after the exercise.

For a USB adapter that can be disconnected, select an optional hotplug
rule when appropriate. For a block device, arrange exclusive access and
verify identity before writes. For a physical NIC, preserve the Host
management route and verify a separate test subnet. Follow the
[device guide](DEVICES.md) for exact examples and cleanup.

## Choose one more capability when you need it

Start small. Add an independent Volume when data should outlive the root
environment, a separate Box when dependencies or lifecycles should be
independent, a Peer grant when services need to communicate, and a Host
forward only when an application needs that access. On an eligible
[nesting-capable environment](../design/NESTING.md), a Box can also host
a separately authenticated BoxWeave controller. See
[nested BoxWeave](NESTED_BOXWEAVE.md) for the user path and current limits.

The [MCP workflow examples](MCP_WORKFLOWS.md) provide concrete tool
sequences. The [product overview](../product/PRODUCT.md) explains when
BoxWeave is a good fit and when to choose a different isolation or
execution environment.
