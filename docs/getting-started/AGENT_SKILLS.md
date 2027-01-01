# Optional product Agent Skills

BoxWeave provides tools through MCP, not a mandatory Agent workflow. The [usage guide](USE_BOXWEAVE.md) and [MCP connection guide](CONNECT_MCP.md) remain sufficient for ordinary tool-enabled clients, including those without skill loading.

| Skill | Use when |
| --- | --- |
| [boxweave-usage](../../.agents/skills/boxweave-usage/SKILL.md) | Choosing or operating owned Linux workspaces for your own workload, understanding product capabilities, device passthrough, data and network choices. |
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

## Choose a client route

The folder is the portable unit. Do not install multiple same-name copies without knowing which one the client selects. Prefer the canonical folder over a same-checkout locator. Check the client's own discovery list or supported direct invocation after import; seeing a file on disk is not native activation. Developer Skills use repository-relative implementation links and are not part of these standalone product packages.

| Client | Documented route (not a tested client integration) |
| --- | --- |
| Codex | Use its supported project or user skill directory; see [Build skills](https://learn.chatgpt.com/docs/build-skills). Repository development can use the canonical .agents/skills folders. |
| Claude Code | Use the complete selected folder in the supported project or personal skills location; see [Claude Code Skills](https://code.claude.com/docs/en/skills). Repository compatibility locators are not portable copies. |
| Gemini CLI | Use its supported local-folder installation or skill directory; see [Agent Skills](https://geminicli.com/docs/cli/skills/). Preserve the normal consent and scope checks. |
| ChatGPT | Use the supported skill upload/import only when the [Skills feature](https://help.openai.com/en/articles/20001066-skills-in-chatgpt) is available for the workspace and surface. Do not assume ordinary file upload installs a Skill. |
| Other MCP-only clients | Use the matching tool definitions and [product documentation](../INDEX.md). A skill loader is optional. |

Client behavior and availability vary; these documentation links are not proof that a particular installation supports discovery or refresh. To update a copied Skill, review the new immutable source, replace the intended copy using the supported client route, and verify the selected name/source. Keep the installed controller version separate. No automatic update, MCP Skills extension, new authentication or product upgrade is required for this manual workflow.

## Canonical names and stable identities

All nine current client-facing Skill names use the boxweave- namespace. The folder name and YAML name match in both canonical and same-checkout Claude directories. The optional development registry continues to use its existing stable evidence IDs so original observations, PR references and frozen evaluations remain comparable.

| Previous client name | Current canonical name | Stable evidence ID |
| --- | --- | --- |
| boxweave-usage | boxweave-usage | skill.boxweave-usage |
| boxweave-diagnostics | boxweave-diagnostics | skill.boxweave-diagnostics |
| box-development | boxweave-dev-environment | skill.box-development |
| mcp-development | boxweave-mcp-development | skill.mcp-development |
| verification | boxweave-verification | skill.verification |
| ci-optimization | boxweave-ci-optimization | skill.ci-optimization |
| task-resume | boxweave-task-resume | skill.task-resume |
| bdh-optimize | boxweave-bdh-optimization | skill.bdh-optimize |
| boxweave-duodiscover | boxweave-duodiscover | skill.boxweave-duodiscover |

Use the new names in client invocation and installation. The old developer Skill directories are not second discoverable entries; retained dev/skills history is unchanged. The optional locator accepts exact old/current non-optimizer names and renamed path hints, returning current canonical paths with stable IDs. The explicit owner trigger BDH优化 / BDH optimization is unchanged; a name, lookup or mention is not authority to optimize. The independent DuoDiscover trigger is likewise explicit; a lookup or mention does not start a round. If a previously installed or cached copy uses an old name, replace only that copy through the client's supported route and verify discovery; do not install both names or automatically upgrade a controller.

Original paths in frozen reports and records describe their historical source. For the pre-rename candidate, see [exact original checkout](https://github.com/vanishs/boxweave/tree/f02e14bc2c97d345bba1258c197da22f2788f9bf/.agents/skills). Use the table above and the [current asset index](../../dev/INDEX.md) to locate current guidance. The two portable product packages keep their existing names and content.
