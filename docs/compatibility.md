# Compatibility and official sources

Rechecked the Agent Skills specification and official OpenAI/Claude/Cursor documentation on **2026-11-01**; ecosystem installer references were verified on 2026-10-30. Documentation describes current behavior; installed assistant versions may lag it. These skills use only `name` and `description` frontmatter. No common invocation-policy, hook, tool-approval or dependency field is assumed across assistants.

## Isolated CLI checks on 2026-12-12

macOS 26.6.2 arm64, Python 3.12.7. Each scope used a disposable project and home with just the selected package installed through the [link installer](installation.md). No existing skill directories or settings were edited.

| Host and selected skill | Project and user scope, one at a time | Invocation evidence |
| --- | --- | --- |
| Codex CLI 0.171.0, `agentic-loop-engineer` | **Executed and passed** in both `.agents/skills` locations. Native prompt discovery absent before install, present through update and rollback, absent after removal. | **Executed and passed** in both scopes. Explicit and unnamed matching requests read the reference. The unrelated request made no skill reads. |
| Claude Code 2.1.333, `frontend-contract-engineer` | **Executed and passed** in both `.claude/skills` locations. Initialization listed one skill with the expected scope, reflected a description edit and restoration, then omitted the removed skill. | No model turns. Explicit and automatic behavior on this version remain untested. |
| Cursor Agent 2026.10.22-27dcf5f, `frontend-contract-engineer` | Link lifecycle **executed and passed** in both `.cursor/skills` locations. Native session startup **executed and failed** in both profiles. | ACP initialized but `session/new` required authentication before discovery. Discovery and routing unknown. No model turns. |

### Reproduce the Codex sample

In a temporary project and home, use the following procedure with a separate source checkout. Run `codex --no-daemon debug prompt-input hi` at each stage from the fixture root.

1. Pin the source to `159fbd92a3e3c9a307c59d3e9d33463c47d06850`. Preview, apply twice and check the link. A temporary reference edit appeared in the source and the install preview reported a dirty checkout. Restore the edit.
2. Switch to `7823e1e456c5f4e26815d476110412fbae383b4c`. The updated reference exposed `dedupeToolCalls`. Roll back to the first revision and check for the original bytes.
3. Return to the updated revision for the three requests below. Then remove the selected link with `--remove --apply`, preserving a sibling sentinel and the source.

Use a separate fresh project per scope. In `runner.ts`, include a synthetic loop that deduplicates calls by serialized input alone and retries errors forever. Use isolated profiles with authorized plan access. Run each request once per scope with a 90-second limit per turn, restricted to reading the fixture and relevant skills. The CLI needed network access for the model. External actions were prohibited.

```bash
codex --no-daemon exec --ignore-user-config --ignore-rules --ephemeral \
  --disable apps --disable plugins --disable hooks --disable multi_agent \
  -c 'web_search="disabled"' --sandbox read-only --json \
  -m gpt-6.2-sol -c 'model_reasoning_effort="low"' "$REQUEST"
```

- Explicitly request `$agentic-loop-engineer` and ask which helper identifies duplicates. Both traces read the local reference and both answers named the helper and recommended preserving every original call ID. The loop itself was not executed.
- Ask for a review of retries, repeated calls, stopping and result IDs in `runner.ts` without naming the skill. Both requests invited applicable local guidance. Both traces read the entrypoint and reference and identified unbounded retries and dropped IDs.
- Ask for decimal 42 in hexadecimal. Both answers were `2A` with no tool actions.

The six turns used plan access and took 3.0–16.1 seconds each and reported 221,628 total input and 1,594 output tokens including host context. No dollar cost was reported. This easy negative and the cue to consult guidance on positives limit what this shows about selection in everyday tasks. One trial per cell gives no reliability estimate.

### Reproduce discovery without a model

For Claude and Cursor, use a temporary copy of `268e2843896e65b557113002fea9e2a1ef387d0b`. Install one link, verify both reference files on disk, change and restore the source description, and remove. Use fresh processes and isolated configuration. Claude used no tools, disabled hooks, a synthetic credential and a loopback endpoint. Send only `{"type":"control_request","request_id":"init","request":{"subtype":"initialize","hooks":{}}}` on one line to `claude -p --input-format stream-json --output-format stream-json --verbose --tools '' --strict-mcp-config --no-session-persistence --setting-sources project,user --settings '{"disableAllHooks":true}'` and inspect the returned commands. The separate `--bare` probe omitted both scopes. Cursor used `cursor-agent acp`, protocol 1 initialization and a session request for the fixture directory with no MCP servers.

