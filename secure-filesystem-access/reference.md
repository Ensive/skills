# Filesystem implementation limits and recipes

## Project contract

Choose the existing filesystem module. `resolveInside(root, raw)` and `readBounded(path, cap)` below are Node implementation examples, not required exports or proof of containment under concurrent attackers. No sibling skill is a required dependency.

## Writes and mutable directories

A parent `realpath` check plus `O_NOFOLLOW` on the leaf does not prevent ancestor replacement. `fstat` on a followed symlink reports its target; it cannot prove that no symlink was followed. Opening with `O_TRUNC` can destroy content before post-open checks run.

For attacker-mutable trees, select an OS containment strategy with verified semantics: descriptor-relative traversal with appropriate no-follow/beneath constraints, a restricted process/container filesystem, or a trusted service owning all mutation. Node's portable path API is not a complete equivalent of Linux `openat2` containment. If the required primitive is unavailable, fail closed for the unsafe operation and report the limitation.

For trusted directories, create a new temporary file with exclusive creation in the verified target directory, bounded content and intended permissions; flush according to durability requirements, then atomically replace only under the application's overwrite policy. Atomic rename is not itself an authorization or containment guarantee. Test failures before/after creation and cleanup. Keep existing file content intact on validation failure.

## Scoped realpath cache (conditional)

Consider a cache only after measuring and proving directory/link stability for its lifetime. Request scope alone does not protect against an external writer changing a link during that request. Key by canonical root and input identity; bound entries, invalidate on controlled mutation/root change, and never share across tenants. If external mutation is possible, omit the cache or use a trusted filesystem snapshot. Optional help: program-performance-optimizer for measurement.

## Threat coverage template

| Threat | Evidence required | Status |
| --- | --- | --- |
| Traversal and absolute paths | Target-OS path cases; transport decoding cases | verified / gap / out of scope |
| Symlink or hard-link exposure | Actual allowed link policy and adversarial fixtures | verified / gap / out of scope |
| Mutable ancestors | OS containment or explicit trusted-tree assumption | verified / gap / out of scope |
| Oversize/growing files | Cap + one-byte detection; cleanup on failure | verified / gap / out of scope |
| Unsafe writes | No truncation before validation; overwrite and cleanup tests | verified / gap / out of scope |
| Filename identity | Literal percent, Unicode, drive/case behavior on target OS | verified / gap / out of scope |

Map reachable gaps to impact/likelihood with optional typescript-security-auditor help for TypeScript systems. Do not infer severity from a checkbox alone.

Source checked 2026-10-30: [Node filesystem documentation](https://nodejs.org/api/fs.html). The snippets are bounded examples, not a certified sandbox or a tested Windows implementation.

## Implementation examples

Node/POSIX-oriented examples for a root whose ancestors are not attacker-mutable. These are not a race-proof sandbox. `realpath` then `open` can race; `O_NOFOLLOW` protects only the final component. `fstat` describes the opened object, not whether it stayed beneath the root. For hostile mutable trees, require OS-enforced containment or verified descriptor-relative traversal; do not claim this path recipe is sufficient.


**Node path validation and bounded read (trusted ancestor directories)**

```typescript
import path from "node:path";
import fs from "node:fs/promises";

function assertInsideRoot(root: string, candidate: string): string {
  const relative = path.relative(root, candidate);
  if (relative === ".." || relative.startsWith(".." + path.sep) || path.isAbsolute(relative))
    throw new Error("path outside workspace");
  return candidate;
}

async function resolveInside(workspaceRoot: string, raw: string): Promise<string> {
  if (/[\x00-\x1f]/.test(raw) || raw.length > 4096 || path.isAbsolute(raw))
    throw new Error("invalid path");
  // Reject traversal syntax by contract; literal percent characters are unchanged.
  if (raw.split(/[\\/]/).includes("..")) throw new Error("invalid path");
  const root = await fs.realpath(workspaceRoot);
  const candidate = assertInsideRoot(root, path.resolve(root, raw));
  return assertInsideRoot(root, await fs.realpath(candidate));
}

async function readBounded(real: string, maxBytes: number): Promise<Buffer> {
  if (!Number.isSafeInteger(maxBytes) || maxBytes < 0 || maxBytes > 1_048_576)
    throw new Error("invalid byte limit");
  const fd = await fs.open(real, "r");
  try {
    const st = await fd.stat();
    if (!st.isFile() || st.size > maxBytes) throw new Error("invalid file or size");
    // Allocate against the cap, not a possibly stale initial stat size.
    const buf = Buffer.alloc(maxBytes + 1);
    let read = 0;
    while (read < buf.length) {
      const { bytesRead } = await fd.read(buf, read, buf.length - read, read);
      if (bytesRead === 0) break;
      read += bytesRead;
    }
    if (read > maxBytes) throw new Error("file exceeds cap");
    return buf.subarray(0, read);
  } finally {
    await fd.close();
  }
}
```

Resolve the path once using the actual transport contract. This bounded read does not prevent ancestor swaps, hard-link exposure, blocking special-file opens or changes after EOF. Use trusted immutable test directories for this example; strengthen the OS boundary for adversarial writers. Choose Windows-specific policy for drive paths, alternate streams and case/normalization rules rather than claiming POSIX parity.

**Read-only tool default**

```typescript
if (operation === "write" && !ctx.allowWrite) {
  throw new Error("write not permitted");
}
```
