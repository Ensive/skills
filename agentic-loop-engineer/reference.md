# Agentic Loop Engineer — reference

## Module placement

Reuse existing project contracts. If none exist, the following TypeScript shapes are an implementation example; choose placement from repository conventions. Skill folders are instructions, not importable runtime modules.

## TypeScript contract example

```typescript
export type NormalizedToolCall = {
  id: string;
  name: string;
  input: unknown;
};

export type NormalizedToolResult = {
  id: string;
  content: string;
  isError: boolean;
};

export type LlmResponse = {
  stopReason: "end_turn" | "tool_use";
  toolCalls: NormalizedToolCall[];
  text?: string;
};

export type LlmError = {
  code: string;
  message: string;
  retryable: boolean;
};
```

## Tool error → outcome mapping

Registry error codes (`tool-registry-architect` § Error taxonomy):

| `content.error` | ToolOutcome | Retry in loop |
|-----------------|-------------|---------------|
| `invalid_input` | fatal | no |
| `not_found` | fatal | no |
| `forbidden` | fatal | no |
| `cancelled` | fatal | no; preserve the caller's cancellation/termination reason |
| `timeout` | uncertain | only after proving repetition safe and reconciling possible effects |
| `transient` | candidate | only if idempotent or protected by an effective idempotency mechanism |
| `internal` | fatal | no |
| `file_not_found`, `path_outside_root` | fatal | no |
| `user_input_required` | user_input_required | no |

HTTP-layer errors (`rate_limited`, `http_5xx`) are classified in `llm-client-architect`, not here.

## Implementation examples

Discover existing types before adding a module. The snippets below are sketches requiring project-specific helpers.

**Iteration cap with abort**

```typescript
for (let i = 0; i < MAX_ITERATIONS; i++) {
  if (signal.aborted) break;
  const response = await client.complete(messages, { signal });
  if (response.stopReason === "end_turn" && response.toolCalls.length === 0) break;
  const results = await executeTools(response.toolCalls, { signal });
  messages.push(assistantMessage(response), ...toolResultMessages(results));
}
```

**Parallel independent tools**

Use the authenticated request's context, including its grants, workspace, logger and abort signal. This example assumes a bounded batch of independent calls and the project's `ToolRegistry` and `ToolContext` types.

```typescript
export async function runIndependent(
  toolCalls: readonly NormalizedToolCall[],
  registry: ToolRegistry,
  requestContext: Omit<ToolContext, "toolCallId">,
): Promise<NormalizedToolResult[]> {
  return Promise.all(toolCalls.map(tc =>
    registry.run(tc.name, tc.input, { ...requestContext, toolCallId: tc.id })
  ));
}
```

**Shaped tool error (normalized)**

```typescript
const result: NormalizedToolResult = {
  id: toolCall.id,
  content: JSON.stringify({ error: "file_not_found", path: relPath }),
  isError: true,
};
```

**History trim before LLM**

```typescript
messages = trimToTokenBudget(messages, budget, { keepSystem: true, keepLastUser: true });
```

**No-progress breaker (same tool + args repeated)**

```typescript
const seen = new Map<string, number>();
function fingerprint(tc: NormalizedToolCall): string {
  return `${tc.name}:${JSON.stringify(tc.input)}`;
}
function registerProgress(toolCalls: NormalizedToolCall[]): void {
  for (const tc of toolCalls) {
    const key = fingerprint(tc);
    seen.set(key, (seen.get(key) ?? 0) + 1);
    if ((seen.get(key) ?? 0) >= MAX_REPEAT) throw new Error("no_progress");
  }
}
```

**Dedupe identical calls within one turn (read-only example)**

Only coalesce operations whose semantics permit it. Preserve a result for every original call ID, including duplicates; dropping IDs breaks provider message pairing. Never deduplicate mutations merely because their arguments match. This helper identifies representatives; the caller must fan results back to all original IDs.

```typescript
function dedupeToolCalls(calls: NormalizedToolCall[]): NormalizedToolCall[] {
  const out: NormalizedToolCall[] = [];
  const keys = new Set<string>();
  for (const tc of calls) {
    const key = fingerprint(tc);
    if (keys.has(key)) continue;
    keys.add(key);
    out.push(tc);
  }
  return out;
}
```

**Retry by tool outcome class (not validation errors)**

```typescript
type ToolOutcome = "success" | "retryable" | "fatal" | "user_input_required";

// Candidate categories only: the caller must also establish safe repetition.
const RETRYABLE_CODES = new Set(["transient"]);

function parseToolError(result: NormalizedToolResult): string | undefined {
  if (!result.isError) return undefined;
  try {
    const body = JSON.parse(result.content) as { error?: string };
    return typeof body.error === "string" ? body.error : undefined;
  } catch {
    return undefined;
  }
}

function classify(result: NormalizedToolResult): ToolOutcome {
  if (!result.isError) return "success";
  const code = parseToolError(result);
  if (code === "user_input_required") return "user_input_required";
  if (code && RETRYABLE_CODES.has(code)) return "retryable";
  return "fatal";
}

async function runWithRetry(
  run: () => Promise<NormalizedToolResult>,
  safeToRepeat: boolean,
): Promise<NormalizedToolResult> {
  // MAX_TOOL_RETRIES is a validated nonnegative integer, excluding the initial call.
  // Sketch: project sleep must support cancellation and the remaining deadline.
  for (let retries = 0; ; retries++) {
    const result = await run();
    const outcome = classify(result);
    if (outcome !== "retryable" || !safeToRepeat || retries >= MAX_TOOL_RETRIES) return result;
    await sleep(delayMs(retries));
  }
}
```
