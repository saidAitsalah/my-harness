# Harness: a portable, modular coding-agent setup (design)

Date: 2026-12-27. Status: approved on 2026-12-27.

## Intent

Turn a proven way of working (skills, hooks, reviewer, method) into a kit that any project can use, with
**Claude Code** and **Antigravity CLI** (`agy`), from one private GitHub repo.

The kit stands alone. It names no other project, and installing it changes no file in any project.

## Goals

- One source for every rule, skill and check. Both harnesses read the same files.
- Modular in two directions:
  - **by feature**: each module is a separate plugin that can be installed or left out;
  - **by harness**: the logic of a check never mentions a harness. A thin adapter translates.
- The checks really block on both harnesses. They are not advice.
- A check that cannot run says so. It never passes in silence.
- No configuration file. Each check looks at what the project already contains.

## Non-goals

- Codex: dropped on 2026-12-27.
- Pi: later. It would need one new adapter and no change to the logic.
- Lint on edit for languages other than Python.
- Changing any existing project to use the kit.
- Making the repo public.
- The Claude Code status line.

## Modules

| Plugin | Contains | Depends on |
| --- | --- | --- |
| `harness-core` | method, clean-code rules, `clean-code-reviewer`, lint on edit, quality gate | `git`, `uv` |
| `harness-projections` | the Projections skill, check before commit | `projections` CLI |
| `harness-backlog` | Backlog.md instructions | `backlog` CLI |

Third-party skills are not copied. They are pinned to a commit and installed from their authors:

| Plugin | Source | Pin |
| --- | --- | --- |
| Superpowers | `obra/superpowers` | v7.1.0, `522986dabe61efd8bee711a6ffe30df679cf6195` |
| Matt Pocock's skills | `mattpocock/skills` | 1.3.1, `5beb35b040e3de97e54fa9e386d7e42d15c295c2` |

These are the versions in use today. A pin moves only on request.

## Layout

One folder per plugin, read by both harnesses. This was tested: each one ignores the other's files.

```text
harness/
├── .claude-plugin/marketplace.json      the three plugins, and the third-party pins
├── install.py                           installs everything on one harness or both
├── plugins/
│   ├── harness-core/
│   │   ├── .claude-plugin/plugin.json       Claude Code manifest
│   │   ├── .antigravity-plugin/plugin.json  Antigravity manifest
│   │   ├── hooks.json                       Antigravity wiring
│   │   ├── hooks/
│   │   │   ├── hooks.json                   Claude Code wiring
│   │   │   ├── harness_io.py                adapters: the only code that knows a harness
│   │   │   ├── project.py                   finds the project and what it uses
│   │   │   ├── lint_on_edit.py              logic
│   │   │   ├── quality_gate.py              logic
│   │   │   └── session_start.py             loads the rules (Claude Code), shows the status
│   │   ├── rules/                           method.md, clean-code.md
│   │   ├── skills/clean-code-review/        the review procedure
│   │   ├── agents/                          Antigravity reviewer (thin wrapper)
│   │   └── claude/agents/                   Claude Code reviewer (thin wrapper)
│   ├── harness-projections/
│   └── harness-backlog/
├── tests/
└── docs/specs/, docs/plans/
```

`harness_io.py` and `project.py` are copied into each plugin that has hooks, because an installed
plugin may not reach files outside its own folder. A test fails if the copies differ.

## Adapters

The logic receives an `Event` and returns a `Reply`. Only `harness_io.py` knows the formats. The
wiring file says which harness is calling, with `--harness claude` or `--harness antigravity`.

**Event**

| Field | Claude Code | Antigravity |
| --- | --- | --- |
| working folder | `cwd` | `cwd` |
| edited file | `tool_input.file_path` | `toolCall.args.Path` |
| shell command | `tool_input.command` | `toolCall.args.CommandLine` |
| tools that edit | `Edit`, `Write` | `edit_file`, `write_file` |
| tools that run commands | `Bash`, `PowerShell` | `run_command` |
| already sent back once | `stop_hook_active` | `continuationActive` |
| running in a subagent | separate event, not wired | `conversationId` differs from `rootConversationId` |

