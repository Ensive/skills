import assert from "node:assert/strict";
import fs, { type FileHandle } from "node:fs/promises";
import path from "node:path";
import { test, type TestContext } from "node:test";
import { runIndependent } from "./agent/parallel";
import { readBounded, resolveInside } from "./fs/workspace";
import { tempWorkspace } from "./temp";
import { readFileTool, ToolRegistry, type ToolContext } from "./tools/registry";

async function workspace(t: TestContext) {
  const parent = await tempWorkspace(t);
  const root = path.join(parent, "work");
  await fs.mkdir(root);
  await fs.writeFile(path.join(root, "ok"), "abc");
  return root;
}

const secret = "SYNTHETIC_470";
const ctx: ToolContext = {
  signal: new AbortController().signal, granted: new Set(["read"]), workspaceRoot: "",
  toolCallId: "call", logger: { info() {} },
};
function failure(result: Awaited<ReturnType<ToolRegistry["run"]>>, code: string) {
  assert.equal(result.id, "call");
  assert.equal(result.isError, true);
  assert.equal(JSON.parse(result.content).error, code);
  assert.ok(!result.content.includes(secret));
}

test("Zod input schema, registration, invocation grants and real read", async t => {
  const registry = new ToolRegistry(ctx.granted);
  registry.register(readFileTool);
  registry.register({ ...readFileTool, name: "blocked", capabilities: new Set(["write"]) });
  registry.freeze();
  assert.deepEqual(registry.describeTools(new Set()), []);
  const tools = registry.describeTools(ctx.granted);
  assert.deepEqual(tools.map(x => x.name), ["read_file"]);
  assert.deepEqual((tools[0].inputSchema as { required: string[] }).required, ["path"]);
  const run = (input: unknown) => registry.run("read_file", input, ctx);
  for (const invalid of [{ path: "" }, { path: secret, maxBytes: -1 }, { path: secret, maxBytes: 1048577 }])
    failure(await run(invalid), "invalid_input");
  failure(await registry.run("blocked", {}, ctx), "not_found");
  failure(await registry.run("read_file", { path: "ok" }, { ...ctx, granted: new Set() }), "forbidden");
  const workspaceRoot = await workspace(t);
  assert.deepEqual(await registry.run("read_file", { path: "ok", maxBytes: 3 }, { ...ctx, workspaceRoot }),
    { id: "call", content: "abc", isError: false });
});

test("parallel calls retain their own IDs and current request grants", async t => {
  const registry = new ToolRegistry(ctx.granted);
  registry.register(readFileTool);
  const request = { ...ctx, workspaceRoot: await workspace(t) };
  const calls = ["a", "b"].map(id => ({ id, name: "read_file", input: { path: "ok" } }));
  assert.deepEqual(await runIndependent(calls, registry, request),
    calls.map(({ id }) => ({ id, content: "abc", isError: false })));
  const denied = await runIndependent(calls, registry, { ...request, granted: new Set() });
  assert.deepEqual(denied.map(r => [r.id, r.isError, JSON.parse(r.content).error]),
    [["a", true, "forbidden"], ["b", true, "forbidden"]]);
});

test("registered permissions and handler survive edits to the source definition", async () => {
  const registry = new ToolRegistry(ctx.granted);
  const definition = { ...readFileTool, capabilities: new Set(ctx.granted), handler: async () => "original" };
  registry.register(definition);
  registry.freeze();
  definition.capabilities.clear();
  definition.handler = async () => "replaced";
  assert.deepEqual(registry.describeTools(new Set()), []);
  const input = { path: "ok" };
  failure(await registry.run("read_file", input, { ...ctx, granted: new Set() }), "forbidden");
  assert.equal((await registry.run("read_file", input, ctx)).content, "original");
});

