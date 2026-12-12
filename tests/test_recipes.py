"""Execute the documented recipes, with synthetic schema/handler dependencies.

Node type stripping checks behavior here, not TypeScript types or Zod integration.
"""
import re
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def recipe(resource, marker):
    blocks = re.findall(r"```typescript\n(.*?)\n```", (ROOT / resource).read_text(), re.S)
    matches = [block for block in blocks if marker in block]
    if len(matches) != 1:
        raise ValueError(f"{resource}: expected one recipe containing {marker!r}, found {len(matches)}")
    return matches[0]


class RecipeSelectionTests(unittest.TestCase):
    def test_missing_resource_fails_without_falling_back_to_entrypoint(self):
        with self.assertRaises(FileNotFoundError):
            recipe('typescript-cli-architect/missing.md', 'main().catch')

    def test_missing_and_ambiguous_markers_fail_instead_of_running_wrong_code(self):
        for marker in ['__missing_fixture_marker__', 'async function main()']:
            with self.subTest(marker=marker), self.assertRaisesRegex(ValueError, 'expected one recipe'):
                recipe('typescript-cli-architect/reference.md', marker)


@unittest.skipUnless(shutil.which("node"), "Node 22.6+ unavailable")
class RecipeTests(unittest.TestCase):
    def run_recipe(self, source, timeout=9):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / 'recipe.ts'
            path.write_text(source)
            return subprocess.run(['node', '--experimental-strip-types', str(path)],
                                  capture_output=True, text=True, timeout=timeout)

    def test_model_facing_errors_never_echo_handler_or_validation_values(self):
        source = recipe('tool-registry-architect/reference.md', 'export class ToolRegistry')
        driver = r'''
import assert from "node:assert/strict";
const secret = "SYNTHETIC_CREDENTIAL_813";
const registry = new ToolRegistry(new Set(["read"]));
const ctx = {signal:new AbortController().signal, granted:new Set(["read"]),
  workspaceRoot:"/synthetic", toolCallId:"fixture", logger:{info(){}}};
let calls = 0;
const base = {description:"synthetic", capabilities:new Set(["read"]), timeoutMs:20,
  schema:{safeParse:(data)=>({success:true,data})}};
for (const [name, value] of [["error", new Error(secret)], ["string", secret], ["object", {secret}]]) {
  registry.register({...base, name, handler:async()=>{calls++; throw value;}});
  const result = await registry.run(name, {}, ctx);
  assert.equal(result.isError, true);
  assert.equal(JSON.parse(result.content).error, "internal");
  assert.ok(!result.content.includes(secret));
}
registry.register({...base, name:"invalid", schema:{safeParse:()=>({success:false,error:{message:secret}})},
  handler:async()=>{calls++; return secret;}});
assert.equal(JSON.parse((await registry.run("invalid", {}, ctx)).content).error, "invalid_input");
assert.ok(!(await registry.run("invalid", {}, ctx)).content.includes(secret));
assert.ok(!(await registry.run(secret, {}, ctx)).content.includes(secret));
assert.equal(JSON.parse((await registry.run("error", {}, {...ctx,granted:new Set()})).content).error,"forbidden");
assert.equal(calls, 3);
registry.register({...base, name:"slow", handler:(_,ctx)=>new Promise((_,reject)=>
  ctx.signal.addEventListener("abort",()=>reject(new Error(secret)),{once:true}))});
assert.equal(JSON.parse((await registry.run("slow", {}, ctx)).content).error,"timeout");
const cancelled = new AbortController(); cancelled.abort(secret);
assert.equal(JSON.parse((await registry.run("slow", {}, {...ctx,signal:cancelled.signal})).content).error,"cancelled");
registry.register({...base,name:"ok",handler:async()=>"synthetic result"});
assert.equal((await registry.run("ok",{},ctx)).content,"synthetic result");
console.log("public errors, authorization, cancellation and success passed");
'''
        result = self.run_recipe(source + '\n' + driver)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_error_classification_handles_arbitrary_thrown_values(self):
        source = recipe('tool-registry-architect/reference.md', 'export class ToolRegistry')
        driver = r'''
import assert from "node:assert/strict";
const secret = "SYNTHETIC_CREDENTIAL_814";
const registry = new ToolRegistry(new Set(["read"]));
const ctx = {signal:new AbortController().signal, granted:new Set(["read"]),
  workspaceRoot:"/synthetic", toolCallId:"fixture", logger:{info(){}}};
const malformedError = new Error();
Object.defineProperty(malformedError, "message", {value: {secret}});
const unreadableError = new Error();
Object.defineProperty(unreadableError, "message", {get(){throw new Error(secret);}});
for (const value of [Object.create(null), {toString(){throw new Error(secret);}},
                     malformedError, unreadableError]) {
  registry.register({name:"throwing", description:"synthetic", capabilities:new Set(["read"]),
    timeoutMs:20, schema:{safeParse:(data)=>({success:true,data})},
    handler:async()=>{throw value;}});
  const result = await registry.run("throwing", {}, ctx);
  assert.equal(result.isError, true);
  assert.equal(JSON.parse(result.content).error, "internal");
  assert.ok(!result.content.includes(secret));
}
'''
        result = self.run_recipe(source + '\n' + driver)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_async_diagnostic_failure_does_not_escape_completed_tool(self):
        source = recipe('tool-registry-architect/reference.md', 'export class ToolRegistry')
        driver = r'''
import assert from "node:assert/strict";
const registry = new ToolRegistry(new Set(["read"]));
const ctx = {signal:new AbortController().signal, granted:new Set(["read"]),
  toolCallId:"fixture", workspaceRoot:"/synthetic",
  logger:{async info(){throw new Error("SYNTHETIC_DIAGNOSTIC_SECRET");}}};
registry.register({name:"ok", description:"synthetic", capabilities:new Set(["read"]),
  timeoutMs:20, schema:{safeParse:(data)=>({success:true,data})}, handler:async()=>"completed"});
assert.deepEqual(await registry.run("ok", {}, ctx), {id:"fixture",content:"completed",isError:false});
await new Promise(resolve=>setImmediate(resolve));
'''
        result = self.run_recipe(source + '\n' + driver)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertNotIn('SYNTHETIC_DIAGNOSTIC_SECRET', result.stderr)

    def test_epipe_during_shutdown_allows_cooperative_cleanup(self):
        source = recipe('typescript-cli-architect/reference.md', 'const ac = new AbortController')
        for signal, expected in [('SIGINT', 130), ('SIGTERM', 143)]:
            for stream in ['stdout', 'stderr']:
                with self.subTest(signal=signal, stream=stream):
                    driver = f'''
const keepAlive=setInterval(()=>{{}},50);
ac.signal.addEventListener("abort",()=>setTimeout(()=>{{
  clearInterval(keepAlive);
  console.log("cleanup-complete");
}},50),{{once:true}});
process.emit("{signal}");
process.{stream}.emit("error",Object.assign(new Error("synthetic"),{{code:"EPIPE"}}));
'''
                    result = self.run_recipe(source + '\n' + driver, timeout=3)
                    self.assertEqual(result.returncode, expected, result.stdout + result.stderr)
                    self.assertIn('cleanup-complete', result.stdout)

    def test_main_non_string_rejections_preserve_signal_status(self):
        boundary = recipe('typescript-cli-architect/reference.md', 'main().catch')
        for thrown in ['Object.create(null)', '{toString(){throw new Error("coercion failed");}}',
                       'Object.defineProperty(new Error(), "message", {get(){throw new Error("getter failed");}})']:
            for prior in [130, 143]:
                with self.subTest(thrown=thrown, prior=prior):
                    main = boundary.replace('/* ... */', f'throw {thrown};')
                    result = self.run_recipe(f'process.exitCode={prior};\n' + main)
                    self.assertEqual(result.returncode, prior, result.stdout + result.stderr)

    def test_retry_budget_counts_retries_after_the_initial_call(self):
        source = recipe('agentic-loop-engineer/reference.md', 'async function runWithRetry')
        driver = r'''
import assert from "node:assert/strict";
const tc={id:"fixture",name:"synthetic",input:{}};
const transient={id:tc.id,isError:true,content:JSON.stringify({error:"transient"})};
const success={id:tc.id,isError:false,content:"completed"};
let MAX_TOOL_RETRIES=0;
let calls=0;
const waits=[];
const delayMs=(retry)=>retry+1;
const sleep=async(ms)=>{waits.push(ms);};
assert.equal(await runWithRetry(async()=>{calls++;return transient;},true),transient);
assert.equal(calls,1); assert.deepEqual(waits,[]);
MAX_TOOL_RETRIES=1; calls=0;
assert.equal(await runWithRetry(async()=>++calls===1?transient:success,true),success);
assert.equal(calls,2); assert.deepEqual(waits,[1]);
calls=0; waits.length=0;
assert.equal(await runWithRetry(async()=>{calls++;return transient;},true),transient);
assert.equal(calls,2); assert.deepEqual(waits,[1]);
for (const [result,safe] of [[transient,false],
  [{...transient,content:JSON.stringify({error:"cancelled"})},true]]) {
  calls=0; waits.length=0;
  assert.equal(await runWithRetry(async()=>{calls++;return result;},safe),result);
  assert.equal(calls,1); assert.deepEqual(waits,[]);
}
'''
        result = self.run_recipe(source + '\n' + driver)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_stream_errors_preserve_prior_failure_or_signal_status(self):
        lifecycle = recipe('typescript-cli-architect/reference.md', 'const ac = new AbortController')
        for signal, expected in [(None, 0), ('SIGINT', 130), ('SIGTERM', 143)]:
            for code in ['EPIPE', 'EIO']:
                for stream in ['stdout', 'stderr']:
                    with self.subTest(signal=signal, error=code, stream=stream):
                        driver = f'process.emit("{signal}");\n' if signal else ''
                        driver += f'process.{stream}.emit("error", Object.assign(new Error("synthetic"), {{code:"{code}"}}));'
                        result = self.run_recipe(lifecycle + '\n' + driver)
                        status = expected if signal or code == 'EPIPE' else 1
                        self.assertEqual(result.returncode, status, result.stdout + result.stderr)
        result = self.run_recipe(lifecycle + '\nprocess.exitCode=2;\n'
                                 'process.stdout.emit("error", Object.assign(new Error("synthetic"), {code:"EPIPE"}));')
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)

    def test_validation_and_diagnostic_failures_preserve_safe_outcomes(self):
        source = recipe('tool-registry-architect/reference.md', 'export class ToolRegistry')
        driver = r'''
import assert from "node:assert/strict";
const secret = "SYNTHETIC_CREDENTIAL_815";
const registry = new ToolRegistry(new Set(["read"]));
const ctx = {signal:new AbortController().signal, granted:new Set(["read"]),
  workspaceRoot:"/synthetic", toolCallId:"fixture", logger:{info(){throw new Error(secret);}}};
let calls = 0;
const base = {description:"synthetic", capabilities:new Set(["read"]), timeoutMs:20,
  schema:{safeParse:(data)=>({success:true,data})}};
registry.register({...base, name:"refinement", schema:{safeParse(){throw new Error(secret);}},
  handler:async()=>{calls++; return "must not run";}});
const invalid = await registry.run("refinement", {}, ctx);
assert.equal(JSON.parse(invalid.content).error, "internal");
assert.ok(!invalid.content.includes(secret));
assert.equal(calls, 0);
registry.register({...base, name:"ok", handler:async()=>{calls++; return "completed";}});
assert.deepEqual(await registry.run("ok", {}, ctx), {id:"fixture", content:"completed", isError:false});
assert.equal(calls, 1);
registry.register({...base, name:"failed", handler:async()=>{throw new Error(secret);}});
const failed = await registry.run("failed", {}, ctx);
assert.equal(JSON.parse(failed.content).error, "internal");
assert.ok(!failed.content.includes(secret));
'''
        result = self.run_recipe(source + '\n' + driver)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_main_failure_is_nonzero_and_preserves_existing_status(self):
        boundary = recipe('typescript-cli-architect/reference.md', 'main().catch')
        boundary = boundary.replace('/* ... */', 'throw new Error("synthetic failure");')
        for prior in [None, 0, 2, 130, 143]:
            with self.subTest(prior=prior):
                source = f'process.exitCode={prior};\n' if prior is not None else ''
                result = self.run_recipe(source + boundary)
                self.assertEqual(result.returncode, prior or 1, result.stdout + result.stderr)

    def test_cli_fallback_does_not_log_untrusted_errors(self):
        boundary = recipe('typescript-cli-architect/reference.md', 'main().catch')
        for value in ['new Error("SYNTHETIC_467")', '"SYNTHETIC_467"', '{message:"SYNTHETIC_467"}']:
            with self.subTest(value=value):
                result = self.run_recipe(boundary.replace('/* ... */', f'throw {value};'))
                self.assertEqual(result.returncode, 1)
                self.assertTrue(result.stderr.strip())
                self.assertNotIn('SYNTHETIC_467', result.stdout + result.stderr)

    @unittest.skipUnless(os.name == 'posix', 'POSIX signals unavailable')
    def test_signal_exit_codes_for_cooperative_and_stuck_cleanup(self):
        source = recipe('typescript-cli-architect/reference.md', 'const ac = new AbortController')
        boundary = recipe('typescript-cli-architect/reference.md', 'main().catch')
        for sig, expected in [('SIGINT', 130), ('SIGTERM', 143)]:
            for cooperative in [True, False]:
                with self.subTest(signal=sig, cooperative=cooperative):
                    # Run the shown top-level catch too: an abort rejection must not overwrite 130/143.
                    main = boundary.replace('/* ... */', '''
  await new Promise((_,reject)=>ac.signal.addEventListener("abort",()=>{
    clearInterval(keepAlive); reject(new Error("synthetic abort"));
  },{once:true}));''') if cooperative else ''
                    driver = f'const keepAlive=setInterval(()=>{{}},50);\n{main}\nsetImmediate(()=>process.kill(process.pid,"{sig}"));'
                    # Cooperative cleanup must exit before the recipe's five-second fallback.
                    result = self.run_recipe(source + '\n' + driver, timeout=3 if cooperative else 9)
                    self.assertEqual(result.returncode, expected, result.stdout + result.stderr)
