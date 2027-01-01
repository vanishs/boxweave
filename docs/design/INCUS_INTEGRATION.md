# Incus integration

Official typed Incus Go SDK APIs supply native instances, Exec, operations, files, images, snapshots, backups, custom volumes, logs, proxy devices, ACLs, networking and supported operator-granted device configuration. BoxWeave provides ownership and durable domain operations, not a second Incus implementation or generic API passthrough.

## Authority

Nonroot service user in incus, not incus-admin, uses /var/lib/incus/unix.socket.user. Require the restricted per-user Project, reviewed profile/bridge/pool, native extensions and exact owned UUID/incarnation. UseProject selects a Project, not authority. Native API authorization and packet isolation are distinct. Root/general maintenance of this controller's own host is not exposed as a product MCP administration API. Its host may itself be a Box; see [nesting](NESTING.md).

The [network contract](NETWORK.md#scoped-peer-v2-sole-current-v1-architecture) defines the current Scoped architecture and native guard/lifecycle boundary. See [security](SECURITY.md) for authority. Historical restricted TLS/global Scriptlet tests do not authorize changes to a shared or outer daemon. Independent lab administration follows the [development scope](../../AGENTS.md#development-autonomy).

## Dependencies and evidence

Reuse compatible initialized Incus. On Ubuntu 24.04/26.04 and Debian 12/13 the matching installer can prepare a signed current Incus package, initialize an empty daemon, and create the restricted service account after host-preparation approval. Exact reviewed native bootstrap/migration helpers remain separate CI and lab tools under their own restrictions; they are not a shared-daemon upgrade license. See [dependency lifecycle](../process/DEPENDENCY_LIFECYCLE.md) and [installation](../getting-started/MANUAL_INSTALL.md). The documented minimum is Incus 7.5+; 7.6 and 7.7 are observed test versions, and nested labs have also observed 7.8. Check extensions and actual behavior, not a guessed compatibility range. Ubuntu LTS default guest; image availability, download, quota, storage driver and nested kernel capability remain separate from controller readiness.

Verify native poststate and original UUID/ETag; a missing native Operation or transport error does not prove no effect. Separate actual guest exit from native terminal status. [go.mod](../../go.mod) pins the dependencies. [Acceptance](../verification/ACCEPTANCE.md) and [history](../history/README.md) retain original native authz, storage and network evidence.
