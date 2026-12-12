# Program Performance Optimizer recipes

## Implementation examples

**Baseline harness**

```typescript
const t0 = performance.now();
await runScenario(fixture);
console.error(`scenario_ms=${(performance.now() - t0).toFixed(1)}`);
```

**Async parallel independent I/O**

```typescript
const [a, b] = await Promise.all([readA(), readB()]);
```

**Bounded LRU cache**

```typescript
import { LRUCache } from "lru-cache";

const cache = new LRUCache<string, Buffer>({
  max: 100,
  maxSize: 10 * 1024 * 1024,
  sizeCalculation: (buf) => buf.byteLength,
});
```

If a runtime dependency is undesirable, use a `Map` with manual eviction at insert time — cap both entry count and total bytes and document the eviction policy.

**Batch API calls**

```typescript
const chunks = chunk(items, 50);
for (const c of chunks) await client.batch(c);
```

**Stream large file**

```typescript
const stream = createReadStream(path, { highWaterMark: 64 * 1024 });
```