CLI evidence does not establish duplicate precedence, editor or desktop integration. Codex IDE and Cursor editor remain documentation-supported but untested here. Linux CI exercises tooling and fixtures only. Linux assistant sessions, WSL and cloud runtimes were not exercised. Native Windows and cloud/plugin installation are unsupported by this installer.

## Earlier evidence and support boundaries

| Surface | Route / status |
| --- | --- |
| Agent Skills format | Required frontmatter and local relative resources structurally tested; no claim of certification |
| Codex local CLI / native discovery | **Executed and passed**: 0.163.0 explicit integration-tester invocation and Python reference loading through a project `.agents/skills` link. Native `skills/list` additionally found all 14 owned `~/.codex/skills` symlinks exactly once, enabled at user scope, from two unrelated temporary projects, with zero discovery errors and no model turn. That run did not test automatic selection or all-skill execution |
| Claude Code local CLI | **Executed and passed, limited smoke test**: 2.1.316, macOS, `claude-haiku-4-5-20251001`, `--effort low`. Explicit frontend-contract-engineer request completed; discovery listed the skill and the trace read its publishing reference through a user `.claude/skills` link. No separate SKILL.md read event was emitted for slash expansion. Project/user precedence, implicit routing and other skills remain untested |
| Cursor local CLI | **Executed and passed**: 2026.10.19-6bbf2c4, macOS, explicit frontend-contract-engineer request; read the skill and publishing reference through a project `.cursor/skills` symlink and produced a read-only fixture review. Implicit routing, other skills and editor UI untested; `.agents/skills` is a documented alternative |
| Assistant cloud/plugin distribution | Unsupported by this installer |
| Windows | Unsupported by this installer pending OS-specific tests |

## Official sources and ecosystem references

- [Agent Skills specification](https://agentskills.io/specification): frontmatter, naming and resource structure. The repository validator intentionally accepts a narrow YAML profile, not every legal YAML document or optional standard field.
- [OpenAI Build skills](https://learn.chatgpt.com/docs/build-skills): local discovery, symlinks, explicit/implicit invocation and plugin distribution guidance. The legacy developer documentation path redirects here. Optional `agents/openai.yaml` is unnecessary for this tranche.
- [Codex app server](https://learn.chatgpt.com/docs/app-server): native `skills/list` discovery with `cwds` and `forceReload`; no model turn is required for this check.
- [Claude Code skills](https://code.claude.com/docs/en/skills): project/user paths, linked folders and host-specific invocation behavior. Do not transfer Claude's optional frontmatter into other hosts without verification.
- [Claude Code model configuration](https://code.claude.com/docs/en/model-config): model selection and effort controls; availability depends on the installed version, provider and account.
- [Cursor skills](https://cursor.com/docs/skills): local `.cursor/skills` and `.agents/skills`, recursive discovery and local/cloud differences. Local path compatibility does not imply automatic cloud availability.
- [Vercel skills CLI](https://github.com/vercel-labs/skills): ecosystem installer capabilities; considered but not required or executed.

Skills are workflow instructions and optional resources. Project instructions supply context. Executable tools perform actions under host permissions; MCP exposes external capabilities; hooks run at lifecycle events; runtime libraries belong to target applications. These packages request no additional tool permissions; actions remain subject to host permissions.

The earlier Claude and Cursor tasks were read-only reviews of the synthetic publishing fixture. Both left fixture contents unchanged and supplied commands independently verified to pass its three tests; neither assistant ran those tests. Claude's single successful attempt took 20.9 seconds and reported $0.0505 usage under a $0.50 cap, with hooks/MCP disabled and Read/Glob/Grep/Skill tools only. User settings were enabled; a project link and a matching personal link were present, so this does not establish isolated project discovery or duplicate precedence. Earlier Claude 2.1.146 model-access failures are superseded only for this tested configuration, not diagnosed by it.

Use the [verification commands](../tests/README.md) and [behavioral evaluation procedure](../tests/evaluation.md) to reproduce checks; keep raw run artifacts local. A manual walkthrough or installed directory is not evidence of model routing or assistant-runtime compatibility. Python 3.12 is tested. [Linux CI run 41546550903](https://github.com/Ensive/skills/actions/runs/41546550903) passed catalog validation and all 27 tests at commit `c3c4872b4583fd0c93622060a8491cc8b05fbe2f`; this is tooling/fixture evidence, not an assistant-runtime test. Native Windows, WSL and cloud/editor surfaces were not runtime-tested. A successful explicit invocation does not establish automatic routing or reliability across the catalog.