test("class-based definitions retain getters and the handler receiver", async () => {
  class Echo {
    #prefix = "test:";
    get name() { return "echo"; }
    description = "Fixture";
    schema = readFileTool.schema;
    capabilities = new Set(ctx.granted);
    timeoutMs = 100;
    async handler({ path }: { path: string }) { return this.#prefix + path; }
  }
  const registry = new ToolRegistry(ctx.granted);
  registry.register(new Echo());
  registry.freeze();
  assert.deepEqual(await registry.run("echo", { path: "ok" }, ctx),
    { id: "call", content: "test:ok", isError: false });
});

test("synthetic secrets in thrown values stay out of public errors", async () => {
  const registry = new ToolRegistry(ctx.granted);
  for (const [i, value] of [new Error(secret), secret, { secret }].entries()) {
    const name = "throw" + i;
    registry.register({ ...readFileTool, name, handler: async () => { throw value; } });
    failure(await registry.run(name, { path: "ok" }, ctx), "internal");
  }
});

test("cancellation before and during cooperative work, then timeout", async () => {
  let starts = 0;
  const registry = new ToolRegistry(ctx.granted);
  registry.register({ ...readFileTool, timeoutMs: 30, handler: (_, { signal }) => {
    starts++;
    return new Promise<string>((_, reject) =>
      signal.addEventListener("abort", () => reject(signal.reason), { once: true }));
  } });
  const parent = new AbortController();
  const run = (signal: AbortSignal) => registry.run("read_file", { path: "ok" }, { ...ctx, signal });
  const active = run(parent.signal);
  parent.abort(secret);
  failure(await active, "cancelled");
  failure(await run(parent.signal), "cancelled");
  assert.equal(starts, 1);
  failure(await run(ctx.signal), "timeout");
});

test("a late handler resolution cannot turn an abort into success", async () => {
  const registry = new ToolRegistry(ctx.granted);
  registry.register({ ...readFileTool, timeoutMs: 30, handler: (_, { signal }) =>
    new Promise<string>(resolve => signal.addEventListener("abort", () => resolve(secret), { once: true }))
  });
  const parent = new AbortController();
  const active = registry.run("read_file", { path: "ok" }, { ...ctx, signal: parent.signal });
  parent.abort();
  failure(await active, "cancelled");
  failure(await registry.run("read_file", { path: "ok" }, ctx), "timeout");
});

test("transport decoding, absolute paths and symlink targets", async t => {
  const root = await workspace(t);
  const outside = path.join(root, "..", "work-other");
  await fs.mkdir(outside);
  await fs.writeFile(path.join(outside, "file"), "outside");
  const encoded = "%2e%2e%2fwork-other%2ffile";
  await fs.writeFile(path.join(root, encoded), "literal");
  assert.equal(await fs.readFile(await resolveInside(root, encoded), "utf8"), "literal");
  for (const raw of ["../work-other/file", "a/../ok", path.join(root, "ok"), "\0", decodeURIComponent(encoded)])
    await assert.rejects(resolveInside(root, raw), /invalid path/);
  await fs.symlink(path.join(outside, "file"), path.join(root, "leaf"));
  await fs.symlink(outside, path.join(root, "parent"));
  for (const raw of ["leaf", "parent/file"])
    await assert.rejects(resolveInside(root, raw), /outside workspace/);
  await fs.symlink("ok", path.join(root, "inside"));
  assert.equal(await resolveInside(root, "inside"), await fs.realpath(path.join(root, "ok")));
});

test("filename identity follows the host filesystem", async t => {
  const root = await workspace(t);
  const nfc = "caf\u00e9";
  const nfd = nfc.normalize("NFD");
  await fs.writeFile(path.join(root, nfc), "one");
  try {
    await fs.writeFile(path.join(root, nfd), "two", { flag: "wx" });
  } catch (e) {
    if ((e as NodeJS.ErrnoException).code !== "EEXIST") throw e;
  }
  for (const raw of [nfc, nfd]) {
    const expected = await fs.stat(path.join(root, raw));
    const actual = await fs.stat(await resolveInside(root, raw));
    assert.deepEqual([actual.dev, actual.ino], [expected.dev, expected.ino]);
  }
});

test("read caps, descriptor stat, growth and cleanup on success and failure", async t => {
  const root = await workspace(t);
  const file = path.join(root, "ok");
  for (const cap of [-1, 0.1, 1048577]) await assert.rejects(readBounded(file, cap), /invalid byte/);
  const open = fs.open;
  const handles: FileHandle[] = [];
  let stats = 0;
  let grow = false;
  t.mock.method(fs, "open", async (...args: Parameters<typeof open>) => {
    const fd = await open(...args);
    handles.push(fd);
    const stat = fd.stat.bind(fd);
    t.mock.method(fd, "stat", async () => {
      stats++;
      const result = await stat();
      if (grow) await fs.appendFile(file, "!");
      return result;
    });
    return fd;
  });
  assert.equal((await readBounded(file, 3)).toString(), "abc");
  await assert.rejects(readBounded(file, 2), /invalid file or size/);
  await assert.rejects(readBounded(root, 3), /invalid file or size/);
  grow = true;
  await assert.rejects(readBounded(file, 3), /file exceeds cap/);
  assert.equal(stats, 4);
  assert.equal(handles.length, 4);
  for (const fd of handles) assert.equal(fd.fd, -1);
});
