# Connect an MCP client to BoxWeave

[Quick start](QUICK_START.md) · [Installation and maintenance](MANUAL_INSTALL.md) · [Use Boxes](USE_BOXWEAVE.md)

This is the shared connection guide for using BoxWeave for your projects or testing BoxWeave itself. Start with a working installed controller. Its default local endpoint is **`http://127.0.0.1:18650/mcp`**, reachable only in that host's network namespace. The host may be a physical server, VM or independent nested Box. Use the actual listener reported by your installation if it differs.

## Choose how to connect

| Client location / goal | Connection | Authentication |
| --- | --- | --- |
| On the controller's own host | Local HTTP, no exposure | Bearer token |
| Local CLI on another machine with approved SSH access | SSH local port forwarding, no public MCP listener | Bearer token |
| Client on an approved private network | Private HTTPS proxy, e.g. Tailscale Serve | Bearer or compatible OAuth |
| Temporary remote/cloud client test | Cloudflare Quick Tunnel, temporary HTTPS URL | OAuth, or Bearer if client supports it |
| Long-lived remote/cloud client | Named Cloudflare Tunnel or existing HTTPS reverse proxy | OAuth, or Bearer if client supports it |

Use the least exposure needed. A cloud-hosted client does not share your host's loopback or private network; a desktop/CLI client may. An eligible private MCP tunnel offered by a client platform is also an option if supported by that client and deployment (see its documentation); it is not a BoxWeave dependency.

On the controller's own host, verify the [installed service](MANUAL_INSTALL.md#4-verify-installation) first. These examples assume the standard dedicated service account and default port. All token/OAuth commands run **on that controller's host**, not its parent or the client machine.

```sh
PROJECT="user-$(id -u boxweave)"
sudo systemctl is-active boxweave
curl -sS -o /dev/null -w 'HTTP %{http_code}\n' -X POST http://127.0.0.1:18650/mcp
```

Expected anonymous response is HTTP 401. This proves listener and authentication denial only, not a working authenticated client.

## Local or private Bearer connection

In a trusted local operator terminal, create a separate management token (record its ID and expiry privately):

```sh
PROJECT="user-$(id -u boxweave)"
sudo runuser -u boxweave -- /usr/local/bin/boxweave token-create -project "$PROJECT"
```

Use the returned token in your client's protected credential store or environment. Configure Streamable HTTP, the full MCP URL and the Authorization Bearer header. The token is printed once; do not paste it into an Agent prompt, shared terminal log, Git or public URL. An independently authorized credential grants full management of this controller's owned resources. Keep the secret out of command history and visible process arguments where possible.

For an existing approved SSH login to the controller host, run this on the **client machine** and leave the forwarding session open:

```sh
ssh -N -L 127.0.0.1:18651:127.0.0.1:18650 operator@your-host
```

The client's MCP URL is then `http://127.0.0.1:18651/mcp`. This optional transport uses the existing operator SSH access, not a BoxWeave SSH dependency or an exposed Incus socket. It is not directly usable by a cloud client that cannot reach the client machine.

