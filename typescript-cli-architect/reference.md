# TypeScript CLI recipes

## Agent CLI composition example

Use this only when building an agent CLI. First discover the target repository; an existing frontend, service or library keeps its own architecture. This sequence is an **implementation example**, not required sibling loading. No skill dependency is introduced, and missing neighbors do not require generating unused stubs.

1. Establish validated configuration and the CLI's flags, streams, exits and cancellation boundary.
2. If models are required, wire the existing provider adapter and project message/tool contracts.
3. If an agent loop is required, define bounded orchestration and tool invocation authorization.
4. If filesystem tools exist, establish their OS-specific containment and size limits.
5. Connect diagnostics through the project's logger/export policy. NDJSON/stderr and AsyncLocalStorage are Node CLI options.
6. Verify parser behavior, affected integration flows and exposed security boundaries using installed tools.

Optional help for these concerns is enumerated in [SKILL.md](SKILL.md) under Handoffs. Follow only the relevant boundary and return to the task. For maintenance, pin affected behavior before a structural change; do not force the rest of a greenfield assembly sequence onto a small edit.

## Implementation examples

**parseArgs with help/version (normal control flow, not errors)**

```typescript
import { parseArgs } from "node:util";

async function main(): Promise<void> {
  const { values, positionals } = parseArgs({
    args: process.argv.slice(2),
    options: {
      help: { type: "boolean", short: "h" },
      version: { type: "boolean" },
      verbose: { type: "boolean", short: "v" },
    },
    allowPositionals: true,
  });

  if (values.help) {
    process.stdout.write(HELP_TEXT);
    return;
  }
  if (values.version) {
    process.stdout.write(`${PKG_VERSION}\n`);
    return;
  }
  await run(values, positionals);
}
```

`--help` and `--version` are not errors: write to stdout, return from `main`, and let `process.exitCode` stay at the default `0`. Do not call `process.exit` here — it skips pending stream flushes.

**EPIPE safety and signal-safe shutdown**

```typescript
const ac = new AbortController();
let shuttingDown = false;

for (const stream of [process.stdout, process.stderr] as const) {
  stream.on("error", (err: NodeJS.ErrnoException) => {
    if (err.code === "EPIPE") {
      // An active shutdown owns cleanup and its bounded forced exit.
      if (!shuttingDown) process.exit(process.exitCode ?? 0);
    } else { process.exitCode = process.exitCode || 1; /* preserve prior failure/signal status */ }
  });
}

for (const sig of ["SIGINT", "SIGTERM"] as const) {
  process.on(sig, () => {
    if (shuttingDown) return;
    shuttingDown = true;
    const exitCode = sig === "SIGINT" ? 130 : 143;
    process.exitCode = exitCode; // Preserve signal status even when cleanup finishes immediately.
    ac.abort();
    setTimeout(() => process.exit(exitCode), 5000).unref();
  });
}
```

Install these handlers together before output or work. Pipelines like `mycli --help | head -n 1` exit `0` silently on EPIPE when no failure is already selected. During signal shutdown, output errors preserve the chosen status and allow cooperative cleanup to finish within the five-second cap.

**Exit code at boundary**

Map expected failures to reviewed, actionable messages. For unexpected failures use a safe fallback. Raw exceptions can contain rejected input, credentials or private paths.

```typescript
async function main(): Promise<void> { /* ... */ }

main().catch(() => {
  process.exitCode = process.exitCode || 1; // Preserve a prior failure or signal status.
  try {
    console.error("Command failed.");
  } catch {
    // A diagnostic sink failure must not replace the selected exit status.
  }
});
```

**Non-TTY aware output**

```typescript
const useColor = process.stdout.isTTY && !process.env.NO_COLOR;
```

**Bun single-file binary**

```bash
bun build ./src/main.ts --compile --outfile dist/mycli
```

Shebang for source distribution (npm bin): `#!/usr/bin/env node` or `#!/usr/bin/env bun`. Compiled binaries embed the runtime — no shebang needed; mark the output executable in your release script. Resolve resources via `import.meta.dir` / `import.meta.url`, not `__dirname`, so paths work both when bundled and when compiled.
