# Tool Registry Architect recipes

## Implementation examples

Use existing project contracts. The TypeScript/Zod recipe below uses illustrative imports, a Node filesystem handler and a cooperative cancellation model. Adapt schemas to the installed version. For hostile mutable filesystems, the path helper alone is insufficient containment. No sibling skill is required.

**Tool definition with Zod schema and capabilities**

```typescript
import { z } from "zod";
import type { NormalizedToolResult } from "../agent/types";
import { resolveInside, readBounded } from "../fs/workspace";

export type Capability = "read" | "write" | "exec" | "network";

export interface ToolContext {
  signal: AbortSignal;
  granted: ReadonlySet<Capability>;
  workspaceRoot: string;
  logger: { info: (msg: string, fields?: object) => void | Promise<void> };
  toolCallId: string;
}

export interface ToolDefinition<I> {
  name: string;
  description: string;
  schema: z.ZodType<I>;
  capabilities: ReadonlySet<Capability>;
  timeoutMs: number;
  handler: (input: I, ctx: ToolContext) => Promise<string>;
}

export const readFileTool: ToolDefinition<{ path: string; maxBytes?: number }> = {
  name: "read_file",
  description: "Read a UTF-8 text file inside the workspace.",
  schema: z.object({ path: z.string().min(1), maxBytes: z.number().int().positive().max(1_048_576).optional() }),
  capabilities: new Set(["read"]),
  timeoutMs: 5_000,
  handler: async ({ path, maxBytes = 64_000 }, ctx) => {
    const real = await resolveInside(ctx.workspaceRoot, path);
    return (await readBounded(real, maxBytes)).toString("utf8");
  },
};
```

This example uses [Zod 4 input schema conversion](https://zod.dev/json-schema). For another version, use its compatible converter and check the emitted schema against accepted inputs. Reject unrepresentable tool schemas before exposing them to a provider.

**Registry with capability gating and per-tool timeout**

```typescript
export class ToolRegistry {
  private tools = new Map<string, ToolDefinition<unknown>>();
  private frozen = false;

  private readonly granted: ReadonlySet<Capability>;
  constructor(granted: ReadonlySet<Capability>) { this.granted = granted; }

  register<I>(def: ToolDefinition<I>): void {
    if (this.frozen) throw new Error("registry frozen");
    for (const cap of def.capabilities) {
      if (!this.granted.has(cap)) return; // silently drop; not visible to model
    }
    this.tools.set(def.name, def as ToolDefinition<unknown>);
  }

  freeze(): void { this.frozen = true; }

  describeTools(granted: ReadonlySet<Capability>): Array<{ name: string; description: string; inputSchema: unknown }> {
    return [...this.tools.values()].filter(t => [...t.capabilities].every(cap => granted.has(cap))).map((t) => ({
      name: t.name,
      description: t.description,
      inputSchema: z.toJSONSchema(t.schema, { io: "input" }),
    }));
  }

  async run(name: string, rawInput: unknown, ctx: ToolContext): Promise<NormalizedToolResult> {
    const def = this.tools.get(name);
    if (!def) return errorResult(ctx.toolCallId, "not_found");
    if (![...def.capabilities].every(cap => ctx.granted.has(cap)))
      return errorResult(ctx.toolCallId, "forbidden");
    let parsed: ReturnType<typeof def.schema.safeParse>;
    try {
      parsed = def.schema.safeParse(rawInput);
    } catch {
      // A throwing schema/refinement is an internal failure, not ordinary invalid input.
      return errorResult(ctx.toolCallId, "internal");
    }
    if (!parsed.success) return errorResult(ctx.toolCallId, "invalid_input");

    // The trusted caller supplies current request grants; object-level auth stays in its service boundary.
    if (ctx.signal.aborted) return errorResult(ctx.toolCallId, "cancelled");
    const ac = new AbortController();
    const onParent = () => ac.abort(ctx.signal.reason);
    ctx.signal.addEventListener("abort", onParent, { once: true });
    const timer = setTimeout(() => ac.abort(new Error("tool_timeout")), def.timeoutMs);
    const started = performance.now();
    try {
      const content = await def.handler(parsed.data, { ...ctx, signal: ac.signal });
      return { id: ctx.toolCallId, content, isError: false };
    } catch (e) {
      const code = ctx.signal.aborted ? "cancelled" : ac.signal.aborted ? "timeout" : classifyRegistryError(e);
      return errorResult(ctx.toolCallId, code);
    } finally {
      clearTimeout(timer);
      ctx.signal.removeEventListener("abort", onParent);
      try {
        void Promise.resolve(ctx.logger.info("tool_call", {
          name, ms: performance.now() - started, id: ctx.toolCallId,
        })).catch(() => { /* Best-effort asynchronous sink failure is contained too. */ });
      } catch {
        // This best-effort diagnostic sink must not replace a completed tool outcome.
      }
    }
  }
}

const PUBLIC_ERRORS = {
  invalid_input: "Tool arguments do not match the input schema.",
  not_found: "The requested tool or resource was not found.",
  forbidden: "This operation is not permitted.",
  cancelled: "The operation was cancelled.",
  timeout: "The operation timed out.",
  transient: "The operation is temporarily unavailable.",
  internal: "The tool could not complete the operation.",
} as const;
type ToolErrorCode = keyof typeof PUBLIC_ERRORS;

function errorResult(id: string, code: ToolErrorCode): NormalizedToolResult {
  return { id, content: JSON.stringify({ error: code, message: PUBLIC_ERRORS[code] }), isError: true };
}

function classifyRegistryError(e: unknown): ToolErrorCode {
  let msg: unknown;
  try {
    if (e instanceof Error && e.name === "AbortError") return "timeout";
    msg = e instanceof Error ? e.message : e;
  } catch {
    return "internal"; // Even an Error can have a throwing property getter.
  }
  if (typeof msg !== "string") return "internal";
  if (msg.includes("path outside workspace") || msg.includes("not permitted")) return "forbidden";
  if (msg.includes("ENOENT") || msg.includes("file_not_found")) return "not_found";
  if (msg.includes("EAGAIN") || msg.includes("EBUSY")) return "transient";
  return "internal";
}
```

This is a wiring sketch: production instrumentation must also record denied/invalid calls before these early returns. The timeout only signals cooperative handlers. A handler that ignores cancellation may keep running; bound isolated workers/processes where hard termination is required, and do not retry an unknown mutation outcome. A Node filesystem read does not become cancellable just because the context has a signal.

The injected logger here is best-effort diagnostics. If policy requires a durable audit record, establish that boundary before side effects and reconcile uncertain outcomes; throwing from final logging cannot undo a completed operation.

**Read-only default profile**

```typescript
const registry = new ToolRegistry(new Set(["read"]));
registry.register(readFileTool);
registry.register(listDirTool);
// writeFileTool with capability "write" is silently dropped — the model never sees it
registry.freeze();
```