**Reply**

| Reply | Claude Code | Antigravity |
| --- | --- | --- |
| pass | exit 0 | `{}` |
| feedback after an edit | exit 2, text on stderr | `overwriteResult`: the original result, then the text |
| keep working | exit 2, text on stderr | `{"decision": "continue", "reason": ...}` |
| ask the person | `permissionDecision: "ask"` | `{"decision": "force_ask", "reason": ...}` |

Antigravity uses `force_ask` because `ask` is skipped once the person has chosen "Always Allow".

## When a check runs

There is no configuration file. A check runs only if the project already uses the tool behind it:

| Check | Runs when | Command |
| --- | --- | --- |
| Lint on edit | the project uses ruff (`pyproject.toml` or `ruff.toml`) | `ruff format`, then `ruff check`, on the edited file |
| Quality gate, lint | the project uses ruff | `uv run ruff check .` |
| Quality gate, tests | `pyproject.toml` mentions pytest | `uv run pytest -q` |
| Quality gate, Node | `package.json` has a `lint` or `test` script | `npm run lint`, `npm run test` |
| Quality gate, Go | `go.mod` exists | `go vet ./...`, `go test ./...` |
| Check before commit | `.github/projections/` exists | `projections compare HEAD --all` |
| Backlog.md instructions | the project has a Backlog.md folder | none |

Python tools start with `uv run` only if the project has a `uv.lock`. Otherwise they start from its
`.venv`, so the kit never creates a lock file or an environment in a project that does not use `uv`.

In any other project the hooks do nothing. Which files to lint or test stays in the project's own ruff
and pytest settings.

The project is found by walking up from the **edited file**, or from the working folder for the other
hooks, to the root of the git checkout. These files are committed, so every worktree gets the same checks.

**A project with its own hooks wins.** If its `.claude/settings.json` already defines a hook for an event
(an edit, a commit, the end of a turn), the kit's hook for that event stays off in Claude Code, so
nothing runs twice.

To switch a module off, disable its plugin.

## The checks

### Lint on edit

Formats and checks the edited Python file with ruff, then checks its length (300 lines) and looks for
commented-out code. An existing long file that did not grow still passes. Same behaviour as today.

### Quality gate

Runs when the agent wants to finish. Lint commands first, then tests. Kept from today: test commands
are skipped when only test files changed (the red phase of TDD), and the agent is sent back once per
turn, so it cannot loop forever.

Changed from today:

- **It no longer trusts "nothing to commit".** The current gate passes when `git status` is clean, so
  an agent that commits failing work is never checked. The new gate computes a fingerprint of the
  files (a git tree hash) and skips only if it matches the last state that passed, or the state at the
  start of the session. Committing does not change the fingerprint. This also avoids rerunning tests
  when nothing changed.
- **It ignores subagents.** In the test, the gate fired inside the read-only reviewer and pushed its
  verdict from PASS to CHANGES REQUESTED.
- **If the checks still fail after the agent was sent back**, the agent may stop, and the person sees
  that the gate is still failing.

### Check before commit (`harness-projections`)

On `git commit`, compares HEAD with the working tree. If a projection changes, or the comparison
fails, the person is asked before the commit runs. Same behaviour as today, with one fix: it also
watches the `PowerShell` tool. Today it watches only `Bash`, so a commit made through
PowerShell is not checked.

### Failing loudly

- An error inside a hook is reported to the agent as a failed check, with the message. Antigravity
  otherwise ignores a hook that crashes.
- If a project uses a tool but it cannot start, that is a failure, not a pass.
- Each session starts with one status line: which modules are active and which checks apply to this
  project. No line means the hooks are not running.

## Rules and reviewer

