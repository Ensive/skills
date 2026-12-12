---
name: typescript-cli-architect
description: >-
  Designs TypeScript CLIs around the existing parser, process lifecycle and output contracts.
  Includes Node parseArgs and Bun binary examples. Use when building a CLI, fixing
  "exit code", SIGINT handling, argparse, "command-line tool", "parse argv",
  "stderr vs stdout", "broken pipe", "bun build --compile", or distributing a
  single-file binary.
---

# TypeScript CLI Architect

## Project discovery

Read applicable project instructions, manifests, nearby code/tests and CI. Discover paths, runtime, contracts, data restrictions and commands with working directories. Preserve existing stack choices; adapt the examples to those conventions. Use a reversible step when context is incomplete; ask only when behavior or authorization blocks it. Optional neighbors are not prerequisites.

## When to use

- User creates or refactors a Node/Bun TypeScript CLI entrypoint.
- User needs `--help`, `--version`, subcommands, or strict argv validation.
- User reports wrong exit codes, hung processes on Ctrl+C, or broken pipes.
- User pipes output to other tools or runs in CI without a TTY.
- User asks how to structure `main.ts`, error reporting, or logging for terminals.
- User packages the CLI as a Bun single-file binary via `bun build --compile`.

## Core principles

1. Reuse the existing CLI parser. For a new small Node CLI, `node:util` `parseArgs` is an implementation option with explicit options and positional policy.
2. Reserve exit code 0 for success; use 1 for general errors, 2 for misuse (optional convention).
3. Handle `SIGINT` and `SIGTERM`: flush, cancel in-flight work, exit once.
4. Write machine-readable output to stdout; diagnostics and logs to stderr.
5. Implement `--help` and `--version`; fail fast on unknown flags.
6. Detect `process.stdout.isTTY` before colors, spinners, or interactive prompts.
7. Avoid throwing past top-level `main`; map errors to exit codes at the boundary.
8. Support `EPIPE` on stdout when downstream closes early (e.g. `head`).
9. Keep side effects out of module top-level except minimal bootstrap.
10. Separate CLI UX from agent loops; see agentic-loop-engineer for tool orchestration.

## Checklist

- [ ] Define options, defaults and positional policy using the existing parser; use `parseArgs` as an option for a new small Node CLI.
- [ ] Print `--help` and `--version` to stdout (GNU-style); keep diagnostics and logs on stderr; document stream choice in `--help` footer.
- [ ] Implement `--version` from package.json or build metadata without network.
- [ ] Wrap `main()` in try/catch; set `process.exitCode` instead of scattered `exit()` where possible.
- [ ] Register signal handlers that abort controllers and await cleanup with timeout.
- [ ] Route errors: user message on stderr, optional `--json` errors on stdout if documented.
- [ ] Guard TTY-only features; degrade gracefully in CI and pipes.
- [ ] Handle `write` EPIPE without crashing on broken pipe.
- [ ] Document exit codes in README or `--help` footer.
- [ ] Verify Bun/Node shebang and `#!/usr/bin/env` if distributing binary.

## Implementation examples

When implementing Node parsing, stream errors, shutdown, exit status or Bun packaging, read the [CLI recipes](reference.md#implementation-examples). Keep the existing parser and preserve signal status through cleanup.

## Anti-patterns

- **Mixing log lines into stdout JSON** — breaks pipes; logs belong on stderr.
- **Ignoring signals** — zombie processes; register handlers and abort work.
- **Throwing from unhandled promise in CLI** — uncaught rejection; catch at `main`.
- **Hard-coded `process.exit()` deep in libraries** — untestable; set exitCode at top.
- **Interactive prompts when stdin is not TTY** — hangs CI; detect TTY first.
- **Changing parsers during an unrelated fix** — preserve the established option contract; evaluate a new parser only when parsing itself is the requested change.

## Output format

```markdown
# CLI design: <tool name>

## Interface
- Command: `<name> [options] [args...]>`
- Flags: <table>
- Exit codes: 0 = ...; 1 = ...; 2 = ...

## Streams
- stdout: <what>
- stderr: <what>

## Signals and cleanup
- <behavior>

## Implementation notes
- Entry: `<path>`
- Dependencies: <runtime>
```

## Escalation

- Discover runtime and distribution from package/build configuration; ask only for a new target the task requires.
- Preserve documented output behavior; clarify a requested incompatible stream-format change if unresolved.
- Preserve the existing parser; use `parseArgs` as an option for a new small CLI.
- Optional greenfield agent CLI composition example: [reference.md](reference.md).

## Tools and verification

Use existing tools and synthetic fixtures within the task's authorization. If execution is unavailable, provide the check and mark it unexecuted. Report changed artifacts, assumptions, exact commands/cwd, results and remaining gaps; verify the affected success/failure boundary and project conventions. Examples do not authorize downloads or external mutations.

## Handoffs

Required sibling skills: none. Local references are implementation examples, included with this skill.

- Optional: `agentic-loop-engineer` — Implement orchestration only for an agent CLI.
- Optional: `config-and-env-designer` — Load validated settings and explicit overrides.
- Optional: `llm-client-architect` — Wire a model adapter only when needed.
- Optional: `prompt-engineer` — Write prompt messages only when needed.
- Optional: `tool-registry-architect` — Define tool invocation contracts for agent tools.
- Optional: `secure-filesystem-access` — Implement workspace file operations.
- Optional: `observability-designer` — Design diagnostic events and sinks.
- Optional: `typescript-unit-tester` — Test parsing helpers and isolated functions with the established parser and runner.
- Optional: `integration-tester` — Test complete CLI behavior.
- Optional: `typescript-security-auditor` — Review exposed trust boundaries.
- Optional: `typescript-refactoring-architect` — Preserve behavior during structural changes.
