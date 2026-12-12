"""Compile the published Markdown recipes together in a disposable Node project."""
import shutil
import subprocess
import tempfile
from pathlib import Path

from test_recipes import recipe

FIXTURE = Path(__file__).parent / "fixtures" / "recipe-typescript"
REGISTRY = "tool-registry-architect/reference.md"
LOOP = "agentic-loop-engineer/reference.md"
CLI = "typescript-cli-architect/reference.md"


def main():
    with tempfile.TemporaryDirectory(prefix="skill recipes ") as temp:
        root = Path(temp)
        for name in ("package.json", "package-lock.json", "recipes.test.ts"):
            shutil.copyfile(FIXTURE / name, root / name)
        sources = {
            "agent/types.ts": recipe(LOOP, "export type NormalizedToolCall"),
            "agent/parallel.ts": (
                'import type { NormalizedToolCall, NormalizedToolResult } from "./types";\n'
                'import type { ToolContext, ToolRegistry } from "../tools/registry";\n'
                + recipe(LOOP, "export async function runIndependent")
            ),
            "temp.ts": recipe("integration-tester/references/typescript.md", "export async function tempWorkspace"),
            "fs/workspace.ts": recipe("secure-filesystem-access/reference.md", "async function resolveInside")
            + "\nexport { resolveInside, readBounded };",
            "tools/registry.ts": recipe(REGISTRY, "export interface ToolContext")
            + "\n" + recipe(REGISTRY, "export class ToolRegistry"),
            "cli.ts": recipe(CLI, "const ac = new AbortController") + "\n" + recipe(CLI, "main().catch"),
        }
        for name, source in sources.items():
            (root / name).parent.mkdir(exist_ok=True)
            (root / name).write_text(source + "\n", encoding="utf-8")

        def run(*cmd, timeout=30):
            subprocess.run(cmd, check=True, cwd=root, timeout=timeout)

        run("npm", "ci", "--ignore-scripts", "--no-audit", "--no-fund", timeout=120)
        run("node_modules/.bin/tsc", "--strict", "--target", "ES2022", "--module", "Node16",
            "--esModuleInterop", "--outDir", "dist", "recipes.test.ts", "cli.ts", timeout=60)
        run("node", "dist/cli.js")
        run("node", "--test", "dist/recipes.test.js")


if __name__ == "__main__":
    main()
