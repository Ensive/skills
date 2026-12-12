# TypeScript integration recipes

These are implementation examples, not a prescribed directory layout or runtime library. Reuse existing interfaces and the installed test runner.


**Fake LLM transport (with drain assertion)**

```typescript
type ScriptedStep = { role: "assistant"; content: string; toolCalls?: NormalizedToolCall[] };

function toLlmResponse(step: ScriptedStep): LlmResponse {
  const toolCalls = step.toolCalls ?? [];
  return {
    stopReason: toolCalls.length > 0 ? "tool_use" : "end_turn",
    toolCalls,
    text: step.content,
  };
}

export class FakeLlmTransport {
  private index = 0;
  constructor(private readonly queue: readonly ScriptedStep[]) {}

  async complete(): Promise<LlmResponse> {
    const step = this.queue[this.index++];
    if (!step) throw new Error(`unexpected complete() call #${this.index}`);
    return toLlmResponse(step);
  }

  get remaining(): number { return this.queue.length - this.index; }

  assertExhausted(): void {
    if (this.remaining !== 0) {
      throw new Error(`transport has ${this.remaining} unused scripted steps`);
    }
  }
}
```

Use the target project’s response types. The names here are examples; adapt the fake at the real transport seam. Keep a drain assertion on success; cancellation scenarios explicitly assert the expected remaining steps.

**Fixture tool registry**

```typescript
registry.register("read_file", async (input) => {
  return fixtures.readFile[input.path] ?? { error: "file_not_found" };
});
```

**Golden diff with normalization (runner-agnostic)**

`toMatchFileSnapshot` is Vitest-only. Use a small helper that works under Vitest, bun:test, or node:test:

```typescript
import { readFile, writeFile, mkdir } from "node:fs/promises";
import { dirname } from "node:path";

function stableStringify(value: unknown): string {
  return JSON.stringify(value, (_k, v) =>
    v && typeof v === "object" && !Array.isArray(v)
      ? Object.fromEntries(Object.entries(v as object).sort(([a], [b]) => a.localeCompare(b)))
      : v, 2);
}

export async function assertGolden(actual: unknown, goldenPath: string): Promise<void> {
  const serialized = stableStringify(actual);
  if (process.env.UPDATE_GOLDENS === "1") {
    await mkdir(dirname(goldenPath), { recursive: true });
    await writeFile(goldenPath, serialized + "\n");
    return;
  }
  const expected = await readFile(goldenPath, "utf8");
  if (serialized + "\n" !== expected) {
    throw new Error(`golden mismatch: ${goldenPath}\nrun with UPDATE_GOLDENS=1 after review`);
  }
}

const actual = normalizePaths(stripTimestamps(await runScenario()));
await assertGolden(actual, "goldens/agent-basic.json");
```

**Temp workspace per test**

Create the directory inside each test and tie cleanup to that test's lifetime. This example uses `node:test`. Use the equivalent per-test fixture in the project's runner.

```typescript
import { mkdtemp, rm } from "node:fs/promises";
import os from "node:os";
import path from "node:path";
import type { TestContext } from "node:test";

export async function tempWorkspace(t: TestContext): Promise<string> {
  const root = await mkdtemp(path.join(os.tmpdir(), "agent-test-"));
  t.after(() => rm(root, { recursive: true, force: true }));
  return root;
}
```
