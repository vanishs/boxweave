# Optional product Agent Skills

BoxWeave provides tools through MCP, not a mandatory Agent workflow. The [usage guide](USE_BOXWEAVE.md) and [MCP connection guide](CONNECT_MCP.md) remain sufficient for ordinary tool-enabled clients, including those without skill loading.

| Skill | Use when |
| --- | --- |
| [boxweave-usage](../../.agents/skills/boxweave-usage/SKILL.md) | Choosing or operating owned Linux workspaces for your own workload, understanding product capabilities, data and network choices. |
| [boxweave-diagnostics](../../.agents/skills/boxweave-diagnostics/SKILL.md) | Investigating a live controller, Box, operation, capacity, connectivity or version mismatch. |

Both are optional, independent canonical folders. Neither requires the other, BoxWeave source development or the BDH harness. For BoxWeave's own development use the [developer guide](../development/README.md).

## Use outside the source checkout

Choose a trusted immutable source commit (or verified release source) from the [repository](https://github.com/vanishs/boxweave) that contains the desired skill. Download the matching source archive and extract the complete `.agents/skills/boxweave-usage/` or `.agents/skills/boxweave-diagnostics/` folder, including its references. Import the desired folder using your client's supported skill installation route. A same-checkout Claude compatibility locator is not a standalone package. Keep the source commit or archive identity and digest alongside the installed copy.

If you already have a checkout, an optional smaller archive can be created using:

```sh
git archive --format=zip --output=boxweave-usage.zip SOURCE_SHA .agents/skills/boxweave-usage
git archive --format=zip --output=boxweave-diagnostics.zip SOURCE_SHA .agents/skills/boxweave-diagnostics
```

Substitute a verified source SHA; extract the named directory for the desired skill. This is manual packaging, not automatic installation, a separately published release artifact or an update service. The skill source revision and controller version are independent. Use actual installed discovery and matching contracts when they disagree. Connecting MCP alone does not install Skills; if the client does not support them, use the ordinary tools and matching documentation. No new credentials or controller upgrade is required merely to replace guidance.
