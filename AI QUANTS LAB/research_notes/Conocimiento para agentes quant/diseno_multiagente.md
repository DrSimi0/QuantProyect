# Multi-agent LLM coding workflows: orchestrator + cheaper subagents (Claude Code and Google Antigravity)

Research date: 2026-12-01. Sources are primary docs unless stated. Claude Code docs pages are very long; fetches covered roughly the first 100k characters of each, so late sections (e.g. skill description budget details, later hook events) were not read.

## 1. How to write subagent descriptions and system prompts so the orchestrator delegates correctly

### Takeaway
Delegation is driven by the `description` field (Claude Code and Antigravity both say so). Subagents start with a fresh context, so the orchestrator's brief must be self-contained: objective, output format, tools/sources, boundaries. Anthropic's research-system post attributes duplicated work and gaps to vague briefs.

### Cited Findings
- Claude delegates to a subagent when a task matches its `description`; only `name` and `description` are required in frontmatter; the markdown body is the system prompt; subagents get that prompt plus basic environment details, not the full Claude Code system prompt. — [Claude Code subagents](https://code.claude.com/docs/en/sub-agents)
- Keep `description` fields short; Claude Code warns at startup when all non-built-in subagent descriptions exceed 15,000 tokens. — [Claude Code subagents](https://code.claude.com/docs/en/sub-agents)
- Each subagent starts fresh: no conversation history or previously-read files. It does receive its own CLAUDE.md files (unless `omitClaudeMd`), a git status snapshot, and preloaded skills. Persistent knowledge must come via the `memory` field, preloaded `skills`, or the prompt. — [Claude Code subagents](https://code.claude.com/docs/en/sub-agents)
- Anthropic: delegate with full briefs — each subagent needs "an objective, an output format, guidance on the tools and sources to use, and clear task boundaries"; vague briefs caused duplicated searches and gaps. — [How we built our multi-agent research system](https://www.anthropic.com/engineering/multi-agent-research-system)
- Anthropic: scale effort to complexity and embed that in prompts: simple fact-finding = 1 agent, 3-10 tool calls; comparisons = 2-4 subagents, 10-15 calls each; complex = 10+ subagents. Observed failure: spawning 50 subagents for simple queries. — [Multi-agent research system](https://www.anthropic.com/engineering/multi-agent-research-system)
- Anthropic: each tool needs a distinct purpose and clear description; prefer heuristics over rigid rules, with explicit guardrails against runaway behavior; a tool-testing agent that rewrote flawed tool descriptions cut task completion time by 40%. — [Multi-agent research system](https://www.anthropic.com/engineering/multi-agent-research-system)
- Anthropic "Building effective agents": find the simplest solution and add complexity only when it measurably helps; orchestrator-workers fits cases where subtasks "aren't pre-defined, but determined by the orchestrator"; invest in tool docs ("poka-yoke your tools": change arguments so mistakes are harder). — [Building effective agents](https://www.anthropic.com/engineering/building-effective-agents)
- Anthropic: multi-agent uses ~15x tokens of chat (agents ~4x); heavily interdependent work "such as most coding" is a poor fit; worthwhile when task value is high and work parallelizes. — [Multi-agent research system](https://www.anthropic.com/engineering/multi-agent-research-system)
- Claude Code best practices: subagents pay off for high-volume output isolation, independent reviewers who have not seen the code's reasoning, and tool-restricted roles; cost is mostly tokens, and a fresh subagent must re-gather context so it can be slower than doing the task in the main thread. — [Claude Code best practices](https://code.claude.com/docs/en/best-practices)
- Best-practices example reviewer: `tools: Read, Grep, Glob` (cannot edit; enforced by harness not prompt), prompted to compare against SPEC.md, "report gaps that affect correctness and skip style" — the doc warns a reviewer asked to find problems will always find something, so scope it. — [Claude Code best practices](https://code.claude.com/docs/en/best-practices)
- Antigravity: the `description` field "tells the planner when to delegate"; subagents do not inherit the parent's conversation history; the parent calls `invoke_subagent` with a role and initial prompt. — [Antigravity subagents](https://antigravity.google/docs/subagents)
- Subagents can write outputs to external storage (files) and pass lightweight references to the coordinator, reducing relay loss and token overhead; best for structured outputs (reports, code, data). — [Multi-agent research system](https://www.anthropic.com/engineering/multi-agent-research-system)

### Inferences
- Practical template for a description: "<role>. Use when <trigger conditions>. Input: <what the orchestrator must pass>. Returns: <format, max N lines>. Do not use for <neighbouring roles>." Keep under ~2-3 sentences (descriptions load every session).
- Report format in the body should specify a hard cap (e.g. "<=15 lines; findings as `file:line | severity | claim | evidence`; end with PASS/FAIL"), and "write long artifacts to a file and return the path" so the orchestrator context stays small.
- For quant work, require inputs by path (data file, config, seed, date range) rather than pasted content.
- Put explicit effort-scaling rules and a "do not spawn subagents for tasks under X" rule in the orchestrator prompt, since over-delegation is a documented failure mode.

### Gaps
- No official numeric guidance found for ideal subagent prompt length or report length limits; the 15k-token description total warning is the only hard number found.

## 2. Token-saving patterns

### Takeaway
Biggest levers: (a) route simple subagent work to Haiku/Sonnet and keep Opus for orchestration; (b) isolate verbose output in subagents; (c) skills with progressive disclosure instead of long CLAUDE.md; (d) hooks/scripts doing deterministic filtering and checks; (e) short CLAUDE.md, `/clear`, specific prompts; (f) prompt caching handled automatically but broken by changing prefix.

### Cited Findings
- Model routing: Sonnet handles most coding; reserve Opus for complex architecture/multi-step reasoning; a switch to Opus also applies to subagents that inherit the session model; use `model: haiku` for simple subagent tasks. — [Claude Code costs](https://code.claude.com/docs/en/costs)
- Model resolution order for subagents: per-invocation `model` parameter, then the definition's `model`, then `CLAUDE_CODE_SUBAGENT_MODEL`, then the parent's model; `CLAUDE_CODE_SUBAGENT_MODEL_FORCE=1` overrides all. Values: `sonnet`, `opus`, `haiku`, `fable`, full ID, or `inherit`. — [Claude Code subagents](https://code.claude.com/docs/en/sub-agents)
- Built-in helper subagents: `statusline-setup` on Sonnet, `claude-code-guide` and `web-fetch` on Haiku. — [Claude Code subagents](https://code.claude.com/docs/en/sub-agents)
- Effort: thinking tokens are billed as output; lower `/effort` for simple tasks; thinking cannot be disabled on Opus 5.5, Sonnet 5.5, Haiku 5.5 or Fable models; subagent frontmatter supports `effort` (low through max). — [Claude Code costs](https://code.claude.com/docs/en/costs); [subagents](https://code.claude.com/docs/en/sub-agents)
- Skills: only name+description load at startup; full SKILL.md body loads on invocation; supporting files (reference.md, examples.md, scripts/) are read/executed only when needed; keep SKILL.md under 500 lines; description plus `when_to_use` truncated at 1,536 chars in the listing (key use case first). After compaction, invoked skills are re-attached keeping the first 5,000 tokens each within a 25,000-token combined budget. — [Claude Code skills](https://code.claude.com/docs/en/skills)
- Move workflow-specific instructions out of CLAUDE.md into skills; keep CLAUDE.md under ~200 lines; only include what Claude cannot work out from the code. — [costs](https://code.claude.com/docs/en/costs); [best practices](https://code.claude.com/docs/en/best-practices)
- Hooks can preprocess data before the model sees it (e.g. grep ERROR from a 10,000-line log; PreToolUse hook rewriting `npm test` to `| tail -n 100` via `updatedInput`). — [Claude Code costs](https://code.claude.com/docs/en/costs)
- Prefer CLI tools over MCP servers where possible (no per-tool listing); MCP tool definitions are deferred by default; disable unused servers; code-intelligence plugins reduce exploratory file reads. — [Claude Code costs](https://code.claude.com/docs/en/costs)
- Context cost: full conversation is sent with every request (re-read at cached rate); first message after the cache lifetime misses cache; every subagent adds its own requests; `/clear` between tasks is free; `/usage` attributes usage to skills, subagents, plugins, MCP servers and gives recommendations. Prompt-cache stats line (`Prompt cache (main)`) covers the main conversation only, not subagents. — [Claude Code costs](https://code.claude.com/docs/en/costs)
- Agent teams use ~7x tokens of standard sessions (plan mode teammates); use Sonnet for teammates, keep teams small. — [Claude Code costs](https://code.claude.com/docs/en/costs)
- Subagents: use `Agent(worker, researcher)` in `tools` to allowlist spawnable types; up to 3 nesting layers by default (`CLAUDE_CODE_MAX_SUBAGENT_SPAWN_DEPTH`, 1 disables nesting); at least 20 concurrent. — [Claude Code subagents](https://code.claude.com/docs/en/sub-agents) (note: the page text contained a conflicting older claim that subagents cannot spawn subagents; the fetched summary judged the page's own nesting section authoritative)
- Anthropic research system: lead saves plan to memory (context past 200k tokens is truncated); agents summarize completed phases and store key info externally; token usage explained 80% of performance variance on BrowseComp, so cutting tokens trades off against quality. — [Multi-agent research system](https://www.anthropic.com/engineering/multi-agent-research-system)
- Subagent frontmatter also offers `maxTurns`, `memory` (persistent MEMORY.md, first 200 lines/25KB loaded), `skills` (preload up to 32), `isolation: worktree`, `omitClaudeMd` (skip CLAUDE.md for lean workers), `autoCompactWindow`. — [Claude Code subagents](https://code.claude.com/docs/en/sub-agents)
- Antigravity skills: same progressive disclosure (names/descriptions each turn, full SKILL.md on activation); treat scripts as black boxes and have the agent run `--help` instead of reading source; keep skills focused on one task; description in third person with keywords. — [Antigravity skills](https://antigravity.google/docs/skills)
- Antigravity subagents `model` field: `inherit` (default), `flash`, or `pro`. — [Antigravity subagents](https://antigravity.google/docs/subagents)

### Inferences
- A cost-effective quant-lab layout: Opus (or Sonnet) orchestrator with short CLAUDE.md; Haiku for file-finding/log-digesting/data-validation; Sonnet for coding, backtest implementation and reviewing; Opus only for design decisions and final adjudication. `omitClaudeMd: true` on narrow workers cuts per-spawn context.
- Put deterministic quant checks (lookahead/leakage lints, unit tests, metric recomputation scripts, data schema checks) in scripts in a skill's `scripts/` or in hooks so no LLM tokens are spent on them.
- Passing file paths + having workers write to disk and return a 5-15 line summary applies the Anthropic "artifact reference" pattern.
- Avoid redundant file reads by having the orchestrator hand the worker exact paths/line ranges and by keeping a repo-map skill (per costs doc, a codebase-overview skill saves exploration).

### Gaps
- No official statement found on how subagent tokens are weighted against Pro-plan limits beyond "they count toward the same limits." Prompt-cache behavior inside subagents not documented in fetched sections.

## 3. Verification patterns

### Takeaway
Independence comes from separate context, restricted tools (read-only), and the reviewer running its own checks; deterministic gates (Stop hook, tests) beat prompt instructions. Evals with planted bugs and lessons files are practitioner practice; no rigorous primary source found.

### Cited Findings
- "Claude said it was done and it wasn't" is attributed to Claude having no way to check its own work; give it a check to run (tests, typecheck, expected output). — [Claude Code best practices](https://code.claude.com/docs/en/best-practices)
- Deterministic vs non-deterministic: prompts/CLAUDE.md/skills are advisory; hooks, deny rules, managed settings are enforced by the harness. If a CLAUDE.md line keeps being ignored, it belongs in a hook; but do not over-hook (keep enforced set small, ~40 is a smell). — [Claude Code best practices](https://code.claude.com/docs/en/best-practices)
- A `Stop` hook exiting 2 sends stderr back to Claude and prevents ending the turn; after 8 consecutive blocks with no tool call Claude Code overrides (cap configurable via `CLAUDE_CODE_STOP_HOOK_BLOCK_CAP`). — [Claude Code best practices](https://code.claude.com/docs/en/best-practices)
- `/code-review` reviews the diff in a fresh subagent that never saw the conversation, "not swayed by the reasoning that produced the code"; `/verify` builds and runs the app. — [Claude Code best practices](https://code.claude.com/docs/en/best-practices)
- `prompt` and `agent` hooks ask another model to decide and so are not deterministic; for real enforcement use `command`/`http`/`mcp_tool` hooks, plus `onFailure: "block"` to fail closed. — [Claude Code best practices](https://code.claude.com/docs/en/best-practices); [hooks](https://code.claude.com/docs/en/hooks)
- Anthropic eval approach: start with ~20 realistic queries (early changes moved success 30% to 80%); judge outcomes not fixed step sequences; one LLM-judge prompt giving 0.0-1.0 plus pass/fail (factual accuracy, citation accuracy, completeness, source quality, tool efficiency) matched humans best; human testing still finds edge cases; end-state evaluation for stateful tasks. — [Multi-agent research system](https://www.anthropic.com/engineering/multi-agent-research-system)
- Anthropic: "watch your agents work" by simulating with exact prompts/tools to find failure modes (over-spawning, endless search, wrong tools). — [Multi-agent research system](https://www.anthropic.com/engineering/multi-agent-research-system)
- Evaluator-optimizer pattern fits when criteria are clear and LLM feedback is useful. — [Building effective agents](https://www.anthropic.com/engineering/building-effective-agents)
- Practitioner consensus (search summary, secondary): reviewer should be separate context, read-only, run its own compile/tests rather than trust the author's summary, re-review the new diff after fixes, and final decision with a human or controlled step; three reviewers on one PR disagreed on 41% of comments; one 2025 study reportedly found majority voting explains most gains of multi-agent debate. — [Vincent Schmalbach](https://www.vincentschmalbach.com/how-to-set-up-an-independent-reviewer-subagent-to-check-coding-agent-work/); [DEV Community 3-reviewer test](https://dev.to/kenimo49/i-asked-3-claude-code-sub-agents-to-review-the-same-pr-they-disagreed-on-41-of-the-comments-2m57); [Agents Checking Agents](https://joeyyu23.github.io/claude-code-handbook/en/book3-architect/05-agents-checking-agents). I only read search snippets/summaries of these, not full pages.

### Inferences
- "No agent approves itself": author agent never emits final PASS; a separate reviewer (different context, read-only tools, ideally a different model tier) recomputes key numbers (Sharpe, turnover, cost assumptions) via scripts and checks for lookahead, survivorship, leakage, multiple-testing (deflated Sharpe).
- Planted-bug evals ("training without fine-tuning"): keep a fixture set of strategies with known injected flaws (shift(-1) leakage, in-sample normalization, ignoring costs, survivorship), run each agent definition via `claude -p` and score catch rate; iterate the agent prompt, keep a changelog. Mirrors Anthropic's small-sample eval loop but I found no primary source on planted-bug methodology specifically.
- Lessons-learned file: use subagent `memory` (MEMORY.md, 200 lines/25KB loaded) or a skill reference file updated after each failure; keep it short since it is loaded every spawn.
- Scope reviewers ("report correctness issues, skip style") and require evidence (file:line, command output) to limit false positives.

### Gaps
- No rigorous empirical source on planted-bug evals or on lessons-learned memory effectiveness; only inference.
- Practitioner posts were not fetched in full.

## 4. Claude Code specifics

### Takeaway
Agent files in `.claude/agents/` with frontmatter control model/effort/tools; skills for progressive disclosure; hooks (exit 2 or JSON deny) for enforcement; `claude --agent` runs a custom agent as the main session; `claude -p` with JSON output supports automated evals with cost tracking.

### Cited Findings
- Scopes/priority: managed settings > `--agents` CLI JSON > `.claude/agents/` > `~/.claude/agents/` > plugin agents; identity from `name`. — [subagents](https://code.claude.com/docs/en/sub-agents)
- Frontmatter: `name`, `description`, `tools`, `disallowedTools` (applied first; supports `mcp__server__*`), `model`, `permissionMode`, `maxTurns`, `effort`, `background`, `isolation: worktree`, `omitClaudeMd`, `skills`, `mcpServers`, `memory`, `hooks`. Unrecognized fields silently ignored (typos fail silently). Plugin subagents ignore `hooks`, `mcpServers`, `permissionMode`. — [subagents](https://code.claude.com/docs/en/sub-agents)
- Run an agent as main session: `claude --agent <name>` or `"agent"` in `.claude/settings.json`; also `@`-mention invocation. A main-thread agent can list `Agent(worker, researcher)` in `tools` to restrict which subagents it may spawn. — [subagents](https://code.claude.com/docs/en/sub-agents)
- Some tools are always removed from subagents (AskUserQuestion, EnterPlanMode, etc.). Subagents from the main conversation generally run in background by default. — [subagents](https://code.claude.com/docs/en/sub-agents)
- Skills: frontmatter `description`, `when_to_use`, `disable-model-invocation`, `user-invocable`, `allowed-tools`, `context: fork` + `agent:` (run skill in a forked subagent; skill body becomes prompt; only for explicit tasks), `arguments`. Scripts in `scripts/` are executed not loaded. — [skills](https://code.claude.com/docs/en/skills)
- Hooks: events include SessionStart, UserPromptSubmit, PreToolUse, PostToolUse, Stop, SubagentStart, SubagentStop, TaskCompleted, PreCompact, etc.; types `command`, `http`, `mcp_tool`, `prompt`, `agent`. — [hooks](https://code.claude.com/docs/en/hooks)
- Exit 0 = success (stdout JSON parsed); exit 2 = blocking (PreToolUse blocks the call; stderr goes to Claude; Stop/SubagentStop prevent stopping; PostToolUse only shows stderr since tool already ran); other non-zero = non-blocking. Exit 1 is not a block. — [hooks](https://code.claude.com/docs/en/hooks)
- JSON deny for PreToolUse: `hookSpecificOutput: {hookEventName:"PreToolUse", permissionDecision:"deny", permissionDecisionReason:"..."}`; Stop/SubagentStop/PostToolUse use top-level `{"decision":"block","reason":"..."}`; `additionalContext` limit 10,000 chars; timed-out PreToolUse hook does not block by default, use `onFailure: "block"` (v2.1.295+). Stdin includes `agent_id`/`agent_type` inside subagents; hooks from settings also fire in subagents; matchers: exact names, `Edit|Write`, or regex; `if` field takes one permission-rule. Hooks matching an event run in parallel. — [hooks](https://code.claude.com/docs/en/hooks)
- `claude -p`: `--output-format json|stream-json`, `--json-schema` (result in `structured_output`), `--allowedTools`, `--permission-mode`, `--continue/--resume`, `--append-system-prompt`, `--agents`, `--bare` (skips hooks/skills/subagents/CLAUDE.md/MCP discovery; needs ANTHROPIC_API_KEY, not subscription login; hooks passed via --settings still do not run in bare); JSON output includes `total_cost_usd` and per-model breakdown (client-side estimate); `--max-budget-usd` caps spend; permission-denied calls in `-p` are denied unless approved. Since v2.1.302 `-p` starts in Manual mode when nothing sets a mode. — [headless](https://code.claude.com/docs/en/headless)
- Subagent messages appear in stream-json with `parent_tool_use_id`; `--forward-subagent-text` also emits text/thinking. — [headless](https://code.claude.com/docs/en/headless)
- Plan limits (Pro): usage is a shared pool across Claude chat, Claude Code and Cowork; subscription windows are a rolling 5-hour window plus a weekly window; a session/weekly limit message applies across all models (switching model does not restore access), but a model-specific "Opus limit"/"Sonnet limit" message can be bypassed by switching to another family. Subagent requests count toward the same limits. `/usage` shows plan bars and attribution by subagent/skill. — [Claude Code costs](https://code.claude.com/docs/en/costs); [subagents](https://code.claude.com/docs/en/sub-agents)
- Third-party (less reliable) figures: Pro ~10-40 Claude Code prompts per 5-hour window; Opus consumes capacity faster than Sonnet, which consumes more than Haiku (one source says Opus ~5x Sonnet); conflicting statements on separate Opus caps; several sources predate 2026 models and one claims May 2026 limit changes. — [Anthropic support: Pro usage](https://support.anthropic.com/en/articles/11145838); [fast.io](https://fast.io/resources/claude-code-pro-opus-limits/); [allthings.how](https://allthings.how/claude-code-usage-limits-explained-pro-max-and-weekly-caps/)
- Costs doc average: ~$13 per developer per active day, $150-250/month enterprise; 90% below $30/day. — [costs](https://code.claude.com/docs/en/costs)

### Inferences
- On Pro, token-heavy Opus orchestration plus many subagents will exhaust the 5-hour window quickly; keep Opus calls few and brief, delegate bulk reading/running to Haiku/Sonnet, and use `/usage` attribution to prune costly agents.
- For evals use `claude -p --output-format json --json-schema ... --max-budget-usd` and read `total_cost_usd`; use `--bare` only for runs not requiring hooks/skills; note `--bare` requires an API key (so costs bill to API, not the Pro subscription). Without `--bare`, `-p` loads project hooks/agents, which is what an agent-definition eval needs.
- `Stop`/`SubagentStop` hook with exit 2 can force a subagent to include the required report section or run a check before it may finish.

### Gaps
- Exact Pro-plan token allotments and per-model weighting for 2026 not found in primary docs.
- Not read: remaining 14k chars of the subagents page (auto-compaction etc.) and the rest of the hooks page (events after TaskCreated).

## 5. Antigravity specifics

### Takeaway
Antigravity mirrors Claude Code's structure (agents, skills, plugins, hooks) with differences: model tiers are only `inherit|flash|pro`, hooks use JSON decisions on stdout (no documented exit-code semantics), and headless `agy -p` has reported non-TTY issues.

### Cited Findings
- Subagents: `.agents/agents/<name>.md` or `<name>/agent.md` (workspace), `~/.gemini/config/agents/` (global), `plugins/<plugin>/agents/`. Frontmatter: `name`, `description` (required), `tools` (e.g. `read_file`, `edit_file`, `write_file`, `run_command`), `mainAgent`, `subagent`, `model` (`inherit` default/`flash`/`pro`), `commandExecutionPolicy` (`off|auto|eager|sandbox`, default sandbox), `mcpServers`, `skills`/`plugins`. Misspelled tool names may make a subagent hang (known issue). — [Antigravity subagents](https://antigravity.google/docs/subagents)
- Delegation via `invoke_subagent`; workspace options `inherit`, `branch` (isolated git worktree), `share`; subagents start fresh; idle subagents wake on message keeping context; nesting depth up to 10; permissions inherited from the parent. — [Antigravity subagents](https://antigravity.google/docs/subagents)
- Skills: `.agents/skills/<folder>/SKILL.md` (workspace), `~/.gemini/config/skills/` (global); optional `scripts/`, `examples/`, `resources/`; `description` required; CLI turns each skill into a slash command. — [Antigravity skills](https://antigravity.google/docs/skills)
- Plugins: directory with `plugin.json`; can bundle skills, MCP servers, agents/subagents, rules, hooks; `agy plugin install|import|list|enable|disable|uninstall|validate`; `import` from Gemini CLI or Claude Code; workspace `.agents/plugins/`, global `~/.gemini/config/plugins/`. — [Antigravity plugins](https://antigravity.google/docs/plugins)
- Hooks: `.agents/hooks.json` (workspace) or `~/.gemini/config/hooks.json`; events SessionStart, PreToolUse, PostToolUse, PreInvocation, PostInvocation, Stop; only `command` type; default timeout 30s; stdin camelCase JSON (`toolCall`, `modelName`, etc.). PreToolUse stdout JSON `decision`: `allow|auto_approve|deny|ask|force_ask|deny_unless_prior_grant`, plus `reason`, `overwrite` (modify args), `permissionOverrides`. Stop with `decision: "continue"` re-enters the loop (check `continuationActive` to avoid infinite loops). The docs do not document exit-code semantics. Tool names for matchers include `run_command`, `read_file`, `edit_file`, `invoke_subagent`. Hooks in `~/.gemini/antigravity-cli/settings.json` are not loaded. — [Antigravity hooks](https://antigravity.google/docs/hooks)
- `agy -p` headless: flags `--output-format text|json|stream-json`, `--json-schema`, `--model`, `--effort`, `--agent`, `--continue`, `--conversation`, `--dangerously-skip-permissions`, `--print-timeout` (default no limit), `--sandbox`; JSON envelope has `status`, `response`, `num_turns`, `usage`, `duration_seconds`; uses cached credentials (must authenticate interactively first; otherwise exits "authentication required"); CLI-handled slash commands (`/model`, `/usage`) cannot run in stream sessions; unobtainable approvals are soft-denied (run continues, exit 0, notice on stderr); since v1.5.7 `-p` defaults to `auto` mode where available; pre-grant with `permissions.allow` in `~/.gemini/antigravity-cli/settings.json`; metadata is cumulative across a stream session. — [Antigravity headless](https://antigravity.google/docs/cli/headless)
- Reported issues: `agy -p` silently drops stdout when run with a non-TTY (issue #76, exit 0) and hangs in subprocess/pipe/background setups in another report; fix status unconfirmed. — [GitHub #76](https://github.com/google-antigravity/antigravity-cli/issues/76); [GitHub #318](https://github.com/google-antigravity/antigravity-cli/issues/318)
- Forum threads ask whether orchestrating `agy -p` from third-party tools is allowed on personal accounts; answers inconsistent, one unverified answer says headless draws from the same quota as interactive use. — [Google AI forum thread](https://discuss.ai.google.dev/t/is-external-orchestration-of-antigravity-cli-headless-mode-supported-with-account-based-usage/183051)

### Inferences
- Because Antigravity hooks lack documented exit-code blocking, write blocking hooks to print the JSON deny decision (and ideally also test exit behavior empirically).
- Antigravity agent files are structurally similar enough to Claude Code's that a shared agent body with per-platform frontmatter (model `haiku/sonnet` vs `flash/pro`, tool names differ: `Read` vs `read_file`) is feasible; plugin `import` from Claude Code exists but fidelity is untested.
- For automated evals, prefer Claude Code `claude -p` as the primary harness; use `agy -p` with `--output-format json` captured via a pty/file redirect only after verifying the non-TTY bug status on the installed version; check terms-of-use for scripted use.

### Gaps
- Gemini model slugs/pricing and the relative quota cost of flash vs pro were not researched.
- Antigravity subagent frontmatter has no `effort` field in docs fetched (only the CLI `--effort` flag).
- Hook exit-code semantics and agy `-p` non-TTY fix status unconfirmed.

## 6. Anthropic guidance and known failure modes (consolidated)

### Takeaway
Keep it simple, use multi-agent only when value and parallelism justify the ~15x token cost, brief subagents fully, scale effort explicitly, verify with independent checks, and evaluate on outcomes with small realistic test sets.

### Cited Findings
- Failure modes (Anthropic): over-spawning for simple queries, endless search for non-existent sources, subagents distracting each other with excessive updates, continuing after sufficient results, overly long queries, wrong tool choice, favoring SEO farms (fixed with source heuristics). — [Multi-agent research system](https://www.anthropic.com/engineering/multi-agent-research-system)
- Errors compound over long runs; use durable resumable execution rather than restarting; synchronous subagent execution creates bottlenecks, async complicates state/error handling. — [Multi-agent research system](https://www.anthropic.com/engineering/multi-agent-research-system)
- Multi-agent (Opus 4 lead + Sonnet 4 subagents) beat single-agent Opus 4 by 90.2% on the internal research eval; token usage explained 80% of BrowseComp variance. — [Multi-agent research system](https://www.anthropic.com/engineering/multi-agent-research-system)
- Agents "expect higher cost and compounding errors, so test in sandboxes with guardrails." — [Building effective agents](https://www.anthropic.com/engineering/building-effective-agents)
- Claude Code docs: a kitchen-sink, over-long CLAUDE.md loses lines; failure to complete is usually lack of a verification check; non-deterministic instructions vs deterministic hooks. — [Claude Code best practices](https://code.claude.com/docs/en/best-practices)
- Subagent context loss is structural: fresh context each spawn; resume via `SendMessage` with agent ID (Claude Code) or message to idle subagent (Antigravity). — [subagents](https://code.claude.com/docs/en/sub-agents); [Antigravity subagents](https://antigravity.google/docs/subagents)

### Inferences
- The Anthropic post concerns research, not coding; it explicitly calls most coding a poor fit for heavy multi-agent use, so for the quant lab use few, narrow, role-based subagents (explorer/digester, implementer, independent reviewer, data validator) rather than swarms, and run parallelism only for independent tasks (e.g. separate parameter sweeps or literature lookups).
- "Agents claiming success without verification" is mitigated structurally: require the subagent report to include command + output evidence, and have a hook/script (not the model) check the final claim.

### Gaps
- No primary-source quantification of "claiming success without verification" rates found.
