# TypeScript Unit Tester recipes

## Implementation examples

**AAA with bun:test**

```typescript
import { describe, expect, it, mock } from "bun:test";

describe("parseArgs", () => {
  it("returns help when -h passed", () => {
    const log = mock(() => {});
    const code = runCli(["-h"], { log });
    expect(code).toBe(0);
    expect(log).toHaveBeenCalledWith(expect.stringContaining("Usage"));
  });
});
```

**Vitest module mock**

```typescript
import { vi } from "vitest";
vi.mock("./client", () => ({
  complete: vi.fn().mockResolvedValue({ text: "ok" }),
}));
```

**bun:test module mock (set BEFORE importing the SUT)**

```typescript
import { mock } from "bun:test";

mock.module("./client", () => ({
  complete: mock(() => Promise.resolve({ text: "ok" })),
}));

const { runOnce } = await import("./under-test");
```

Bun's `mock.module` does *not* hoist like Vitest's `vi.mock`. Register the mock first, then dynamically import the module under test, or the real module will already be in the ESM cache.

**Fake timers — Vitest**

```typescript
vi.useFakeTimers();
vi.setSystemTime(new Date("2020-01-01T00:00:00Z"));
vi.runAllTimers();
vi.useRealTimers();
```

**Fake timers — bun:test**

```typescript
import { setSystemTime } from "bun:test";

setSystemTime(new Date("2020-01-01T00:00:00Z"));
// run code that calls Date.now()
setSystemTime(); // reset to real time
```

Bun's timer-mocking surface is narrower than Vitest's. If you need `runAllTimers`-style fast-forward of `setTimeout`/`setInterval`, inject a clock via the pattern below instead of relying on the runner.

**Injectable clock**

```typescript
export type Clock = () => number;
export function expire(ts: number, now: Clock = () => Date.now()) {
  return now() > ts;
}
```
