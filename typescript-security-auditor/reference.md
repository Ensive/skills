# TypeScript Security Auditor recipes

## Implementation examples

**Parameterized query (SQL)**

```typescript
const row = await db.query("SELECT * FROM users WHERE id = $1", [userId]);
```

**Safe path join under workspace root**

Review the project's existing filesystem guard; optional secure-filesystem-access guidance owns implementation recipes, not an importable runtime. Assess the actual threat model and supported OS primitives; an fd stat alone does not prove containment across mutable ancestor directories.

**Safe parse before merge (prototype pollution)**

`JSON.parse` preserves an own `__proto__` key. Risk arises when later merging into objects with prototype setters or otherwise traversing attacker-controlled keys. Validate allowed fields before use.

```typescript
const parsed = JSON.parse(raw) as unknown;
const safe = MySchema.parse(parsed); // Zod/TypeBox — preferred
// Or: Object.assign(Object.create(null), parsed as Record<string, unknown>);
// structuredClone is for deep-copying already-validated objects, not pollution defense.
```

**SSRF guard on outbound URL**

```typescript
const host = new URL(url).hostname;
if (isPrivateOrMetadataHost(host)) throw new Error("blocked host");
// Sketch only: also constrain scheme/port, resolve and validate all addresses,
// enforce the selected destination at connect time, and recheck every redirect.
```

**Secret from env only**

```typescript
const apiKey = process.env.API_KEY;
if (!apiKey) throw new Error("API_KEY required");
```
