# Quick start — from Linux host to your first Box

[Back to README](../../README.md) · [Product overview](../product/PRODUCT.md) · [Detailed installation](MANUAL_INSTALL.md) · [Usage guide](USE_BOXWEAVE.md)

This guide starts with the common published installation workflow, then points to version-specific features. Choose an exact verified published release; see the [current stable record](../../CURRENT_STABLE_RELEASE.md) and [release compatibility](RELEASE_COMPATIBILITY.md). The default installer follows the [stable selector](../../V1_PUBLISHED_RELEASE), independently of the explicit tag used here. It assumes you control an approved Linux host, which may be an independent [nested Box](NESTED_BOXWEAVE.md). On Ubuntu 24.04, Ubuntu 26.04, Debian 12 and Debian 13 the installer can prepare missing Python 3, a current signed Incus package, storage, networking and the restricted service account after you approve that host plan. Other Linux hosts can still install BoxWeave when those prerequisites are already present. With a release containing the unified installer, the same verified script detects eligible existing controllers and reviews a forward upgrade; see [upgrade details](MANUAL_INSTALL.md#forward-only-controller-upgrade-new-baseline). Older release wrappers remain fresh-only.

**Existing installation?** The published Schema 10 / Layout v2 baseline is a clean-install boundary: do not use a v1.7.0 or earlier upgrade or downgrade route to cross it. Review the matching published compatibility and maintenance contract before touching any existing data.

Read [host preparation](MANUAL_INSTALL.md#1-prepare-the-host) before approving changes. On a first-wave host the installer prints a preparation plan when Python, Incus, storage or the service account is missing. Skip new-daemon initialization on an existing host. Installer targets are not the same as certified combinations. Nested lab install and uninstall proof exists for the four first-wave systems; physical-host certification remains separate.

## 1. Download and verify

Run on the Linux host in a new directory. systemd is required. On a first-wave host the installer can install missing Python 3 after you confirm. Replace the placeholder with the verified tag in the current stable record.

```sh
RELEASE=REPLACE_WITH_VERIFIED_TAG
mkdir "boxweave-${RELEASE}"
cd "boxweave-${RELEASE}"
BASE="https://github.com/vanishs/boxweave/releases/download/${RELEASE}"
curl -fL "$BASE/install.sh" -o install.sh
curl -fL "$BASE/SHA256SUMS" -o SHA256SUMS
sha256sum --ignore-missing -c SHA256SUMS
```

Proceed only if the checksum check reports install.sh OK. Release checksums check integrity against the published manifest; they are not an independent signature. Do not pipe a remote installer directly into a root shell.

## 2. Preview and install

No arguments prints help and changes nothing. For a published v1.8.0 or later
fresh install, review one LAN exit. If the main IPv4 and IPv6 default routes
select a single exit, the installer can use `--lan-uplink @default`
automatically. Review shared-exit protected ranges using the
[fresh installation guide](MANUAL_INSTALL.md#3-reviewed-fresh-installation).
Keep using the matching installer for published releases.

Interactive path, with the verified installer and RELEASE set:

```sh
sudo sh install.sh --plan --version "$RELEASE"
sudo sh install.sh --interactive --version "$RELEASE"
```

If the first plan is a host-preparation review, approve it. Guided mode then
continues into the controller installation review in the same process after
you type `PREPARE HOST`. Noninteractive host-preparation apply also continues
into that controller review. A later `--plan` remains valid.

Agent or other noninteractive path:

```sh
sudo sh install.sh --plan --version "$RELEASE"
# If the plan prints host_prep_sha256, apply that exact digest.
# Keep --version on this command; the installer then prints the controller review.
sudo sh install.sh --apply --confirm-host-prep-sha256 "$HOST_PREP_REVIEW" --version "$RELEASE"
# Then apply the controller digests from that review:
PROJECT="user-$(id -u boxweave)"
sudo sh install.sh --apply --project "$PROJECT" --version "$RELEASE" \
  --confirm-host-sha256 "$HOST_REVIEW" \
  --scoped-fresh-review-sha256 "$NATIVE_REVIEW"
```

Read the actual plan before approving changes; missing or conflicting prerequisites must be resolved rather than bypassed. The unified installer selects fresh installation or eligible forward upgrade from local evidence. Use `--fresh` or `--upgrade` to assert the intended path. It refuses unknown or interrupted installations rather than starting over. Pin `--version "$RELEASE"` to use the downloaded release; omitting it follows the current stable selector, not necessarily the version of the downloaded script. Guided fresh installation can offer optional OAuth. A noninteractive fresh apply can set `--public-origin` after install when an OAuth password is already configured; password setup remains a later local `oauth-setup`. Upgrade retains existing credentials. See [reviewed fresh installation](MANUAL_INSTALL.md#3-reviewed-fresh-installation), [forward upgrade](MANUAL_INSTALL.md#forward-only-controller-upgrade-new-baseline) and [original recovery](../process/DOCTOR_RECOVER.md#upgrade-interruption-before-candidate-publication).

## 3. Connect a client

Use the shared [MCP connection guide](CONNECT_MCP.md). It walks through the default local Bearer connection, SSH local and relay forwarding, private VPN access, account-free Cloudflare Quick Tunnel, dashboard or CLI named Tunnel, HTTPS proxies, OAuth password and origin configuration, and ChatGPT/Codex/Claude Code client setup. Choose the route that fits the actual client and network; no tunnel or OAuth is required for a local Bearer client.

Before creating a Box, verify [installation](MANUAL_INSTALL.md#4-verify-installation) and [authenticated connection](CONNECT_MCP.md#verify-the-connection).

## 4. Create your first Box

Ask your connected agent:

> Call host_status and box_list. Create a Box named hello-box, wait for readiness, run uname -a, and report the original command output and exit code. Keep the Box.

The usual sequence is `host_status` → `box_list` → `box_create` → `operation_get` → `box_wait_ready` → `box_exec` → `operation_output_get` (follow the original operations to completion). The installed schemas determine the exact arguments. A successful operation receipt is not itself a successful guest command.

## 5. Where next?

For a concrete sequence of typed MCP calls and safe example arguments, see [MCP workflow examples](MCP_WORKFLOWS.md). For a newer or older installed controller, compare [release compatibility](RELEASE_COMPATIBILITY.md) before assuming tool support.

Try the [practical project recipes](PROJECT_RECIPES.md) for a reusable development Box, a private application preview, a dataset workflow or artifact delivery. The [usage guide](USE_BOXWEAVE.md) explains the resource and tool choices. To run another controller inside a Box, see [nested BoxWeave](NESTED_BOXWEAVE.md). To modify BoxWeave itself, see the separate [developer guide](../development/README.md). If a request is interrupted, find its original receipt rather than submitting it again with a different key.

For hardware access beyond an ordinary Linux workspace, follow the optional [device passthrough guide](DEVICES.md). For sharing selected Host files, use [Host Shares](HOST_SHARES.md). Neither requires exposing a general Host administration API.

If installation or connection fails, start with the [verification steps](MANUAL_INSTALL.md#4-verify-installation) and [Doctor/Recover](../process/DOCTOR_RECOVER.md). An anonymous HTTP 401 proves authentication is required, not that your client is authorized.