If both hosts are in a permitted private Tailscale network, [Tailscale Serve](https://tailscale.com/docs/features/tailscale-serve) can serve HTTPS privately from the local HTTP listener. Follow the provider's installation, sign-in and tailnet access-policy instructions; on the controller host, a supported Serve command is `tailscale serve http://127.0.0.1:18650`. Use the reported HTTPS hostname plus /mcp from an authorized tailnet client. Do not enable public Funnel unless separately intended and authorized. Actual client/proxy compatibility must be checked.

## Remote HTTPS — Cloudflare Quick Tunnel

Use this for a temporary, authorized test. It needs no domain or Cloudflare account. Install cloudflared using the [official OS-specific downloads](https://developers.cloudflare.com/tunnel/downloads/) or package repository. Run on the host of the controller you want to connect to:

```sh
cloudflared --version
cloudflared tunnel --url http://127.0.0.1:18650
```

Keep that process running. Copy the actual HTTPS trycloudflare.com origin printed by cloudflared. Go to [configure OAuth](#configure-oauth) if your client uses browser authorization, then [verify the connection](#verify-the-connection).

Quick Tunnel addresses change when recreated, are Internet reachable, and have service limits/no uptime guarantee. They do not support SSE; BoxWeave's ordinary stateless JSON Streamable HTTP calls do not require SSE, but clients must still be tested. A random URL is not a credential. Keep the original loopback listener and BoxWeave authentication. Do not add interactive tunnel login challenges that the chosen MCP client cannot complete. If an existing cloudflared configuration conflicts with Quick Tunnel, use a separate supported configuration/environment or a named tunnel; do not disrupt another service. See [Cloudflare Quick Tunnel documentation](https://developers.cloudflare.com/tunnel/get-started/quick-tunnels/).

## Remote HTTPS — named Cloudflare Tunnel

For a stable URL, use a Cloudflare account with a domain you control, added to Cloudflare, and a hostname such as boxweave.example.com. In the [Cloudflare tunnel dashboard](https://dash.cloudflare.com/):

1. Create a tunnel in Networking > Tunnels (menu names may change).
2. Install cloudflared on the controller host and use the dashboard's OS-specific connector installation/run command. Treat the tunnel token as a secret. Use a dedicated tunnel for this deployment or an existing authorized connector with the correct network access. Do not replace another running connector blindly.
3. Add a published application route for the chosen hostname, with service URL `http://127.0.0.1:18650`. Route the **whole hostname**, not only /mcp; OAuth needs other paths. Leave path rewriting and HTTP Host overrides off unless specifically required and verified. The connector must run where its loopback reaches this controller.
4. Check that the connector is healthy and DNS/TLS resolves the intended hostname. Configure BoxWeave OAuth with that HTTPS origin if needed.

See the [remotely managed tunnel guide](https://developers.cloudflare.com/cloudflare-one/networks/connectors/cloudflare-tunnel/get-started/create-remote-tunnel/). For operators preferring local configuration, the [locally managed tunnel guide](https://developers.cloudflare.com/tunnel/features/locally-managed-tunnels/create-local-tunnel/) describes creating a named tunnel, its credential file, ingress, DNS route and service operation. Use an ingress hostname mapped to the same local HTTP service; preserve the credential file and include the default unmatched-route rejection. A named tunnel is not inherently private: review external access policy and retain BoxWeave authentication. If an extra access gateway is required, use one compatible with the chosen MCP client and OAuth flow; never bypass an actual access refusal.

## Other HTTPS reverse proxies

Use a trusted operator-managed reverse proxy (such as Caddy, Nginx or an existing HTTPS gateway) if it suits your deployment. Configure a dedicated HTTPS hostname and valid certificate, and forward the whole origin to `http://127.0.0.1:18650` on the same controller host. Preserve HTTP methods, paths, query strings, headers needed by the supported MCP/OAuth flow, and the original public Host/Origin for browser authorization. Preserve the Authorization header; avoid logging request bodies, credentials, or caching authenticated/authorization responses. Check request size limits, timeouts, Origin handling, and actual client compatibility. Do not disable SDK protection to fix a proxy error.

For example, on a host where the operator already runs Caddy, a dedicated site block is:

```caddyfile
boxweave.example.com {
    reverse_proxy 127.0.0.1:18650
}
```

Replace the hostname with your authorized DNS name; ensure correct DNS and certificate issuance and approved HTTPS reachability. Follow [Caddy reverse proxy](https://caddyserver.com/docs/caddyfile/directives/reverse_proxy) and [automatic HTTPS](https://caddyserver.com/docs/automatic-https) instructions for installation, configuration validation and reload. This is an optional external operator service, not an installed BoxWeave component. A proxy running in a different container or namespace cannot use its own loopback as the controller's origin.

## Configure OAuth

Skip this for Bearer-only connections. OAuth is BoxWeave's embedded authorization service, independent of the tunnel provider. In a trusted operator terminal, use the actual public HTTPS **origin** without /mcp, trailing slash, port, query, path or userinfo. The MCP client URL is that origin followed by /mcp.

```sh
PROJECT="user-$(id -u boxweave)"
sudo runuser -u boxweave -- /usr/local/bin/boxweave oauth-status -project "$PROJECT"
# Only when PasswordConfigured is false:
sudo runuser -u boxweave -- /usr/local/bin/boxweave oauth-setup -project "$PROJECT"
PUBLIC_ORIGIN="https://your-actual-host.example"
sudo runuser -u boxweave -- /usr/local/bin/boxweave oauth-set-origin -project "$PROJECT" -public-origin "$PUBLIC_ORIGIN"
sudo runuser -u boxweave -- /usr/local/bin/boxweave oauth-status -project "$PROJECT"
```

Replace the placeholder with the actual tunnel or proxy origin. Set a private approval password of at least 16 characters at the interactive prompt; never put it in command arguments or prompts. Preserve an existing configured password unless intentionally changing it. The guided installer can perform this configuration too. If you deferred OAuth or it failed after a completed installation, continue with these commands rather than reinstalling.

The proxy needs /mcp, /.well-known/oauth-protected-resource/mcp, /.well-known/oauth-authorization-server, /register, /authorize and /token on the same HTTPS origin. The current embedded server uses dynamic client registration, authorization code + PKCE and refresh; the client must support its actual flow. A browser's approval authorizes an independently revocable full-management credential for owned resources, not a restricted viewer role.

If the temporary tunnel URL changes, set the new origin, update the client endpoint and reauthorize as needed; old pending OAuth flows are invalidated. Do not reset the password solely to change the origin.

## Register the client

Use the connection URL selected above, not just the bare HTTPS domain. For a local/private Bearer client, configure a protected Bearer credential. For a remote OAuth client, complete its supported browser login on the exact origin.

- **Codex:** use its [MCP guide](https://developers.openai.com/codex/mcp). For an OAuth-capable remote endpoint: `codex mcp add boxweave --url https://your-actual-host.example/mcp`, then `codex mcp login boxweave` if needed and `codex mcp list`. For a local Bearer endpoint, use its HTTP MCP configuration with the URL and `bearer_token_env_var` referencing a protected environment variable (not the token itself).
- **Claude Code:** use its [MCP guide](https://code.claude.com/docs/en/mcp). For remote OAuth: `claude mcp add --transport http boxweave https://your-actual-host.example/mcp`; use /mcp in Claude Code to authenticate as needed. For Bearer, configure HTTP headers using protected environment-variable expansion as supported by your client. Do not commit credentials to .mcp.json.
- **ChatGPT:** if the account/workspace permits custom remote MCP, follow the [current custom MCP setup instructions](https://help.openai.com/en/articles/12584461-connecting-custom-mcp-servers-in-chatgpt). In the current Plugins UI, select the plus button and Add custom MCP server (older eligible workspaces may use Apps > Create). Name the connection, enter the full HTTPS endpoint, select the supported OAuth option, review the risk warning and create the plugin. Complete browser authorization on the correct BoxWeave domain and inspect discovered tools. Feature availability, UI and tool approvals are client-controlled. A localhost URL is not directly reachable by a remote ChatGPT client. A supported private [Secure MCP Tunnel](https://developers.openai.com/api/docs/guides/secure-mcp-tunnels) may be an alternative where available; check the current Help Center instructions and its actual compatibility.

### Local Bearer configuration examples

Set BOXWEAVE_MCP_TOKEN through a trusted secret store or private environment before launching the client; the examples reference the variable, not its value. Use the selected connection URL (change the port for SSH forwarding). Merge only the relevant server entry into your existing configuration.

For Codex, in the client configuration TOML:

```toml
[mcp_servers.boxweave]
url = "http://127.0.0.1:18650/mcp"
bearer_token_env_var = "BOXWEAVE_MCP_TOKEN"
```

For Claude Code, in a supported MCP JSON configuration:

```json
{
  "mcpServers": {
    "boxweave": {
      "type": "http",
      "url": "http://127.0.0.1:18650/mcp",
      "headers": {
        "Authorization": "Bearer ${BOXWEAVE_MCP_TOKEN}"
      }
    }
  }
}
```

Use the client's actual configuration scope and confirm that its environment-variable handling supports this entry. Do not overwrite existing unrelated configuration.

Other clients may use their normal Streamable HTTP configuration. These are configuration examples, not blanket compatibility certifications. Respect the client's own permission and approval behavior.

## Verify the connection

For remote HTTPS, run from the intended reachable network. Set PUBLIC_ORIGIN here to the actual HTTPS origin (also for Bearer-only clients):

```sh
PUBLIC_ORIGIN="https://your-actual-host.example"
curl -sS -o /dev/null -w 'HTTP %{http_code}\n' -X POST "$PUBLIC_ORIGIN/mcp"
# If OAuth is enabled:
curl -fsS "$PUBLIC_ORIGIN/.well-known/oauth-protected-resource/mcp" | python3 -m json.tool
curl -fsS "$PUBLIC_ORIGIN/.well-known/oauth-authorization-server" | python3 -m json.tool
```

The anonymous MCP response should be 401, and OAuth metadata should identify the exact configured origin and resource. Then authenticate in the actual client, discover tools and ask it to call host_status and box_list. Verify the intended controller, its version and owned resources. An active tunnel, successful browser authorization or anonymous 401 alone is not an authenticated tool test. Local CLI inventory and a successful generic MCP SDK probe do not certify an actual ChatGPT, Codex or Claude Code session. The embedded authorization server advertises refresh-token grant support and issues rotating refresh credentials without application scopes; client-specific renewal behavior must be verified in that client. Do not add a requested scope or change authorization policy merely to satisfy a generic provider setup example. The [first Box exercise](QUICK_START.md#4-create-your-first-box) completes the basic workload test.

| Symptom | Check |
| --- | --- |
| Local connection refused | Service status, listener and [Doctor/Recover](../process/DOCTOR_RECOVER.md) |
| Remote DNS, TLS, 502/503 or timeout | Actual hostname, connector/proxy health, target host namespace and local listener |
| MCP 404/405 or discovery fails | Full /mcp URL, supported method/transport, whole-origin routing |
| OAuth metadata/redirect/approval fails | Exact issuer origin, HTTPS certificate, Host/Origin, client callback and supported OAuth flow |
| Local Doctor or install reports ready but public OAuth metadata returns 403 | Inspect local oauth-status: origin and approval password are independent prerequisites. Check the exact intended public Host and Origin; a configured origin alone does not enable OAuth. Retain existing protection and credentials. |
| Authorization denied | Credential expiry/revocation, correct controller, actual client policy; reauthorize only if appropriate |
| After upgrade, stale tools | [Client refresh](../process/VERSIONING.md#mcp-client-refresh-after-upgrade) and actual discovery |

Doctor's OAuth observation is configuration-only. Even when both prerequisites are present, verify the actual endpoint and the intended client's authenticated read separately. A rejected client dispatch without an ingress/Operation receipt is not evidence of failed BoxWeave authentication.

## End or change access

Stop a temporary tunnel or remove the exact authorized route when no longer needed. Remove the client connection. On the controller host, revoke the exact token or OAuth grant when its access should end. Check the installed command's help first: Stable v1.1.0 supports exact token revocation and the legacy OAuth grant list, but not the newer paged credential inventory. The following commands work with that baseline:

```sh
# Replace IDs with the exact records you intend to revoke.
sudo runuser -u boxweave -- /usr/local/bin/boxweave token-revoke -project "$PROJECT" -id TOKEN_ID
sudo runuser -u boxweave -- /usr/local/bin/boxweave oauth-list-grants -project "$PROJECT"
sudo runuser -u boxweave -- /usr/local/bin/boxweave oauth-revoke-grant -project "$PROJECT" -id GRANT_ID
# Optional: disable OAuth when no OAuth clients need it.
sudo runuser -u boxweave -- /usr/local/bin/boxweave oauth-disable -project "$PROJECT"
```

Closing a tunnel or disabling OAuth is not a substitute for revoking an individual credential where needed. Revocation does not undo an admitted operation; use the original Operation receipt for recovery. Do not expose the native Incus socket, outer-layer credentials or unauthenticated management. See [security](../design/SECURITY.md) and [MCP binding contract](../design/MCP_BINDING.md).

### Local credential inventory and unused client registrations

The newer paged inventory is not available in Stable v1.1.0. Use the following only on a build whose command help advertises these commands and flags:

```sh
sudo runuser -u boxweave -- /usr/local/bin/boxweave token-list -project "$PROJECT"
sudo runuser -u boxweave -- /usr/local/bin/boxweave oauth-list-grants -project "$PROJECT" -limit 100
```

On releases containing the paged credential inventory, `token-list` lists ordinary Bearer records, `oauth-list-clients` lists registered client IDs and reference counts, and `oauth-list-grants -limit 100` lists grant IDs and actual access/refresh validity at the observation time. Each page has at most 100 items; pass the returned `next_after` with `-after` to continue (keep the same command and limit). Inventory is ordered by ID and may change between pages. No raw tokens, credential digests or approval secrets are returned. The no-flag legacy `oauth-list-grants` remains a newest-100 array with historical epoch/revocation-based Active semantics; use the new page mode for complete inventory and validity.

A registered client is not an authorized grant. `oauth-list-clients` reports the current registration capacity and whether the exact client has retained grants or live consent/code references. If an abandoned registration is unused and you intend to remove it, review its exact ID locally, then use:

```sh
sudo runuser -u boxweave -- /usr/local/bin/boxweave oauth-list-clients -project "$PROJECT"
sudo runuser -u boxweave -- /usr/local/bin/boxweave oauth-remove-unused-client -project "$PROJECT" -id CLIENT_ID -approve-local
```

The removal transaction rechecks references. Any retained grant (even revoked/expired) or live authorization flow blocks removal. Only expired pending/code records for the selected unused client may be removed with it. A removed registration cannot authorize a new flow; the client must register again. This is not credential revocation or history deletion. At the 200-registration bound, a capacity refusal differs from a transient rate limit; inspect the local inventory rather than repeatedly retrying. Do not edit SQLite to reclaim grant-associated registrations. DCR remains supported; CIMD is not advertised or implemented by this change.