- **Antigravity** loads `rules/*.md` by itself, in subagents too.
- **Claude Code** does not load rules from a plugin. `session_start.py` sends the same files as session
  context. That context is limited to 10,000 characters per hook, so each rule file is sent by its own
  hook, and a test checks the size of each file (`clean-code.md` is 7,461 today).
- **Reviewer**: the procedure lives in the `clean-code-review` skill. Each harness has a wrapper of a
  few lines that points to it. In Claude Code its name becomes `harness-core:clean-code-reviewer`.

## The method (draft of `rules/method.md`, to correct)

Reconstructed from past session history.

1. **Grill.** Challenge the idea with questions, each with a recommended answer, until no decision is
   left open.
2. **Spec.** Write what will be built and what will not. The person approves it.
3. **Plan.** Split the spec into small tasks that can each be verified. The person approves it.
4. **Execute one task at a time.** Start a fresh session between large tasks. The plan carries the
   context, not the conversation.
5. **Test first.** Red, green, refactor.
6. **Review.** Run `clean-code-reviewer` on the task's diff and address its findings.
7. **Verify, then finish the branch.** Show the output of tests and lint before saying "done".

Always:

- Say what a senior professional would also do beyond the question, as decisions with a
  recommendation.
- Prefer the least UI code that covers the need. Justify any framework before adding it.
- Never edit a hook, a rule or a lint setting to make a failure go away.

## Installation

`install.py` (standard library only, run with `uv`) takes `--harness claude`, `antigravity` or `all`.

- **Claude Code**: adds the repo as a local marketplace, then installs the plugins. They are read in
  place, so `git pull` updates them at the next session.
- **Antigravity**: runs `agy plugin install <folder>` for each plugin. Run it again after an update.
- **Third-party**: reads the pins from `marketplace.json`, so they are written in one place only.
- It skips what is already installed. On this machine Superpowers already comes from the claude.ai
  account, and a second copy would load every skill twice.

## Acceptance criteria

Automated:

- [ ] Each adapter is tested with real payloads recorded from its harness.
- [ ] The logic files contain no harness name.
- [ ] The copies of `harness_io.py` and `project.py` are identical.
- [ ] A failing state blocks the gate, committed or not.
- [ ] `claude plugin validate` and `agy plugin validate` pass on the three plugins.
- [ ] No secret, client name or other project's name in the repo, checked before the first push.

Live, on **each** harness, in a throwaway project:

- [ ] A lint error is sent back to the agent.
- [ ] A failing test sends the agent back to work.
- [ ] A commit that changes a projection asks first.
- [ ] A skill loads.
- [ ] The reviewer gives a verdict, and the gate does not disturb it.
- [ ] In a project that uses none of these tools, no hook blocks anything.
- [ ] In a project with its own hooks, nothing runs twice.

## Order of work

1. `harness-core` on Claude Code
2. `harness-core` on Antigravity
3. `harness-projections`, then `harness-backlog`
4. `install.py` and the third-party pins
5. Live tests on both harnesses
6. First push to the private GitHub repo

## What was tested on 2026-12-27

Antigravity 1.5.25 and Claude Code, in throwaway folders on this machine.

| Fact | Status |
| --- | --- |
| Antigravity runs plugin hooks on Windows through `uv` | tested |
| Lint feedback reaches the agent through `overwriteResult` | tested |
| The Antigravity gate sends the agent back once, then lets it stop | tested |
| Antigravity rules reach the main agent and subagents | tested |
| A subagent is recognised by its conversation id | tested |
| Both harnesses load the same plugin folder, each with its own reviewer | tested |
| Claude Code receives rules through a session-start hook | tested |
| The current gate passes on committed failing work | tested |
| `force_ask` shows a prompt in an interactive Antigravity session | **documented, not tested** |
| Antigravity's session-start hook shows the status line | **documented, not tested** |
| 10,000-character limit in Claude Code | **documented, not tested** |
| `agy plugin install` on our own folders | **not tested**: it changes the global setup |

## Open decisions

None.
