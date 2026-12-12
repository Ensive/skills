# TypeScript Refactoring Architect recipes

## Implementation examples

**Characterization test before refactor**

```typescript
import { describe, it, expect } from "bun:test";
import { handle } from "./handler";

describe("handle (characterization)", () => {
  it("returns the current shape for the canonical input", async () => {
    expect(await handle({ kind: "read", path: "a.txt" })).toEqual({
      ok: true,
      bytes: 12,
      hash: "sha256:...",
    });
  });
});
```

These tests pin externally observable behavior; once the refactor is done, decide deliberately whether to keep, generalize, or delete them.

**Dependency injection at the seam (reusability without inheritance)**

```typescript
export interface Clock { now(): number; }
export const systemClock: Clock = { now: () => Date.now() };

export function withinTtl(deadline: number, clock: Clock = systemClock): boolean {
  return clock.now() < deadline;
}
```

The default keeps call sites unchanged; tests inject a fake clock. Same shape works for `Fs`, `Fetcher`, `Logger` — the seams already named in sibling skills.

**Discriminated union over flag soup**

```typescript
type ReadOp =
  | { kind: "text"; path: string; maxBytes: number }
  | { kind: "binary"; path: string; maxBytes: number }
  | { kind: "meta"; path: string };

function run(op: ReadOp) {
  switch (op.kind) {
    case "text":   return readText(op.path, op.maxBytes);
    case "binary": return readBinary(op.path, op.maxBytes);
    case "meta":   return stat(op.path);
    default: {
      const _exhaustive: never = op;
      return _exhaustive;
    }
  }
}
```

The `never` arm makes future variants a compile-time failure rather than a runtime fallthrough.

**Generic earns its keep**

```typescript
export async function withTimeout<T>(
  promise: Promise<T>,
  ms: number,
  signal?: AbortSignal,
): Promise<T> { /* ... */ }

const text  = await withTimeout(readText(p, 64_000), 5_000, signal);
const stats = await withTimeout(stat(p), 1_000, signal);
```

Two distinct concrete `T`s at call sites — the generic is justified. If only one call site existed, inline it.

**Deprecation re-export during a rename**

```typescript
// src/fs/read-bounded.ts  (new home)
export { readBounded } from "./internal/read-bounded";

// src/fs/read.ts  (old home, kept one release)
/** @deprecated use readBounded from "./read-bounded" instead */
export { readBounded } from "./read-bounded";
```

Consumers see the deprecation in their IDE before the old path is removed.

**Codemod with ts-morph (mechanical rename across many sites)**

```typescript
import { Project, SyntaxKind } from "ts-morph";

const project = new Project({ tsConfigFilePath: "tsconfig.json" });
for (const sf of project.getSourceFiles("src/**/*.ts")) {
  sf.getDescendantsOfKind(SyntaxKind.CallExpression).forEach((c) => {
    if (c.getExpression().getText() === "oldName") {
      c.getExpression().replaceWithText("newName");
    }
  });
}
await project.save();
```

Use when more than ~10 sites change identically; commit the codemod script alongside the diff.

**Module-boundary review (public vs internal)**

```typescript
// src/llm/index.ts — the package's public surface
export type { ChatRequest, ChatResponse, LlmError } from "./types";
export { createClient } from "./client";
// no re-export of ./internal/*
```

Internal helpers live under `src/llm/internal/`; the barrel never re-exports them. Tests import from `./internal/...` directly when they need to.
