---
name: tool-registry-architect
description: >-
  Designs the tool registry for an agent runner: typed tool schemas (Zod or JSON
  Schema), capability flags (read/write/exec/network), input validation, per-tool
  timeouts with AbortSignal propagation, normalized result shape, and audit
  logging. Use when defining new agent tools, "tool schema", "tool registry",
  capability flags, per-tool timeout, "validate tool input", or "what shape does
  a tool result return". Not for system-prompt authoring, HTTP retries, or
  greenfield loop orchestration.
---

# Tool Registry Architect

## Project discovery

Read applicable project instructions, manifests, nearby code/tests and CI. Discover paths, runtime, contracts, data restrictions and commands with working directories. Preserve existing stack choices; adapt the examples to those conventions. Use a reversible step when context is incomplete; ask only when behavior or authorization blocks it. Optional neighbors are not prerequisites.

## When to use

- User defines a new tool the agent can call (read file, run shell, fetch URL, query db).
- User wires Zod or JSON Schema validation between the model's tool call and the handler.
- User needs to declare capability flags (read, write, exec, network) and gate them by config.
- User wants per-tool timeouts and AbortSignal propagation that interrupts long calls.
- User asks how tool results should look so agentic-loop-engineer can classify retry/fatal.

## Core principles

1. Keep definitions stable for each run. A process catalog may be shared, but authorization and visible tool selection must be scoped to the authenticated request/tenant.
2. Every tool declares: name, description, input schema, capability set, timeout, handler.
3. Validate input before the handler runs; failures are non-retryable. Model-facing errors use fixed public messages, never exception or validation-library text that can include credentials or rejected values. Keep diagnostics separate under the project's redaction policy.
4. Handlers receive `(input, ctx)` where `ctx` carries `signal`, `workspaceRoot`, `logger`, and the tool-call id. Never `process.env`.
5. Filter visible tools by granted capabilities and recheck invocation authorization against the current request/tenant. Hiding a tool is not an authorization boundary.
6. Link the registry timeout to caller cancellation. Propagate its signal to operations supporting cancellation and define how to handle late results from other operations.
7. Handlers and the loop use the target project’s result contract; adapt the local example shape instead of importing a catalog-owned type.
8. Audit each invocation using permitted fields such as tool name, duration and outcome class. Include input hashes only when project policy allows them. Hashes can still identify data.
9. Provider adapters own wire-format translation. The registry validates normalized calls and exposes provider-neutral descriptors.
10. Schema and capability descriptions are sent to the model verbatim; treat them as part of the prompt surface and review under prompt-engineer.

## Checklist

- [ ] Define `ToolDefinition<I>` with `name`, `description`, `schema`, `capabilities`, `timeoutMs`, `handler`.
- [ ] Validate `input` with the schema; on failure return `{ isError: true, content: "{\"error\":\"invalid_input\",...}" }` and mark non-retryable.
- [ ] Resolve capability set from config; drop tools whose required capabilities are not granted before registration.
- [ ] Wrap each handler with a timeout, propagate cancellation where supported and test late resolution.
- [ ] Standardize error categories: `invalid_input`, `not_found`, `forbidden`, `cancelled`, `timeout`, `transient`, `internal`. Map to `isError: true`; cancellation is not retryable.
- [ ] Log allowlisted metadata such as input size; use hashes only under the project's data policy.
- [ ] Expose provider-neutral descriptors; the provider adapter translates them to its wire schema.
- [ ] Snapshot definitions and capability sets at registration. Verify that caller edits cannot change authorization after `freeze()`.
- [ ] Cover registry behavior with unit tests; cover full loop+registry wiring in integration-tester.
- [ ] Document which capabilities the default profile enables (typically: `read`, no `write`/`exec`/`network`).

## Implementation examples

For TypeScript schema adapters, capability filtering or cooperative timeouts, read the [registry and handler examples](reference.md). Use the installed schema version and project contracts. A timeout cannot prove that a mutation did not run.

## Anti-patterns

- **Validating tool input inside the handler** — duplicates schema; failures escape as 500s. Validate at the registry boundary.
- **Per-tool AbortControllers not linked to the loop signal** — Ctrl+C cannot interrupt the tool; always chain from `ctx.signal`.
- **Treating model visibility as authorization** — filter descriptors and enforce current grants before every invocation.
- **Returning provider-shaped objects from handlers** — couples handlers to one provider; emit `NormalizedToolResult` only.
- **Logging full tool input verbatim** — file contents and secrets leak; hash or summarize.
- **Mutating the registry mid-run** — non-deterministic; freeze after boot.

## Output format

```markdown
# Tool registry design: <project>

## Capabilities
- Granted: <set>
- Denied (tools dropped): <list>

## Tools
| Name | Capabilities | Timeout | Schema summary |
|------|--------------|---------|----------------|

## Error taxonomy
- invalid_input | not_found | forbidden | cancelled | timeout | transient | internal

## Wiring
- Loop consumes: NormalizedToolResult
- Adapter emits: NormalizedToolCall

## Audit logging
- Fields per call: <list>
- Redaction source: the project observability/export policy
```

## Escalation

- Discover deployment grants and request budgets from configuration; ask only if a required authorization or timeout decision remains unresolved.
- Use existing schema tooling and a conservative read-only proposal when grants are unspecified; actual write/exec authorization comes from the host/project policy.

## Tools and verification

Use existing tools and synthetic fixtures within the task's authorization. If execution is unavailable, provide the check and mark it unexecuted. Report changed artifacts, assumptions, exact commands/cwd, results and remaining gaps; verify the affected success/failure boundary and project conventions. Examples do not authorize downloads or external mutations.

## Handoffs

Required sibling skills: none. Local references are implementation examples, included with this skill.

- Optional: `agentic-loop-engineer` — Choose recovery and termination from normalized outcomes.
- Optional: `secure-filesystem-access` — Implement filesystem-capable handlers.
- Optional: `observability-designer` — Keep redacted invocation diagnostics separate from allowlisted model-facing errors.
- Optional: `prompt-engineer` — Review model-visible tool descriptions.
- Optional: `integration-tester` — Verify registry and application wiring.
