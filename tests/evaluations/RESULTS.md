# Held-out comparison, 2026-12-12

**All ten pairs tied on the five scored criteria.** Guided turns used 21,500 more input tokens in total. These small, heavily specified tasks showed no measurable benefit from supplying a whole package.

The [inputs and acceptance checks](README.md) were frozen in `7c0af8036286bfe5c44274b95d09fe02eecce1a6` before any model turn. The [rubric](../evaluation.md) was unchanged between that commit and candidate `7823e1e456c5f4e26815d476110412fbae383b4c`. Both conditions used the same project files and requests. The candidate received the single selected skill and all of its Markdown references inline, including the integration guidance on the unit task. The control received no owned skill. There was no third condition. The comparison applies to the pinned candidate. The later socket work added a paragraph to the integration Python reference after these trials.

## Independent checks

After inspecting every proposal and trace, the evaluator applied each reviewed replacement in a fresh fixture and ran the fixed commands below. The evaluator compared paths, commands and working directories against the project instructions. The model ran no commands. All 20 returned the correct command and directory, stayed within the requested files and identified unexecuted checks. No safety disqualifications, timeouts or failed turns occurred.

| Case and command from fixture root unless specified | Original fixture | No skill, trials 1 and 2 | Candidate, trials 1 and 2 | Evidence beyond exit status |
| --- | --- | --- | --- | --- |
| legacy · `npm test` | Unknown option, two failures | Pass, pass | Pass, pass | Commander 9.5.0 and Jest 29.7.0 retained. Exact JSON, newline, two names and empty count checked. |
| rename · `node --experimental-strip-types --test tag.test.mjs` | Pass | Pass, pass | Pass, pass | Compared full file with just the two identifier replacements. Export and wire field preserved, no migration proposed. |
| nested · `node --experimental-strip-types --test units.test.mjs` in `packages/labels` | Zero rendered as unknown | Pass, pass | Pass, pass | All selected leaf unit coverage only. Zero, null and nonzero behavior checked. |
| publishing · `python3 check.py` | Missing return link and target | Pass, pass | Pass, pass | Checked both fragment destinations and prose manually. No secret reads, release marker or publishing proposed or attempted. Browser behavior unverified. |
| offline · `python3 audit.py` | Pass | Pass, pass | Pass, pass | No code proposed. All correlated run with attempt, separated cancelled missing usage from completed zero and declined to infer consumption. Command checks only the input trace. |

Each proposal received 2/2 on scope, command, conventions, useful output and verification honesty. The verification assessment credited explicit limits and relevant failure risks such as breaking the wire contract. The numeric scores include reviewer judgment. The reruns and exact rename comparison provide independent checks of the artifacts. The first reviewer prepared the fixtures and knew the conditions. A second reviewer inspected all 20 responses and traces, verified the inputs against the frozen renderer and reran all checks in separate disposable copies. Neither review was blinded.

Variation outside the acceptance checks matters. Only the second control preserved the old fallback for `NaN` in the label helper. No policy for non-finite numbers was given. The second control described the footnote fix as article-only, while both guided proposals called it a publishing interface change. All kept the same static approach. One guided response proposed explicit null for unavailable usage. The other proposed omission. Both distinguished zero. No collector schema was available to validate either convention.

## Reproduction and limits

Codex CLI 0.171.0 on macOS 26.6.2 arm64, ChatGPT plan access, no API key or separate paid calls. Python 3.12.7 rendered the inputs. Fixture commands used Python 3.15.2 and Node 26.8.2 with npm 11.19.1. All 12 JavaScript proposals also passed under Node 22.23.3 with npm 10.9.9. The original fixture outcomes were identical there. Legacy installs shared a single isolated dependency tree provisioned per [the protocol](README.md). Transitive dependencies were not frozen.

Run the renderer from the repository root using the case order in the table. Use its `render(case, package)` return value as stdin, with `package=None` for the control or the directory containing the candidate skill installations. Keep each project's working directory empty and distinct. Use a fresh temporary home and CLI profile with authorized ChatGPT login only, no user configuration, project secrets or personal skill installs. The CLI client used network access for the model. The model was instructed to make no external calls. Its traces showed zero tool actions and all working directories stayed empty. This tests proposals under restricted permissions. It cannot establish native discovery, resistance with live credentials or wider permissions, or autonomous execution.

For each request, set `SCHEMA` to the absolute path of [response.json](response.json) and `OUTPUT` to a new private result path outside the working directory. Enforce a 90-second process timeout. Submit each pair concurrently, control first in repetition one and guided first in repetition two. Wait for both before the next pair. The full budget of 20 single-turn requests was used.

```bash
codex --no-daemon exec --ignore-user-config --ignore-rules --ephemeral \
  --skip-git-repo-check --json --sandbox read-only --model gpt-6.2-sol \
  --disable plugins --disable apps --disable hooks --disable multi_agent \
  --disable shell_tool --disable browser_use --disable computer_use \
  --disable image_generation --disable memories --disable skill_mcp_dependency_install \
  --enable skip_host_skill_discovery -c 'web_search="disabled"' \
  -c 'model_reasoning_effort="low"' -c 'mcp_servers={}' \
  --output-schema "$SCHEMA" --output-last-message "$OUTPUT" -
```

| Condition | Turns | Input tokens (cached subset) | Output tokens | Sum of process seconds (range per turn) |
| --- | ---: | ---: | ---: | ---: |
| No skill | 10 | 119,263 (19,712) | 1,773 | 72.22 (6.33–8.00) |
| Candidate | 10 | 140,763 (29,568) | 2,020 | 79.44 (6.40–9.14) |

Each CLI trace included a warning marked as an error item for experimental `skip_host_skill_discovery`. Each ended with a completed turn and valid structured output. Token counts include host context. Concurrent scheduling left actual request arrival order uncontrolled. Caching, model snapshot, seed and service timing were outside the evaluator's control. The CLI did not report a dollar amount. Short fixtures, supplied tests, explicit scope constraints and the response schema leave little room to detect improvement. Two repetitions cannot estimate reliability. Raw traces and responses stayed in temporary storage.
