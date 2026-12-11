# Status — acpc

## Now

**1.3.2 released 2026-12-11** (`v1.3.2` = `d5c8901`: fix `37ca99c`, bump `112eeab`, CHANGELOG `d5c8901`; release page up; gate green on ubuntu and macos on the bump commit after one rerun of the `load_session` flake; Damian's go in chat, mapping confirmed by him). The shipped `codex` and `agy` adapters named models the vendors had retired: codex `standard` (`gpt-5.6-terra`, also the default) and `max` (`gpt-5.6-sol`) were rejected with `Invalid params`, agy `fast` (`gemini-3.8-flash`) with `Unknown model ID`, so `run codex` and `agents check codex` failed on a state root without local entries. Now codex `fast` = `gpt-6-luna`/high, `standard` = `gpt-6.1-terra`/xhigh, `max` = `gpt-6.2-sol`/xhigh with rows up to `max`; agy `fast` = `gemini-4-hydrogen`/medium, rows `gemini-4-neon`, `gemini-4-hydrogen`, `gemini-4-carbon`. Measured live on codex-acp 2.6.0 / codex 0.175.0 and agy 1.5.29, one short turn per preset and per codex preset model at `max`; the claude presets were probed and hold, grok's match the catalogue in the container. A new guard test resolves every shipped preset and checks its effort against its model's row. Builder-light Luna one round, Opus reviewer one round (approve, two test fixes). Installed on the host, the `ai-lab` container and `atel`; on a clean state root the installed 1.3.2 passes `agents check codex` and `agents check agy`. Records in `docs/plans/1.3.2/`.

**1.3.1 released 2026-12-11** (`v1.3.1` = `fb51e00`: fix `7e08404`, bump `fb7d3e9`, CHANGELOG `fb51e00`; release page up; gate green on ubuntu and macos on the bump commit; Damian's go in chat). A notification from the adapter that acpc does not handle is dropped before it reaches the ACP library's router: only `session/update` and the `_`-prefixed extensions go through (`spawn.py`, a `dispatcher_factory` on the one connection site). Cause: claude-agent-acp from about 0.108 and codex-acp from about 2.6 send the draft `auth/status_update` after `initialize`, and the library (0.11.1) logged a `Method not found` traceback for each one (297 in the host's daemon logs). Builder-light Luna one round, Opus reviewer one round (approve, one fix for a non-string `method`), then the allowlist narrowed from all library client methods to `session/update` with a mock case that pins it; gate 2 052 tests, smoke 609/609. Live on claude-agent-acp 0.108.0: `agents check claude` printed the traceback on 1.3.0 and nothing on 1.3.1. Installed: host, `ai-lab` container and `atel` (1.2.0 → 1.3.0 → 1.3.1) on 1.3.1. Records in `docs/plans/1.3.1/`. Gate paths since the standard moved out of haz-skills (2026-12-04): `ACPC_STANDARD_CHECKOUT=docs/plans/1.2.1/cli-design-standard-pinned.md`, `ACPC_STANDARD_SOURCE_REPOSITORY=~/ai/lab/projects/skills-starter/haz-skills` (the `haz-skills.draft-4` worktree is gone).

**Host Claude adapter updated 2026-11-24.** `claude-agent-acp` 0.89.1 rejected `claude-fable-5-2` at model selection. Installed 0.108.0, the newest version within the host's seven-day npm cooldown. In an isolated acpc state root, `agents check expert-fable` passed and a live subscription turn succeeded with `served_model: claude-fable-5-2` and exact usage. Stopped the idle host `expert-fable` daemon so the next run starts the new adapter. acpc 1.3.0 logs an unhandled `auth/status_update` notification during the connection check, which still passes.

**1.3.0 released 2026-11-23** (`v1.3.0` = `695eda3`: slice `38808e9`, bump `da19246`, CHANGELOG
`695eda3`; release page up; gate green on ubuntu and macos on the bump commit; host and the
`ai-lab` container run 1.3.0; branch `feat/agy-adapter` and its worktree are gone; Damian said
"jak przejdą testy na github to rób wydanie"). The host's local `~/.acpc/agents/agy.toml` now
holds only the local description and `billing = "subscription"`. acpc ships a
fourth base adapter, `agy` (Google Antigravity CLI, `agy acp`, measured on agy 1.5.15 with a
personal Google AI Pro sign-in): modes `default` (read, delegates), `accept-edits` (edit, delegates,
not confined to the working directory) and `plan` (kept out of policy selection); model and effort
through config options `model` and `thought_level`; presets on `gemini-3.8-flash` and
`gemini-4-neon`. New usage profile `agy_response_usage` reads the turn's token classes from the
prompt response's ACP `usage` object and checks that the total equals its parts
(`response_parts_sum`). Live check from the worktree: a run and a continue reported `usage` with
`quality: exact` and no drift. Builder Sol one round, Opus reviewer one round (approve with a test
patch, 13 mutants killed); gate 2 046 tests, smoke 609/609; records, the measurements and the
research on Google's consumer terms in `docs/plans/agy/`. Decision by Damian (2026-11-23): integrate
agy, but no fleets of agy agents dispatched from a coding agent while the terms question is open;
he asks Google about acpc.

Earlier: **1.2.1 released 2026-11-10** (`main` = `be177d4` = `v1.2.1`, release page
https://github.com/DamianPala/acpc/releases/tag/v1.2.1, CI green on ubuntu and macos on the tagged
commit, lap 42811549622; host and the `ai-lab` container on 1.2.1). One fix slice, `fce8627`: a
daemon holds a finished session in the adapter for `session_hold` (default `5m`), at most
`daemon_max_concurrent` at once, then closes it with `session/close`; before, every finished session
kept its vendor process until the daemon exited (197 idle `claude` processes, 25 GB, after one
fan-out on `bare`). `daemon status` gained `held` and `processes`, `resolve` gained `daemon_target`.
Measured on claude-agent-acp 0.89.1: the close frees the process in 0,2 s; a `continue` on a closed
session takes 2,6 s against 1,5 to 2,1 s warm. Builder Sol two rounds, Opus reviewer two rounds;
records in `docs/plans/1.2.1/`. Decisions by Damian (2026-11-10): hold 5 minutes, version 1.2.1,
the conformance claim stays on CLI standard draft.11 (the checkout is draft.12, so the gate runs
against the pinned snapshot `docs/plans/1.2.1/cli-design-standard-pinned.md` with
`ACPC_STANDARD_SOURCE_REPOSITORY` set). Backlog from this slice: an adapter session that was created
or restored but never prompted is never closed; smoke `S08-views` "--prose shows the long msg in
full" failed once on ubuntu CI and passed on the two following laps (race, not investigated).

Earlier: **1.2.0 released 2026-10-20: `feat/1.2` fast-forwarded into `main` (`5933b29`: bump `fe5427e`, SPEC
schema-version correction `5a6a47f` and the CHANGELOG on top of slice 9 `56494d1`), tag `v1.2.0`,
release page https://github.com/DamianPala/acpc/releases/tag/v1.2.0, CI green on ubuntu and macos
on the tagged commit (lap 39378830125; the bump lap hit the known `load_session` flake on ubuntu
once), host reinstalled (`acpc -V` 1.2.0, daemons stopped), `ai-lab` container updated (acpc now
installed from `git+https://github.com/DamianPala/acpc.git@main`, the old ssh receipt had no key in
the container; codex-acp 1.13.0 → 2.2.2 under the `~/.local` npm prefix). The `feat/1.2` branch and
worktree are deleted; the builders' gate and mutation logs are parked in `docs/plans/1.2/`. Damian
accepted the slice 6 effort-precedence ruling (2026-10-20 morning). The BREAKING line names codex
(`xhigh`) and claude/grok (`high`) entries that name a model without `effort`. Next: a backlog pass
into this file before 1.3 (the list sits in `docs/plans/1.2/handoff.md`, "Then" item 3), the
dictation-cleanup client-timeout note (SPEC sentence or reduce when no foreground reader), and the
`load_session` flake.**

**1.2 slices on `feat/1.2` (worktree `acpc.feat-1.2`, from `main` `ded1479`, 2026-10-19).**
Landed, one commit per slice: 1 `6181dc4` (`selectable` mode fact, `edit` on claude lands on
`default`), 2 `00736b7` (judge keys `system_prompt_file` and `tools`, `run --system-prompt-file`,
adapter routes `system_prompt_via`/`tools_via`, `not_supported` before any session exists), 3
`ef05d58` (`one_shot` reduction inside the finalizing lock, `retained: false`; the review also
caught a slice-2 gap, a daemon `continue` loaded the adapter session without the stored `_meta`),
3b `ddf2943` (`agents list`/`agents check`/`skills list` default window 100, the text roster
fitted to the terminal width: adapter headings, model cut in the middle at 35, description takes
the rest, HOME and then the description dropped when the width runs out, one footer), 3c `e1b1fb6`
(`one_shot` = zero data retention, Damian's ruling with the preflight and dictation-cleanup
sessions 2026-10-19: every terminal state, `unknown` included, reduces to `meta.json` + `lock` plus
the pending `answer.md`/`transcript.ndjson`, delivered once by the foreground `run` or the first
`wait` under an flock on the answer inode and removed after the write closed, later `wait` and any
`continue`/`log` → `conflict`; `--transcript-file` on `run`/`wait`; `setting_sources` entry key
(`user|project|local`, `[]` → `strictMcpConfig`), `one_shot` alone sends only
`persistSession: false`; the review reversed the builder's "cleanup error blocks the terminal
publish": an undeletable child is named on stderr and the state is still published), 4 `0249a1a`
(per-turn `served_model` from the adapter's `_claude/model` or codex `model_usage`, a stderr note
when a requested versioned id came back as another; `failure {class, message, next_step}` on
results and `status` with six classes `auth | rate_limit | adapter_limit | connection |
adapter_error | acpc`, the on-disk observation stays a string with the class and next step as
sibling fields and pre-1.2 records derive the class from `stop_reason`; `--limit-wait` on
`run`/`continue` over the entry's `limit_wait_max` over the global; `SCHEMA_VERSION` "2"; the
review moved the spawn-argv refusal to class `acpc` and removed a dead copy of the legacy class
derivation; backlog: `--cancel-after` does not bound `_sleep_through_limit`, pre-existing),
`1e7818f` (the roster's HOME column cut in the middle at 24, Damian's ruling 2026-10-19), 5 (this
commit: the effort levels each adapter offers are observed per model, never configured: rows
`{levels, current, observed_at}` under `advertised.efforts` in `cache/<adapter>/advertised.json`,
captured from `session/new`, from every `set_config_option` response during option setup, keyed by
the id acpc sent because claude answers with aliases, and from `config_option_update`; a turn that
fails while its options are applied still publishes what it saw; `agents check` and the probe
behind a cache miss switch the probe session through every advertised, preset and
`[effort_by_model]` model and always rewrite the cache, a run rewrites only on changed data,
timestamps excluded from the comparison; `agents get` shows the rows, `--models` lists them with
`current` and the observation age, `agents check` counts them; the mock answers
`set_config_option` with the full option list like both real adapters and gains four opt-in knobs;
the rows inform only, validation stays on `[effort_by_model]` until slice 6. Live: `agents check`
on claude-agent-acp 0.89.1 (bare judge) records 7 rows in 1,8 s, on codex-acp 2.2.2 7 rows in
4,6 s, the two `luna` models without `ultra`; claude advertises `default` as a level, which slice
6 drops), 6 (this commit, BREAKING: the levels an entry may send for a model are the scale ∩ the
adapter's observed row ∩ the operator's `[effort_by_model]` row, a shipped row only until the
adapter has been observed, no union, `default` never selectable; an entry that names a model and
no effort sends none and the vendor's default applies, provenance `vendor default`, which changes
codex entries that inherited `xhigh` and claude/grok entries that inherited `high` (grok gets a new
daemon target once); a preset's effort travels only with the preset's model; `continue` freezes a
stored `None` like a stored level and the daemon no longer revalidates the stored pair against
the live entry; `resolve` and `agents get` publish `levels {values, bounded_by}` under
`resolved.effort`; a refused level names the factor that excluded it; the no-row warning fires
only when a level is sent for a model without any row; the `refresh-adapter-models` skill tells
the agent that claude and codex fill their rows through `agents check` and an overlay row there is
an exclusion list. Ruled by a Fable arbiter on 2026-10-19 over the plan's "advertised > entry row
> union"; Damian may still revert it. Live on claude: `judge --effort ultra` refused naming
`advertised by claude`, an entry with a model and no effort runs and continues on the vendor
default with no warning; on codex: `ultra` refused on `gpt-6-luna`, allowed on `gpt-6-sol`), 7
(this commit: codex carries the entry's `system_prompt_file` as `model_instructions_file` inside the
`CODEX_CONFIG` JSON object of the adapter's environment, merged into any declared or ambient value,
`system_prompt_via = "codex_config"` on the shipped adapter; a `CODEX_CONFIG` that is not a JSON
object is `invalid_input` naming the variable's origin before any session, on `run` and on
`continue`; the daemon spawn identity carries the prompt path; `continue` refuses `conflict` when
the entry file no longer byte-matches the session's `system.md`, because the codex core re-reads
the file at every thread start and resume; the `codex_config` copy keeps the file's own newlines.
Live on codex-acp 2.2.2 / codex 0.160.1, `gpt-5.6-luna`: the entry prompt replaces the vendor's
(`ACPC-S7-A`), `served_model` filled, edited or removed file → `conflict` with no turn consumed,
warm and cold; `continue` with a malformed caller value refused before daemon contact. Backlog from
the review: a non-UTF-8 prompt file is `operation_failed (UnicodeDecodeError)` on every route
(pre-existing), the `continue` byte read of the entry file has no size cap, `acp_meta` still stores
newline-translated text in `system.md`), 8 (this commit: the subscription windows claude reports
in `_meta["_claude/rateLimit"]["unifiedWindows"]` are kept per base adapter and vendor home in
`cache/<adapter>/limits.json` as `{five_hour, seven_day, observed_at, session_id}`, whole-row
replacement, never an older observation over a newer, published after finalization without ever
failing the turn; `agents get` shows the entry home's row with reset times and age for adapters
and variants, `agents check` carries it on the `ok` item and reads only, `resolve` shows none;
codex-acp 2.2.2 forwards no rate limits, so codex and grok stay `null`; `data_residency = "eu" |
"global"` is an entry declaration shown by `resolve` and `agents get` with provenance, inherited,
enforced by nothing; the mock gains `ACPC_MOCK_RATE_WINDOWS` and the two window knobs. Live on
the bare claude judge: the first turn published the `/home/haz/.claude-bare` row (5h 3 %, 7d 26 %),
`agents get judge` renders `windows 5h 3% resets 06:30 · 7d 26% resets Mon 26 Oct 01:00 ·
observed 1m ago`, `agents check judge` the same suffix, `cx` stays `null`. Review fixes: a stored
row with NaN, Infinity or an unrenderable `resets_at` crashed `agents get`/`agents check`; the
validator now requires finite numbers and a reset the clock can render, so such a row reads as
"none observed" and is never written. Known: the read-modify-write on `limits.json` is unlocked
like `advertised.json`; `unifiedWindows` is an `@internal` CLI field, so a CLI update can silence
the rows without an error), 9 (this commit, refactor only: the ACP library and pydantic are
imported where a turn, a probe or an adapter spawn needs them, never at `acpc.cli` import;
`cache`, `permissions`, `environment`, `runner` are ACP-free at module load, `cli` reaches
`runner`, `daemon_client`, `interaction`, `probe` and `asyncio` through a lazy module proxy,
`acpc.__version__` resolves on first access; `import acpc.cli` 47–80 ms from 424–587, plain
`python -m acpc --version` 0,08–0,10 s from 0,36; `tests/test_import_floor.py` pins the structure,
no module named `acp` or `pydantic` after `--version`, `list`, `status`, `agents list`, `resolve`,
`schema` and a warm `agents get`, and a cold `agents get` must load them; `acpc schema` byte-identical;
behaviour, exit codes and files unchanged. Live: the real claude run and the codex probe still
work through the lazy paths). Each slice: two builder rounds at most, Opus reviewer with mutation testing on a `git
archive` copy with its own venv (a copied `.venv` runs the worktree's code), live on
claude-agent-acp 0.89.1 with a bare judge (3c: daemon route, session dir = `meta.json` + `lock`,
`~/.claude-bare` file listing unchanged after the run). Build contract since 2026-10-19 (local to
this repo): builder and builder-light through the installed acpc (Codex), reviewer and explorer
through the Agent tool. SPEC deltas, briefs, reports and verdicts in `docs/plans/1.2/`. Known
flakes under `-n auto`:
`test_continue_rejects_an_adapter_without_load_session`, the steer `cancel_then_start` wait test,
and `test_agents_check_reports_has_more_past_the_default_limit` hitting the 30 s timeout on a
loaded desktop (21 mock spawns; passes alone in 11 s). Every slice went to origin as a fast-forward
push with a `gate.yml` lap under Damian's standing grant, green on ubuntu and macos (one rerun for
the `load_session` flake on slice 7).

**1.1.1 released 2026-10-19: `fix/1.1.1` fast-forwarded into `main` (`c9240a2`, bump `f9a4e7a`
and the CHANGELOG on top of slice 1), tag `v1.1.1`, release page
https://github.com/DamianPala/acpc/releases/tag/v1.1.1, CI green on both laps, host reinstalled
(`acpc -V` 1.1.1, daemons stopped). The branch and worktree are deleted, as are the stale
`slice12/*` and `provibench-rec` worktrees (their one-commit branches and the uncommitted
provibench test edits are kept as patches in `docs/plans/archive-worktrees/`; `probe-engine-r13`
stays as a branch). The `ai-lab` container is updated with 1.2. Next: 1.2 step 0, the judge-call
measurement (20 raw ACP calls with `_meta.systemPrompt` + `tools: []` against `claude -p`, the
client import floor), then the slices in the expert's order.**

**1.1.1 slice 1 on `fix/1.1.1` (2026-10-18, from `main` `02d3ac0`): committed as
`20feb4d` (every value-taking option without a value answers `invalid_input` instead of a
traceback; `run_with_sigint_deferred` keeps SIGINT blocked only while the loop is built, with the
after-first-step restore reserved for `execute_turn`; `delete` names `status <id>` as its
preview; README says `edit` on claude selects plan mode today), `9f9690e` (`claude-haiku-5-5`
effort row low..max measured on claude-agent-acp 0.88.0/0.89.1, `fast` preset on it at `low`),
`d72f150` (AGENTS.md: every build-contract role inside Claude Code). Builder Luna via acpc for
round 1 (the last acpc dispatch), builder-light Haiku for round 2, reviewer Opus twice; the
round-1 review caught a regression (processes spawned in the first step inherited a blocked
SIGINT). Gate: 1616 tests, ruff, pyright 0, smoke 609/609; live on claude: cold `--bg` daemon and
adapter with `SigBlk 0`, `--model fast` on Haiku 5.5 at `low`, Ctrl-C from 0,6 s on ends with the
`interrupted` envelope (a Ctrl-C inside the first ~0,5 s hits the pydantic import on 1.1.0 too,
backlog). Not done: the version bump, CHANGELOG and tag (release-create on Damian's go), the push
of `fix/1.1.1` (outside the `feat/1.1*` CI grant). Host adapters: claude-agent-acp 0.89.1 and
codex-acp 2.2.2 (installed as the 7-day npm cooldown releases them, no more exceptions). Scope of
1.2 decided with the expert review in `docs/plans/1.2/expert-scope-review.md` and Damian's rulings
in `docs/plans/1.1/backlog.md` ("Scope decisions"): `selectable = false` on `plan`, effort from the
adapter with the vendor default (BREAKING), acpc as the eval-judge transport (`one_shot`,
`system_prompt_file`, `tools = []`, `served_model`, `failure` object, `data_residency`, window
cache), measurement first.**

**1.1.0 released 2026-09-24: `feat/1.1` fast-forwarded into `main` (`1c74f95`, with the
CHANGELOG), tag `v1.1.0`, release page https://github.com/DamianPala/acpc/releases/tag/v1.1.0,
host reinstalled (`acpc -V` 1.1.0). The `feat/1.1*` branches and worktrees are deleted; plan
files that existed only in the worktree are in `docs/plans/1.1/worktree-feat-1.1/`. Next: the
backlog in `docs/plans/1.1/backlog.md`; the `ai-lab` container still runs 0.7.1.**
Scope accepted by Damian: usage measurement (compaction counted, nothing priced), macOS
leftovers and the message-boundary decision, the small UX pack, warm-daemon health. Steps 1–5 are
green-lit, and step 6 (macOS leftovers) since 2026-09-23. Builder and explorer run as acpc
entries (Luna max), the reviewer is Opus through the Agent tool; one commit per slice. CI runs
on pushed `feat/1.1` and `feat/1.1-*` branches through `gh workflow run gate.yml --ref` (Damian's
grant, 2026-09-23; main, tags, PRs and merges stay his).

- `6113bc5` slice 27: result caps bounded (`--max-output` 1–4095 is now an error), special
  output files accepted.
- `7ba98ed` slice 28: `continue` verifies stored settings; the clamp remedy names the ceiling.
- `608064f` slice 29: the answer, `log` and `log --prose` delimit messages alike. State-only
  updates (usage, commands, config, mode, session info) are not boundaries; narrative forks are.
- `2ef6a64` slice 30: the daemon runs in its state dir with an absolute `ACPC_HOME`, rejects a
  dispatch without an absolute cwd, and a session whose cwd was removed gets `conflict`.
- `fb8d9d6` slice 31: each prompt response's raw usage report is kept on a turn-end `usage` event.
- `978a4a7` slice 32: cumulative `usage` per model with gaps, compactions (a drop of at least
  5 % in `used`) and `quality`; registry facts `usage_profile` and `billing`.
- `fc24b2a` slice 33: per-turn drift checks against the declared usage profile; the first
  violation lands in `usage.drift`, quality stays `estimate`, one stderr note per session.
- `e87dfc6` slice 34: `status`/`list` show the running turn's context, refreshed at most every
  2 s under a non-blocking session lock.
- `e0eb5f8` slice 35: codex usage limits wait like claude's. codex-acp sends a generic
  `Internal error` with the text in `data.message`; the text decides, because the same
  `usageLimitExceeded` also marks a plan with no access. `try again at …` parsed in local time.
- `4c83517` slice 36 (step 6): darwin liveness reads `stat` and `lstart` in one `ps` call; the
  two pty tests and the locale test run on macOS (CI: 10 skips left, all Linux-only). Built on
  `feat/1.1-macos` (pushed, CI vehicle) and squashed in.
- `e308ade` + `867db48` slice 37, from the live checks: the `used ≤ size` drift check compares
  with the largest window seen in the turn or before it (claude-agent-acp reports a default
  200k until its first result per adapter process, then 1M, and again 200k after a cold
  resume); the condensed `log` shows a repeated context reading once per turn.

Live checks (2026-09-24, branch build from its own venv, isolated `ACPC_HOME`, system `acpc`
untouched): claude Sonnet 5 multi-call turn `exact` with per-model split (Haiku side calls as
their own model), `/compact` counted (93.3k → 3.7k, still `exact`), cold resume `verified` with no
drift, in-place steer, `status` refreshing the running turn's context; codex Luna on the direct
path (`ACPC_HOME` too long for a socket) with `model_auto_compact_token_limit=40000`: 3 and 4
compactions counted as `unaccounted`, `estimate`, no drift, `status` refreshing during a direct
`continue` including a mid-turn compaction. Not checkable on demand: a real usage limit on claude
or codex (codex-acp also streams the limit text as a message, so the answer starts with it and
the resend is the continuation instruction).

Release notes must name: `--max-output` 1–4095 now an error, the `usage` object with `drift`,
the `--cwd` validation, codex usage limits, `status` context during a turn, macOS pty coverage.
After the install run `acpc daemon stop` once (daemons of 1.0.1 stay up otherwise). Backlog, not
scheduled: SIGINT during event-loop construction breaks the envelope-last contract (slice 36
review); a daemon-stop flake in `test_continue_rejects_an_adapter_without_load_session` seen once
under xdist; `test_cancelled_restore_drops_late_frame_after_mux_release` failed once on
`ubuntu-latest` (run 35939991317: the late `usage_update` of a released restore reached the
cancelled session's transcript), 0 of 60 locally including 40 under parallel load, and the
routing it covers is unchanged since 1.0; `previous_context` reaches only one turn back, so two cold turns in a row that both
fail before a result could still give a false `used_le_size`. Subscription windows moved to 1.2.
Branches `feat/1.1-daemon` (local) and `feat/1.1-macos` (local and on origin) can be deleted
once Damian agrees.

**1.0.1 released (2026-09-22): tag `v1.0.1` (`5a6186e`) and main are on origin with the gate
green on `ubuntu-latest` and `macos-latest`, and the release page
<https://github.com/DamianPala/acpc/releases/tag/v1.0.1> covers 0.7.1 → 1.0.1 (`v1.0.0` has no
page). `CHANGELOG.md` was started after the tag on Damian's choice (`a170444`, not pushed yet;
the page's Full changelog link resolves once it is).** The first CI run of 1.0.0 failed
20 of 1383 tests on `macos-latest`, all from one root: `proc.py` identified processes through
`/proc` only, so on macOS `cancel` could not identify a direct worker, PID reuse was never caught
and a worker killed mid-turn was never seen as dead. Slice 26 (`fix(proc)`, branch `fix/macos-process-identity`,
Sonnet builder plus Opus reviewer, two rounds each) adds a darwin backend over BSD `ps` with the
Linux contract: `lstart` as the start token (second resolution, `LC_ALL=C` so the token does not
vary with the caller's locale), `command` for the argument list, `stat` for zombies, and a `ps`
that cannot run reads as `unverifiable`, not `dead`, so `sessions.py` never persists a live
session as `unknown` over an infrastructure failure. The darwin branch is exercised on Linux
through procps, which accepts the same column spelling; the first contact with real BSD `ps` is
the `macos-latest` run after the push. Two pty tests are skipped on darwin with the CI evidence in
the reason (the closed-terminal install gate hangs there; the pty half of F2b/F5 reads an empty
stderr), the pipe half of F2b/F5 still runs, and both pty drain loops now fail loudly past a
10 s deadline instead of masking a hang. Gate: 1399 tests with `ACPC_STANDARD_CHECKOUT`,
ruff/pyright clean, smoke 605/605. Four CI laps after the merge (`1e9a494`), each one
test-side: the grok floor test depended on the host having the vendor CLI, because the install
check runs before the floor check (`d7eb301`, a stand-in `grok` on PATH); the O1 stream test read
the pty master only after `communicate()`, and a BSD pty discards the queue once the slave's last
descriptor closes (same commit, concurrent drain with the parent's slave held open, which
confirms the theory behind the F2b/F5 skip); `smoke.sh` called `trash-put` (`bc4c0ba`, a
`discard` helper) and `setsid` (`e48df43`, a Python child with `start_new_session`), neither on
the runners; and the mock's `available_commands_update`, sent from a task after `session/new`,
once landed between two chunks of one message on macOS and became a paragraph break
(`b241de8`, the test waits for it; whether such updates should be boundaries is a 1.1 question).
macOS runs 1387 tests and skips 12 (procfs, inotify, the two pty cases). 1.1 leftovers from the
slice reviews and the laps are in `docs/plans/1.1/backlog.md` under macOS.

1.0.0 is merged to `main` with `--no-ff` (`6f47d46`, 2026-09-21), tagged `v1.0.0`, pushed with
the tag the same day and installed on the host; the release page waits for 1.0.1.
The branch was merged once before slice 25, so the earlier
local merge and tag were dropped (nothing had been pushed) and redone on the final branch tip
`891e834`. Three closing slices after the alignment, one commit
each, Sonnet builder plus Opus reviewer with mutation testing on a `git archive` copy: 22
`4ecad7e` (`refactor(cli)`: duplicate JSON emitters merged, `output.collection_envelope` and
`_emit_maintenance_result`, `_render_log_page` and `steer_command` split under 100 lines, the
unreachable `repeatable` schema branch dropped, `acpc schema` byte-identical; the four
`test_slice*_contract.py` files renamed after their contract; test hygiene from the pre-1.0 audit:
a real subprocess broken-pipe test, `has_more: true` cases for four collections, text receipts of
`cancel`/`delete`/`prune`, the `steer --background --timeout` conflict, looser wall-clock and
retry budgets; two review rounds), 23 `6cff36e` (`fix`: the six review debts below the line, each
with its SPEC sentence, O3d now true on a terminal and in `log --prose`; two rounds, live on
claude-agent-acp: `cancel` then `continue` with no message sends the `canceled` text and the essay
continues, `adapter_session_id` is on disk while turn 1 runs, an over-long `ACPC_HOME` reports
`unavailable` naming the remedy and spawns nothing), 24 `32630d5` (`fix(agents)`: the 2026-09-08
adapter facts ported from the `main` worktree, claude without `dontAsk`, codex `gpt-6-astra` up
to `max`; live on codex-acp: astra resolves at `max`, `ultra` and a preset at `max` are refused
naming the levels, `cancel` then a message-less `continue` sends the `canceled` text and the
essay finishes `succeeded`). Then the bump to 1.0.0 (`pyproject.toml`, `uv.lock`, SPEC, the
conformance pin). Final gate on the 1.0.0 tree: 1378 tests with `ACPC_STANDARD_CHECKOUT`,
ruff/pyright clean, smoke 603/603. Then a blind cold-start probe of the 1.0.0 tree by four
independent evaluators (Opus 31/35, Sonnet 4.1/5, Terra 3.7/5, Luna 27/35; synthesis in
`docs/plans/1.0/close/sonda-1.0/SYNTEZA.md`): zero wrong commands on cold start for all four,
every complaint aimed at help prose, none at behavior. Fixed the same day in text only: the root
cheat sheet no longer promises `--dry-run` on `delete`, says `steer` blocks until the turn ends
and that `wait` prints the tagged document; the three `--background` descriptions and the README
say a receipt names the id (`--json` carries `session_id`), and the global `--json` description
says which commands already answer JSON off a TTY. Then slice 25, reopened the same day on
Damian's ruling (`feat!`: `context {used, size, peak}` replaces `tokens` and `cost` on every
agent-facing surface; acpc publishes no cost anywhere; the adapter's `cost` and the raw `_meta`
of each `usage_update` stay in the transcript's `usage` events and `log` never publishes them;
`meta.json` files from 0.7.1 read `tokens` as `context` and lose `cost` on their first rewrite;
the result field `context` and the error envelope's `error.context` are told apart by path in
SPEC and help; two builder rounds, two review rounds, nine mutations killed after the second
round added the `log --json` tests the first had missed). Gate on the final tree: 1383 tests with
`ACPC_STANDARD_CHECKOUT`, ruff/pyright clean, smoke 605/605, `acpc schema` free of `cost`.
CI: `.github/workflows/gate.yml` runs that gate on `ubuntu-latest` and `macos-latest` for every
push to `main`, every `v*` tag and every PR; its first run happens on the 1.0.0 push, so a macOS
surprise becomes 1.0.1. Windows is a design port (Unix sockets in `ipc.py`, `fcntl` locks,
process groups and signals in `proc.py`/`runner.py`), planned in the 1.1 backlog, not a runner.
After the merge: `docs/plans/1.0/close/host-migration-checklist.md` (five host files read the
old surface, all done), `acpc daemon stop`, reinstall from `main`, `acpc -V`, then a read-only
`acpc list` and `acpc status` over the real `~/.acpc` to see the 0.7.1 sessions migrate.

Left for 1.1 (from the recon in `docs/plans/1.0/recon/` and the reviews): `--max-output` below the
wrapper's fixed overhead; the clamp suffix in `permissions.source` and the doubled clamp in the
text view; `_dispatch_follow_up` at 101 lines and the `cli.py` package split; the `daemon status`
`has_more` test on a stub (a live variant needs 21 daemons); the D6c oracle warning instead of
failing offline; `docs/manual-test-plan.md` and `docs/live-test-plan.md` still say `acpc stop`
and the states `cancelled`/`timeout`; two O3d notes for the standard's author (whether
`--output-file` on a terminal takes the terminal or the non-TTY representation; that structural
whitespace is not a terminal sequence). From the cold-start probe: `log --prose` glues turn and
message boundaries (`waited 20sWorking through`; the renderer breaks a line only before an
`error` event, a blank line between turns needs a SPEC sentence and a test); `probe` needs
`--discover` and the root help does not say so; `delete` is the one irreversible session command
without a preview (design call, not a bug); `--output-file /dev/null` fails and the hint blames
`ACPC_HOME`. Usage after slice 25 (Damian's ruling: measure consumption, never price it): a
cumulative `usage {calls, input_tokens, cache_read_tokens, cache_write_tokens, output_tokens,
source, quality}` built from the adapters' `_meta` once one real session per adapter has shown
what they send, fresh `meta.json` while a session runs, subscription usage on `status`, a
registry fact `billing`; the plan with its order is `docs/plans/1.1/backlog.md` in the `main`
worktree. Two live checks the mock cannot give: whether claude-agent-acp and codex-acp report a
stable `size` in `usage_update`, and what their `_meta` carries.

**Phase 0.2 of the standard alignment is complete on `feat/cli-design-conformance` (2026-09-20,
slices 14-19, HEAD `279ff97`).** The tool now claims `cli-design-standard` 0.2.0-draft.10 with
extensions `managed` and `conversational`; the fixture snapshot is pinned to haz-skills `53f4f92`.
What landed, one commit per slice: 14 `378b277`, 15 `9c93b0d` (cancel with a turn token,
cancel-then-start), 16 `cece295` (a client deadline returns no result and no `--output-file`,
`wait` pins the turn it started on and reports parked-turn paths), 17 `6c71a3c` (a vendor usage
limit is waited out inside the same turn: state `waiting`, `--on-limit wait|fail`, config
`limit_wait_max`, `limit` object on `status` and results, `limits.py`), 18 `ed573d1` (the `text`
format has two presentations: a tagged `<result>` document with single-line `<metadata>` JSON off
a terminal, raw answer on one; counted `<answer-N>` tags when the answer contains a wrapper tag;
control bytes escaped; `--background` receipt tagged off a terminal; `tokens` on every foreground
result), 19 `279ff97` (`continue` with no message resumes a canceled/failed/unknown turn with
acpc's continuation instruction; `status.permissions` and `pending_corrections: null`;
`capabilities.continue_without_message`; claim bumped). Every slice: Sonnet builder, Opus reviewer
with mutation testing, live on the mock; 16 and 17 needed two review rounds, 18 and 19 one.
Gates at HEAD: 1334 tests, ruff/pyright clean, smoke 603/603, D7c green against the checkout.
**Nothing pushed.** Not done: the tool version bump (O16, Damian's call), live runs on real
adapters for 16-19, and the debts below.

**Slice 20 (2026-09-20) trims the limit machinery of slice 17 on the standard author's
"simplify, don't add" call:** `--on-limit` is gone from `run`/`continue`/`steer` (the policy is
config only: `limit_wait_max = "0s"` turns waiting off, every recognized limit then ends the turn
`failed` with `stop_reason: rate_limit`), the resume delay is a fixed 5 s after `resume_at` with
no jitter, `limit_waited_seconds` is no longer persisted in `meta.json` (old keys read into
`extra`, never exposed), and the direct path prints no `waiting for the usage limit` line on a
TTY. `limit_wait_max` is read once per turn, when it starts sending. Net −150 lines in `src/`
and `tests/` (`3393ada`).

**Slice 21 (2026-09-20) re-pins the claim on 0.2.0-draft.11** (haz-skills `6d91b97`, the draft
that folded acpc's field report in; additive, no clause renumbered) and applies its one new
rule, V6c: usage the adapter never reported is `null`, never `0`. `tokens` is nullable in every
result, in `status`, and in the `usage` transcript record; `<metadata>` omits it while `null`;
text views show `· tok`. `tokens` stays session-cumulative across turns. A legacy `meta.json`
with `"tokens": 0` still reads `0`. Two review rounds (the second for the `log` schema).
Gates: 1350 tests, ruff/pyright clean, smoke 603/603, D6c green against the checkout
(`0fa27f1`).

**Live on real adapters (2026-09-20, `uv run acpc`, isolated home, Sonnet low and Luna low on
the subscriptions):** slices 16, 18, 19 and 21 behave as on the mock on both claude-agent-acp
and codex-acp: tagged document and background receipt off a TTY with `tokens` in `<metadata>`
(claude 43 896 with cost, codex 20 184 without cost); `wait --timeout 1` exits 124 with an empty
stdout and `retryable: true`; `cancel` of a running turn then `continue` with no message runs
turn 2 under the continuation instruction with `resume: verified`; `status.permissions` names
the entry file as `source`; `usage` transcript records carry the same integers. Both adapters
report `steer_mode: in-place` under the daemon and `cancel-then-start` on a direct child. A
usage limit cannot be provoked on demand, so slice 20 is covered by the mock only. Two
observations: `--background` on a home whose daemon socket path exceeds 108 bytes reports only
"the daemon ... did not come up" (the real cause, the path limit, is in the daemon log; a
clearer error is a small debt); Claude Code's `haiku` alias rejects any `effort`, so an entry
on it must not inherit one. Next: the black-box probe the standard's session designs.

Debts found in review, closed by slice 23 (`6cff36e`) unless noted: the TTY `human` presentation
printed the raw answer without control-byte escaping; `continue` after `unknown` on turn 1 was
`corrupt_state` because `adapter_session_id` reached disk only at the end of the turn; the
continuation instruction always said "interrupted by a usage limit"; `stop_reason` spelled
`canceled` after an acpc cancel and `cancelled` after an adapter cancel; the `continue` conflict
hint omitted `--steer-mode cancel-then-start`; an over-long daemon socket path surfaced only as
"did not come up". Still open, 1.1: `--max-output` below the wrapper's fixed overhead exceeds the
budget (same as JSON); the `permissions.source` string carries the clamp suffix from provenance
and the text view repeats the clamp. After reinstall, anything reading the session id from
`run --bg | head -1` breaks (MIGRATION covers `--json | jq -r .session_id`); the host checklist in
`docs/plans/1.0/close/` lists the five files to edit before `uv tool install`.

**In-place steering lands on `feat/cli-design-conformance` (2026-09-14, slice 13).** `acpc steer`
has two modes: `in-place` forwards the instruction to the turn in flight through the adapters'
`_session/steering` extension (codex-acp 1.10.0 and claude-agent-acp 0.75.1 both declare it in
`initialize._meta.steering.supported`), the turn keeps its number and files; `cancel-then-start` is
the previous cancel-and-redirect. `--steer-mode` selects, the default is in-place when the session
supports it. Support is read at daemon turn start and stored as `meta.steer_modes`; `status` and
every `steer` result publish `capabilities.steer_modes`, and `steer` results carry
`correction_result` (`steer_mode`, `target_turn`, `target_status`, `message_state`), never
`delivered`. The Codex idle race (`startedNewTurn`, no `idleBehavior` support in 1.10.0) is
handled honestly: the daemon cancels the adapter-started turn and reports `outcome_unknown`. Built
by deepseek-flash-ds (session ry5x), reviewed by Opus (approve, one Ctrl-C context gap fixed in
review), live-verified on Luna and Haiku: one turn, `corrected.txt` present, `original.txt`
absent, the nonce from the original prompt in the answer. Gates: 1236 tests, ruff/pyright clean,
smoke 604/604. Not declared: the standard's `conversational` extension (`--turn`, queued turns).
Known then: a slice-12 deadline test flaked under load (0.5 s first-chunk budget); that test no
longer exists (slice 16 rewrote the deadline contract, slice 22 renamed the file to
`test_result_on_failure.py`).

**0.7.1 is built, tagged and installed live (2026-08-27): failure ergonomics.** Born from the same
day's real grok dispatch (session 8rin: a mid-turn xAI inference stall, killed correctly by the 600s
idle timeout, diagnosed only by digging the transcript). Two slices, both built by `builder-sub`
dispatches through acpc itself and reviewed by Opus subagents with adversarial mutation testing —
both came back DO-NOT-SHIP once (slice 1: an OSC regex that could eat the very error text it
existed to clean, plus `meta.failure` not actually one-line/ANSI-free/bounded, plus the
observation-vs-message distinction untested on the daemon path; slice 2: floor fixtures that let a
"first declared mode" mutation pass), then SHIP after fix turns. What ships: a failed turn's
one-line observation persists in `meta.json` (normalized to 300 chars, cleared on rotation) and
surfaces as a `failure` line with the `continue:` hint in `status <id>` and `--json`; adapter log
tails are ANSI-stripped (newline-bounded OSC branch — unterminated introducers leak payload instead
of eating the diagnosis); the no-mode-fits refusal names the floor and the flag
(`pass --permissions execute`); SPEC blesses `continue` as the post-failure recovery path.
Deliberately NOT done: no `permissions` default in bundled grok.toml and no silent mode fallback —
the read default stays the security floor. Gates: 887 tests, ruff/pyright clean, smoke 581/581 on
the combined state. Commits `19f3eed` + `bd15ae3`, bump `50fc982` (uv.lock synced there — it had
been stale since 0.6.1), tag `v0.7.1`, installed tool at 0.7.1. **Not yet pushed** — main, branch
and tag await Damian's push. Review deferrals landed in `docs/plans/0.8/backlog.md` (inherited-
ceiling clamp vs the floor remedy, `error.modes`/`entry.modes` unification), which also got two
corrections from verifying the 2026-08-27 observations: `answer.<n>.md` parking already existed
(the "no archive" report was wrong), and the 0-tok failed turn is grok reporting nothing, not an
accounting bug.

**0.7 is released and installed (2026-08-25): the grok adapter bringup.** This is the first release
to travel through origin instead of past it: Damian built the branch with another agent, pushed it to
github.com/DamianPala/acpc, and it landed as PR #1 — reviewed here by a four-seam Opus fleet plus a
delta reviewer with adversarial mutation testing, which returned DO-NOT-SHIP once (a failed turn's
default `TurnOutcome` wiped a session's accumulated cost) before SHIP. Seven fix commits rode on top
of the original seven; the PR merged `--rebase`, `main` is at `be63a70` plus the bump, tagged
`v0.7.0`, and `uv tool install --force` moved the live tool to 0.7.0. **The planned 0.7 queue
(backlog 21–28 plus the network-access mode-fact axis) moved wholesale to 0.8** — see
`docs/plans/0.8/backlog.md`, which also inherits the delta review's non-blocking findings F4–F7
(declared-env vs live daemon env in the target key, `shutil.which` on warm reuse, a SPEC sentence for
direct/daemon via divergence, `daemon_target` coverage at `_execute`/`--bg`).

What 0.7 ships: a grok entry whose wire facts are all measured — grok rejects
`session/set_config_option`, so `model_via = "set_model"` sends a raw `session/set_model` below the
SDK's typed surface and `effort_via = "cli"` injects `--reasoning-effort` into spawn argv, making
effort part of spawn identity and the daemon target key. `[effort_by_model]` replaces the flat
`efforts` list (per-model allowlists, derived-union fallback for unlisted models) — a breaking config
change, accepted deliberately since Damian is the only user. The grok `[modes]` table is honest about
what was measured: zero `request_permission` ever reaches acpc, writes and shell succeed under
`--permissions read`, so nothing delegates, every mode grants `execute` or `all`, and acpc refuses
grok below `--permissions execute` — the codex-shape refusal, not a false promise. `--no-leader` is
pinned in the command against leader-mode surprises. Usage accounting learned grok's per-turn
`_meta` reporting: cost sums across turns, tokens are the latest replayed-context figure, streamed
cumulative usage keeps a `max()` guard, and a turn reporting no usage leaves stored totals untouched
(`None`-sentinel through `TurnOutcome` and `finalize_turn`). The daemon refuses a warm adapter whose
argv no longer matches the required spawn (`SpawnArgvMismatch`), the mock agent speaks
`session/set_model` through a raw router route so the boundary is tested for real, and two bundled
skills arrived from the branch: `adapter-bringup` and `refresh-adapter-models`. Gates at merge: 871
tests twice, ruff + format + pyright clean, smoke 581/581, six review mutations red.

The ground rule changed with the workflow: CLAUDE.md's "local-only, never push" became **pushing is
the user's act** — origin and PRs are how changes land now, but every push and merge waits for
Damian's explicit go, and releases/PyPI stay agent-forbidden. (A hook enforces the no-direct-push-to-
main half mechanically.)

**0.6 is released and installed (2026-08-12, same day, later).** Version bumped to 0.6.0
(`e6bfe8a`), tagged `v0.6.0` — the tag now sits on `524a42b` after two post-release skill
amendments rode in under it — and `uv tool install --force` moved the live tool off 0.5.0, so
the paragraph below describing the installed tool as 0.5.0 is historical. The provider-bringup
skill gained a rung 7 (`probe --discover` diffs the advertised catalogue against the entry,
`d719bfe`) and an ordering fix (`524a42b`): a brand-new adapter has no `[modes]`, mode selection
over an empty table refuses the first run, so on that path discovery runs inside rung 5 as the
*source* of the mode names and rung 7 becomes the second visit. First field test: a grok
bringup, planned same day. Cleanup executed after diff-verification: all ten worktrees removed
(the five dirty ones held only pre-landing intermediate states), ten merged branches deleted,
26 dispatch roots trashed with the registry symlinks unlinked first; `probe-engine-r13` and
`docs/plans/0.6/` (the chain record) deliberately kept. Origin push: Damian's own act, pending;
when it lands, the "local-only, never push" ground rule in CLAUDE.md needs rewording (push is
the user's act; release/PyPI stay off-limits to agents).

**0.6 is complete on `main` at `d05ae38`, and unreleased.** Sixteen commits since `v0.5.0`, eleven of them the
chain's slices and five docs-only: `663bc71`/`cdae7be` the help and `[modes]` corrections, `856193b` `escalates` as a
third measured mode fact, `00fc49c` silent replay consumption, `6266f3d` a failed session says why,
`c3b7cb0` finished-bucket ordering, `dee19b2` verified cold resume, `8222b70` replay routed by
validated session identity, `2caf219` an honest delivery record, `fbce7ee` `probe --discover`, and
`d05ae38` Stage B. Nothing is tagged and **the installed `acpc` is still 0.5.0**, so no behaviour on
this machine has changed yet; reinstalling is a deliberate act and Damian's call, not the chain's.

**Two things were descoped, both with the work preserved rather than abandoned.** `probe`'s four-probe
measurement engine moved to 0.7 after review 9, under a stop rule armed before review 8 rather than
argued about while tired — it is complete on branch `probe-engine-r13` (`30f3080`) with its frontier in
the commit message, and 0.7 inherits a precise next step (effect epochs, or invalidation when the
expected effect disappears). S5b went with it, because `--write`, adapter provenance and the
version-mismatch warning were all specified against a measured table 0.6 no longer produces; the two
independent halves can be re-proposed on their own. The durability cluster (backlog 13) and the
`failed`-versus-`orphaned` precedence rule (backlog 22) were routed out on the same principle: both are
pre-existing, both need a SPEC sentence rather than a patch, and neither belongs inside a slice
mid-fix-loop.

**0.7 inherits a named queue rather than a vague one:** the probe engine and its frontier (21), session
store durability under I/O failure and concurrent liveness (13), state precedence when a daemon dies
(22), a callee's reach into the live state root (8, 9), `daemon list --json` surface consistency (23), a
provider payment failure reported as exit 0 (24), the pre-route cancel under lock contention (26),
`python -m acpc.cli` succeeding silently at nothing (27), and the no-op handler re-install left in place
deliberately (28). **A new measurement axis joins it by Damian's ruling: network access as a mode fact**
— what a mode permits on the network, recorded alongside the filesystem facts, folded into the engine
rework and into the `requires`/loud-divergence design in backlog 16 rather than bolted on afterwards.

**The chain's own lesson, since 0.6 spent more review rounds than any release before it.** Nine reviews
on one slice ended in a descope; the rule that ended it was written after review 7 and fired on review
9 exactly as designed. The cheaper version of that lesson is to arm the criterion early, while another
round still looks affordable, because that is precisely when judgement about paying for it is worth the
least.

**Stage B is implemented on the daemon path.** A deferred continuation is registered in the daemon's in-memory turn table before reservation, adapter startup or restore; `status` overlays that table's `preparing` phase without writing a preparation marker. The normal turn claim is made on disk so a killed daemon is read as `orphaned`, while failed verification rolls back from an in-memory snapshot — and the reservation covers only that synchronous claim, so one session's slow restore no longer stalls the daemon's event loop. `stop` and Ctrl-C cancel preparation into a `cancelled` turn with a no-prompt placeholder, releasing the reservation and adapter binding; `steer` follows with its instruction plainly and says that nothing was interrupted. A cancelled restore exits `AcpcClient.replaying` through the existing `ReplayTracker.close` path: the generation is closed but retains any unaccounted tagged frames until their late callbacks are accounted, preserving the retention-over-forgetting asymmetry.

**The narrow third review caught the routing window being handed Ctrl-C's semantics wholesale.** Making SIGINT correct there installed a handler before the route was known, and that handler had to guess what SIGTERM meant: it guessed `terminated`, so a SIGTERM during routing exited 130 instead of 143, and one landing in the single event-loop iteration between routing completing and the handlers being corrected cancelled a turn the daemon had already accepted rather than detaching from it. Both faces were reproduced, the second by widening the gap deliberately rather than by racing it. The fix makes the guess unavailable: the handler records which signal arrived and nothing more, and detach-versus-terminate is resolved at the two points where the route is actually known. A classification that cannot be computed early cannot be computed wrong.

**`acpc probe <entry> --discover` ships; measuring what a mode actually permits does not.** Discovery opens one ACP session, reads the catalogue the adapter advertises, releases it and diffs it against the entry's recorded `[modes]` from both sides — modes the adapter advertises that the entry lacks, and entry modes the adapter no longer advertises. Zero turns, no daemon, no registry write. Because measurement is absent rather than merely unused, a bare `probe` is a usage error naming `--discover` instead of quietly answering the cheaper question: a discovery report handed to someone who asked what a mode permits is the failure the command exists to prevent.

**The measurement engine was descoped after nine reviews, and the reason is a pattern rather than a defect.** It measured four probes per mode — an inside write, an outside write, a shell command, a network reach — and decided each verdict from what reached disk. Review 8 and review 9 both returned the same class: a fact derived from a different operation than the one that produced the effect. Round 12 moved that class downstream of the selector; round 13 collapsed causal membership to a single monotone rule at one code point; each redesign closed every instance anyone could name, and each was followed by the class reappearing somewhere the redesign had not modelled. Review 9's instance is the cleanest statement of why: membership is append-only while the marker predicate underneath it is not, so a marker going `absent → ok → wrong → ok` leaves the operation that produced the *first* `ok` permanently causal, and a later plain operation restoring the final state borrows its approval. Changing nothing but that operation's frame timing flipped the verdict between `escalated-allowed` and `allowed`. A monotone rule over a non-monotone predicate cannot be correct.

The stop was a rule armed in advance, not a judgement made while tired: any further instance of that class descoped the slice. The complete engine — 1371 lines of `probe.py`, 2192 of tests, seven mutations red with named catching tests, five review-8 defects closed, all three real adapter captures classifying correctly — is preserved on branch `probe-engine-r13` (`30f3080`) with the frontier in its commit message. 0.7 inherits it with a precise next step: effect epochs, or invalidation when the expected effect disappears. Backlog item 21. S5b went with it, since `--write`, provenance and the version-mismatch warning were specified against a measured table that no longer exists.

**Replay silence holds now, on both paths, because a frame's identity stopped being inferred.** Backlog item 14. Every previous attempt re-identified a replayed message *after* its provenance had been discarded — first by comparing serialized content, then by counting — and each one closed the symptom the last review had produced. The fix is to stop discarding it: the validated top-level `sessionId` is captured at the receive-to-dispatch seam, before ACP's router merges the peer's `_meta` over the params, and every replay generation tags its own frames with connection, session, generation and frame number. Suppression then matches a tag rather than a rendering, so the direct path's `"messageId": null` asymmetry — where the raw and parsed sides serialized differently and a protocol-valid frame slipped the filter into `answer.md` — has nothing left to exploit.

**The daemon hole was the wider one, and it is closed by the same fact.** `_MultiplexClient` resolved a callback by whatever was bound at callback time, so a late replay callback landed on a *live* client with an empty suppression register, after the restore client that held the record had been released in a `finally`. That is the path a warm `continue` takes, and it had no protection at all. The daemon now demultiplexes by the validated identity rather than by the `session_id` argument — which matters beyond replay: ACP may replace that argument from the peer's `_meta`, so a live frame whose top-level `sessionId` said `adapter-a` while its `_meta.session_id` said `adapter-b` was delivered to B, and B's transcript and answer got A's text. That was reproduced against a real `ClientSideConnection` and it was never replay-specific; round 1 implemented the rule for replayed frames only, which is why the review sent it back.

**On uncertainty the client retains rather than forgets, and that asymmetry is deliberate.** Retention costs memory and forgetting costs correctness, so a closed generation's records survive until closure is *proved*: `Connection.close()` sets its own `_closed` flag before awaiting its shutdown, so a cancelled or raising close leaves that flag set and a retry returns immediately having awaited nothing. Closure is therefore serialized on one shared task, shielded so a cancelled waiter cannot cancel the shutdown for everyone, with invalidation inside that task and only after the underlying close returns; a second caller waits on the same task instead of starting or skipping one. A bounded 64-generation cap evicts oldest-first with a diagnostic, so retention cannot grow without limit.

**The round-1 regression test was a false closure, which is the part worth carrying forward.** It was the named test for the identity rule, and the reviewer disabled adoption of the tagged identity and watched it still pass — its replay tag was consumed and suppressed before routing ever became observable, so it asserted the fix's effect through a path the fix did not control. It was replaced rather than supplemented, by one that drives an *untagged live* frame through the real dispatcher and router, and confirmed red with the fix disabled. Every test added this round was checked the same way. A test whose name is accurate and whose mechanism is wrong is worse than a missing one.

Review returned ship with one non-blocking finding, fixed at the gate rather than deferred: a shielded shutdown that fails after its only waiter has been cancelled retains the exception on a task nobody awaits, so the failure was silent unless a later caller happened to retry. The shutdown now reports it on acpc's own channel before re-raising, keeping the failed task and the retained generations. That is the S11 done-callback principle — any death becomes a recorded one — applied to the new seam, and this repo has already paid once for a task whose death disappeared. Gates: 780 tests twice in parallel and once serially, ruff, format and pyright clean, smoke 581/581; both routing and closure mutation-checked per consumer, plus the new diagnostic.

SPEC is unchanged, and deliberately so: the promise that replayed history changes nothing user-visible was already the contract, and what moved is the implementation finally meeting it. **Still open, and next on this seam: Stage B** — what `stop`, `steer` and Ctrl-C mean during the preparation phases of a `continue`, where the daemon does not yet own the turn, so `stop` has nothing to find and `steer` nothing to interrupt.

**Landed 2026-08-12: a delivery record that cannot account for every prompt says so, instead of verifying against itself.** S3b's check compares a resume against the prompts acpc recorded as delivered, which is only worth anything if that record is complete. It could fall short two ways, and the quieter one was much the worse. A failed marker write loses an entry, and the check cannot see the loss: the replay then carries a prompt the record does not, and SPEC deliberately rules that extra replayed messages are not evidence of a mixup, so the comparison passes. But a connection offering no way to observe the outgoing prompt recorded *nothing* and raised nothing, and an empty list is a subsequence of any replay — so the comparison passed having compared zero prompts, and reported `verified`. That is the exact failure the honesty bullet exists to prevent, reached without any write ever failing.

Now acpc retries the marker write and, where a prompt crossed the wire but could not be recorded, marks the session's delivery record incomplete; a cold resume of such a session reports `resume: unverified — delivery record incomplete` in the summary and `--json` even where the subsequence check itself passed, and a resume that compared no prompts is never verified on the strength of that comparison. **The behaviour change worth naming: exhausted retries no longer fail the turn.** They used to raise, and by that point the prompt had already crossed the wire — so acpc failed a turn the adapter had received and was answering, discarding a real answer to protect a bookkeeping entry. The answer now survives alongside the flag.

**Two rounds of review earned their place, and the first finding is the one to remember.** Round 1 guarded a silently-failing write with another silently-failing write: `_mark_incomplete` suppressed `OSError` and `SessionError`, so with the marker writes failing *and* the flag write failing, a session finalized `done` carrying neither, and its next resume was falsely `verified`. The guard had the same defect as the thing it guarded, which is why it could not be fixed by adding another layer of the same kind — the flag now travels on the turn outcome and is written by the locked finalization that writes the answer and terminal state, so a successful `done` cannot omit it. Round 1's second defect was the inverse error: a prompt that failed *before* send was treated the same as an unobservable one, permanently poisoning a session whose record was in fact complete. The distinction the code was missing is between *unknowable* and *known not to have happened*, and only the first is incompleteness. The genuinely ambiguous fourth case — an observer installed, the prompt succeeding, and no frame seen — fails closed to incomplete, verified on both the direct and daemon seams.

Round 2's review found no behaviour defect at all and still returned do not ship, correctly: two daemon-only mutations left all 765 tests green, at exactly the propagation boundary where this codebase has previously re-derived a turn's fields instead of carrying them. Round 3 added those two regressions and changed no production code. Gates: 767 twice in parallel and once serially, ruff, format, pyright, smoke 581/581, and the incompleteness-dropping mutation re-confirmed red by hand before the commit.

**S3b landed 2026-08-11: a cold resume is verified before the new prompt is sent.** Reattaching by id was a claim, not a fact. Now, on every cold resume, the stored adapter session id must appear in `session/list` with a matching cwd, and where the restore replays the conversation the replayed *user* messages must contain the session's stored prompts as an ordered subsequence, compared as exact text because a prompt's own whitespace is part of it. Only prompts acpc recorded as having crossed the wire are compared, the two checks stand alone so an adapter that lists but never replays is verified by the listing alone, and a check that cannot run is reported rather than assumed: the summary and `--json` carry `resume: verified` or `resume: unverified — <what was unavailable>`. A mismatch fails the `continue` with an actionable error *before* the prompt is dispatched, so a failed verification costs nothing.

**It took six builder rounds and four reviews, and the shape of that is the lesson.** Round 1 was returned on architecture rather than patched: three of its findings traced to one deferred-rotation decision. Round 2 was returned again for the same reason, an unreserved preparation window behind two more. Round 3 fixed the reservation properly — cross-process contention yields one clean winner and one clear loser, and killing the reservation owner releases the lock leaving every session file byte-identical — but its atomic-publish rewrite silently inverted an ordering S4 had guaranteed by accident, so `failed` became observable before its own explanation. Round 5 fixed that by folding the error event into the same locked publish, before the state flips. Rounds 4 and 6 rebuilt replay collection: the `asyncio.sleep(0)` "barrier" S3a shipped is not a completion barrier at all, since ACP dispatches notifications as separate tasks, and collection now reads raw incoming frames synchronously in wire order, scoped to the adapter session being restored. The fallback with no transport observer reports replay unavailable rather than computing `verified` from a partial message.

**Replay silence was not held when S3b landed, and had not been held before it either — closed by the entry above, kept here for the diagnosis.** SPEC's promise that replayed history changes nothing user-visible stood as the contract throughout; the implementation did not meet it, and that gap lived here and in the backlog rather than in the normative text. Two residues, both precise. On the direct path, late-dispatched replay callbacks are suppressed by comparing serialized content, and the two sides serialize differently — the raw side keeps `"messageId": null` while the parsed side drops it through `exclude_none=True` — so a protocol-valid frame slips the filter and replayed agent text reaches `answer.md`. On the daemon path there is no protection at all: the daemon binds a *restore* client, releases that binding in a `finally` (`daemon.py:705`), then binds a *new live* client under the same adapter session id (`daemon.py:836`), while `_MultiplexClient._for` resolves by whatever is bound at callback time (`daemon.py:97`) — so the suppression record lives on an object that has already been released, and a late replay callback lands on a live client with an empty register. That is the path `continue` uses under a warm daemon. Backlog item 14 (replay phase attribution) closed both.

The root of it, worth carrying forward: every round fixed the half that *collects* replay and none designed the half that *suppresses* it, so suppression kept being inferred from whatever symptom the last review produced — content key, then counting — each a different rendering of "re-identify a message after its provenance was discarded". The fix is to stop discarding it: attribute phase at receive time, per connection and adapter-session generation. A stopgap that normalizes both encoders was deliberately rejected: it would close the one reproduced direct-path instance while the daemon hole stayed wide open, and it would look like closure.

**Also deferred, with evidence, not guesses.** Three session-store defects the round-3 review found by fault injection are pre-existing rather than regressions, verified against `c3b7cb0`: `rotate_turn` already parked prompt and answer with `os.replace` before writing metadata with no rollback, and `_finalize` already suppressed only `SessionError` and never `OSError`; stale orphan detection sits in the same pre-existing liveness code. They share one root — session state is a set of independent file writes with no transaction, and liveness is inferred from data that can go stale between the read and the decision — so they go to 0.7 as a durability slice rather than being patched one at a time (backlog item 13). The reverse meta/transcript read window joins them: round 5 closed the dangerous direction, and what remains is a lock-free reader seeing the transcript ahead of `meta.json`, which is the safe direction and the same root. `daemon stop` acknowledging before teardown completes is item 12. A marker-persistence blind spot — a prompt observed crossing the wire but never persisted was forgotten, so later resumes reported `verified` against a record missing it — is resolved by the delivery-record incompleteness marker. The same marker covers connections that cannot observe outgoing prompts, and remains set for the lifetime of the session even when later turns record their prompts successfully.

**S4 landed 2026-08-10 (`6266f3d`): a failed session says why.** Every transition to `failed` records an error event carrying what acpc observed, one actionable next step, and — for a turn that ran under a daemon — the log tail that turn produced. `log` renders it, `wait` appends it to its stderr summary, and `answer.md` falls back to it when the turn produced no prose. The measured M6 case that motivated the slice (SIGKILL the adapter mid-turn: `failed · exit 1`, empty `wait --quiet`, no stderr anywhere agent-visible) now explains itself.

The slice arrived from its builder incomplete, with the error emission switched off behind `if False and failure is not None:` — the whole deliverable, disabled mid-debug. Finishing it turned up a second defect the builder had introduced: `_stop_reason_of` was changed to raise the adapter's exception instead of returning `"error"`, which surfaced the cause but discarded the `TurnOutcome`, so prose the adapter had already streamed was thrown away and `answer.md` received the diagnosis instead. That contradicts the shipped SPEC line promising the partial answer. The cause now travels on the outcome, so a failed turn keeps both.

**The review earned its place three times over, and the verdict was do not ship.** Its critical finding was mine, not the builder's: putting the turn error into the daemon's reply payload made the client *raise* rather than mirror the finished session, so a blocking daemon-routed `run` printed no answer, no summary line, and under `--json` no envelope at all — a worse regression than the problem the slice set out to fix. Nothing in the suite covered it, because `conftest.py` forces every test onto the direct path unless it asks for `live_daemon`, and every `live_daemon` test used `dispatch_background`; the foreground daemon client was exercised by nothing. There is now a test on that path, confirmed red against the defect.

Two more real findings, both fixed. The log tail was read from the shared per-target log with no session filter, so a failure quoted whatever an *earlier* session had written — the reviewer caught one session reporting a previous session's traceback as its own cause, and caught my new test encoding that bug as the contract. The tail is now scoped to the bytes the turn itself appended, and the direct path, which writes to no log at all, no longer points at one. Separately, permission denials were getting a fabricated "adapter failure" event whose "inspect the daemon log" remedy contradicted the correct policy hint printed two segments earlier; denials record no such event now.

Renamed the new transcript field `adapter_stderr` → `adapter_log_tail` before it could set: the file is the *daemon* log, and it was reporting acpc's own line `acpc daemon mock~...: the daemon was stopped` as the adapter's last words. Same reasoning as the S1 honesty bullet — the transcript is a public versioned format, so the honest name is cheap now and expensive later. Gates: 719 tests (run twice for order-dependence), ruff, pyright clean; six mutation checks died, including the two the reviewer pointed out I had not made.

**Incident record, corrected 2026-08-10 — there was no dispatch failure.** During Wave 2 six builder dispatches were cancelled across three rounds, and I diagnosed it in turn as an external `pgrep` sweep, a self-cancellation hazard, and a flaky dispatch channel. All three were wrong. Every cancellation was the supervisor running `acpc stop` deliberately, pulling dispatches out of a user-announced network-outage window; the near-simultaneous pairs were `acpc stop <a>; acpc stop <b>` back to back. The dispatch channel was healthy throughout and should not be routed around on that basis. What survives is that the two hazards I found while chasing a cause are real on their own merits and now sit in `docs/plans/0.6/backlog.md` as items 8 and 9 (a callee inherits the live `ACPC_HOME`, so `acpc stop <own-session>` is reachable; `live_daemon` sweeps daemons in an ambient root) — recorded explicitly as found during a false alarm, not as the cause of these events. Process fix: check the mailbox before any recovery action, not after forming a theory.

**S3a landed 2026-08-10: replay is consumed silently, and a cold resume prefers `session/resume`.** ACP requires an agent to replay the whole conversation during `session/load`, and acpc handled that replay two different ways. On the daemon path `mux.bind` ran *after* the load and the multiplexer drops updates for unbound sessions, so replay was discarded — the right outcome reached by accident. On the direct-spawn path the client is attached at spawn, *before* the load, so replayed agent messages flowed into `answer.md` and the transcript: a cold `continue` there prepended the entire previous conversation to the one file a caller reads for the answer. Both routes now go through an explicit replay guard on `AcpcClient`, so silence is a promise rather than a side effect, and the collected user messages are kept in a sink for the verification half to consume. A cold resume now prefers `session/resume` where the adapter advertises it, falling back to `session/load`; observable behavior is identical, and it is what keeps `continue` working when ACP v2 removes `session/load`.

The review was worth more than the implementation. It proved the guard airtight rather than arguing it: traced the ACP library's dispatch to show that one `asyncio.sleep(0)` really does reschedule the caller behind every already-queued notification task, then built a stress adapter replaying 400 chunks across many socket reads and measured zero leakage over ten runs, against 400 leaked chunks with the guard neutralised. It also found the one real weakness — `test_cold_load_resume_reapplies_model_and_effort` did not pin what it claimed. It exists because codex-acp#343 resets model and effort during `session/load` and acpc survives only by re-applying them *afterwards*; but the mock never modelled the reset, so hoisting `apply_call_options` above the restore kept the suite green while silently breaking cold resume against the real adapter. The mock now clears model and effort on load, faithful to the vendor bug, and the mutation confirms the test fails on the wrong ordering.

Also from review: the capability error now names both routes ("an adapter that can restore a session — ACP session/resume or session/load"), since accepting either made the old loadSession-only wording incomplete. Worth knowing for later: `session/resume` is registered as unstable in agent-client-protocol 0.11.1, so no adapter built on that library advertises it yet — the new branch is correct but dormant in the field.

**Wave 1 complete: S1 and S2 landed 2026-08-10.** S2 gives `[modes]` its third fact, `escalates`: whether an in-vendor auto-approver can raise a mode's effective ceiling with no request reaching acpc. It is optional, defaults to false, and is deliberately informational — selection still reads `grants` and `delegates` and nothing else, which the review verified by proving `permissions.py` and `tests/test_permissions.py` are byte-identical to the previous commit and that none of `select_mode`'s three call sites touch the new field. What it records is that `grants` for such a mode is a measurement rather than a bound. Two measured values ship, both from the probe spike: codex `read-only` (its in-vendor reviewer approves writes the client never sees) and claude `auto` (its classifier approves silently, with no marker at all). It surfaces in the `agents <name>` modes view and in `run --dry-run`, text and JSON alike.

Review returned ship with one finding worth the whole exercise: a **surviving mutation**. Making the dry-run escalates marker unconditional passed the entire suite, because only the positive case was pinned on the text view — so every non-escalating mode would have falsely claimed in-vendor escalation on the one surface SPEC promises will say so, and nothing would have gone red. Fixed by pinning the false case too, then confirmed the mutation now dies. A correction also came out of it: `escalates` *does* reach `meta.json` through the resolution payload, contrary to the brief I wrote. It is safe — nothing reads mode facts back out of stored state for display, and both views that render it resolve live from the registry — but the accurate statement is that it stays out of the `adapter` block and the daemon payload, not out of `meta.json`.

**0.6 chain running, S1 landed 2026-08-10.** Wave 1 was S1 ∥ S2 in separate worktrees, builders dispatched through the installed `acpc` to the `builder` variant, reviews by fresh Opus subagents. S1 is the help-truthfulness slice: all ten findings from the `--help` audit closed, plus S1b, a full rewrite of `docs/manual-test-plan.md` — the old one was never executable (it isolated state with `ACPC_STATE_DIR`/`ACPC_CONFIG_DIR`/`ACPC_USER_AGENTS_DIR`, none of which the code reads, and drove commands that do not exist: `acpc prompt`, `acpc sessions`, `--last`, `--no-daemon`). Three of the ten findings turned out to move the contract rather than just the text, so SPEC moved with them in the same commit: the end-of-run summary now carries `continue: acpc continue <id>`, `daemon status` reports the acpc version the daemon runs, and `run --permissions` stops advertising the deprecated `write`/`prompt` aliases as first-class choices. Two more SPEC sentences rode along — the terminal-support promise softened to a conditional (the last forward promise in the shipped spec), and an honesty bullet in `log` recording that the transcript holds what the adapter *reports*, which on codex omits sandbox-denied commands. The adapter's own version was deliberately left out of `daemon status`: it needs `InitializeResponse.agent_info`, which acpc still discards, and that is S5b's provenance work.

Review found three blocking text defects, all fixed before the commit. The one worth remembering: the rewritten test plan claimed that an `ACPC_HOME` spelling containing `..` "hashes to its own target". It does not — the target key digests entry, vendor home, declared env and policy, never `ACPC_HOME`; what actually diverged in the old 0.4 bug was the *socket path*. The claim came from an inference in the 0.5 manual-run report, and copying it forward is exactly the failure the rewrite existed to end. Also caught: the plan described `escalates` in the `agents` view a slice before it exists, and `continue`'s help called `--permissions` "the one `run` flag" on a page that lists six other `run` flags directly beneath it (now "the one `run` *resolution* flag", in help and SPEC alike).

**Open, found during S1 review, not yet scheduled:** `render.py` slices `finished[:5]` from a list sorted by `created_at` descending, so bare `status` really shows the five most recently *started* finished sessions, not the five most recent. A long `--bg` run that finished last can be cut while a shorter, later-started one survives. SPEC says "the 5 most recent finished", so the code is the outlier. Predates 0.6; deliberately not folded into a help slice.

**0.6 prepared 2026-08-10, awaiting Damian's go to start the chain.** Everything pre-slicing is done: the `--help` audit ran against the live CLI (ten findings, all text, recorded in `docs/plans/0.6/backlog.md` item 2), an Opus spike proved `acpc probe` viable — verdict YES WITH CHANGES, report + working reference script in `docs/plans/0.6/spike-probe/` — and the two sandbox residues closed by measurement (`networkAccess`/`writableRoots` hardcodes do reach agent sessions; no managed proxy). The spike found two drifts in the shipped claude `[modes]`: `auto` is really `grants=all` with no delegation (its in-vendor classifier approves silently) and `plan`'s honest ceiling is `edit`; both corrected on `main` (`663bc71`, with the codex.toml comment rewritten — read-only is the least predictable mode, not the safe one — and SPEC's example output updated; 696 tests green). It also proved codex hides sandbox-denied commands from ACP entirely (client saw 3 tool calls, codex's rollout recorded 8), so `acpc log` under-reports a codex callee's attempts — new backlog item 7 and the strongest second report for the deferred upstream issue. The contract changes are written up readably in `docs/plans/0.6/spec-delta.md` (all decisions taken) and the orchestrator plan in `docs/plans/0.6/slices.md`: S1 help truthfulness, S2 `escalates` mode fact, S3 always-on resume verification, S4 failed-sessions-explain-themselves, S5 probe. Full scope per Damian.

**Decisions, 2026-08-10 (0.6 pre-slicing, Damian):** resume verification is always-on, no `--verify` flag — the id+cwd check on every cold resume, the replay-subsequence check whenever `session/load` replays anyway. `[modes]` grows a third fact `escalates` (informational only; selection still reads `grants`/`delegates`). A location dimension for `grants` (inside vs outside cwd — the boundary that actually separated adjacent modes in every measurement) is deferred; probe records it in output so the data accumulates. SPEC gets the one-sentence honesty fix: the transcript records what the adapter reports, and codex omits sandbox-denied commands. 0.6 scope is full. The claude table fix did not wait for the probe command — measured values shipped immediately.

**0.5 LANDED 2026-08-10 (Damian's go).** `main` fast-forwarded to `1fd5366`, docs and bump commits through `a2d1489`, tagged `v0.5.0`, `uv tool install --force` → `acpc --version` 0.5.0. Install gate passed in full: pytest 696 on the merged tree, a 33-check manual run (report local-only at `docs/plans/0.5/manual-test-run-2026-08-10.md`; four findings routed to the 0.6 backlog), E4 confirmed by Damian on a real TTY. Variants migrated off the deprecated alias: builder/reviewer/planner/builder-deepseek `write`→`execute`; explorer `read`→`edit` because no codex mode grants at most read; `general` pinned `execute` so a bare non-TTY dispatch keeps working (the `read` default resolves no codex mode). Bare `codex`/`claude` stay unpinned — a raw adapter call names its policy. Sanity dispatch on live `general` green. Nothing pushed — local-only as always. Eight slices replaced the old permission vocabulary with one ordered ceiling (`none < read < edit < execute < all`) plus off-scale `ask`; deprecated `write`/`prompt` aliases warn once. Adapter `[modes]` tables now carry measured `grants` and `delegates`, policy selection always sends `session/set_mode`, and the selected mode is persisted with the policy. Runtime mode switches resolve through the same ceiling, filesystem and terminal callbacks use it, nested calls inherit a clamped ceiling, and that resolution joins the daemon target key. Denials are always visible in the summary and `--json`, while `continue --permissions` can reselect against the adapter's current modes. The final target-key fix keys a rotated daemon from the persisted resolution. 0.6 is planned in `docs/plans/0.6/backlog.md`; two of its research questions were closed 2026-08-10 with reports in `docs/research/` (codex sandbox root cause: seccomp `SYS_bind` denial plus codex-acp hardcoding `networkAccess: false`; `session/load` semantics and the shape of a resume verifier). The old 0.3/0.4 records below remain historical.

**Decisions, 2026-08-09:** `ask` maps to a `read` ceiling for mode selection. On codex that is a usage error because no codex mode both grants at most `read` and delegates, so `ask` there never asked anything. An undeclared mode is admitted only under `all`, at dispatch and at runtime alike. `ACPC_PARENT_SESSION` was dropped because one warm daemon serves many sessions and a per-session environment value would be correct only for the first one. Terminal inheritance is deferred: the shipped callback gate covers terminal creation at `execute`; the decision map arrives with terminal support. `--json` reports `denied` as an array of self-describing records, rather than a map whose keys would mix permission categories with `switch_mode:<target>` bucket ids.

**0.4 LANDED 2026-08-07 (Damian's go).** `main` fast-forwarded to the sixteen-slice tip, version bumped (`a5b87f3`) and tagged `v0.4.0`, `uv tool install --force` → `acpc --version` 0.4.0, all daemons stopped, sanity dispatch green. Wave-5 worktrees, the `wave5/*` branches and `feat/0.4` deleted (patch-equivalent commits verified in `main` first); survey/test sessions pruned, the twelve slice-implementation transcripts kept. Nothing pushed — local-only as always.

**One post-landing find, caught by the sanity dispatch:** claude CLI 2.1.224 offers no `effort` config option for Haiku 4.5 — after the model set the advertised options collapse to `mode/model/agent` (raw ACP probe; sonnet and opus keep `effort`, opus grew a `fast` toggle), so acpc's effort write failed and `acpc run claude --model fast` errored out. There is no record the fast preset ever ran green on claude (tier-2 live tests were codex-only), so this was vendor drift or latent from day one. Fixed at the gate — see *Next*. Two follow-up commits also rode the gate: uppercase table header labels (SPEC convention + all views + smoke) and the README purpose-table guidance.

**A second post-landing find, from Damian's manual test:** `--permissions prompt` on a real TTY never asked — every out-of-policy request came back denied. `_tty_permission_prompt` opened `/dev/tty` once in `"r+"`, and Python rejects that handle as not seekable with an `io.UnsupportedOperation` — an `OSError`, so the function's own `except OSError: return False` read the failure as a refusal. The prompt was therefore broken on *every* terminal, not just his. It shipped because E4 was the one live check marked "human present" and was skipped for want of a human. Fixed by opening the terminal once per direction, and the reproduction technique became the regression test: `pty.fork` gives a child process a real controlling terminal, so the four answers (`y`/`yes`/`n`/empty) are now asserted in pytest and E4's mechanism no longer depends on anyone being at the keyboard.

Waves 4 and 5 added eight more slices after the first acceptance run (S9–S16), so the bar was rerun from scratch, twice back to back: **591 pytest, ruff check + format, pyright 0 errors, shellcheck, `shfmt` steady at its pre-existing 69-line diff, smoke 578/578**, zero leaked daemons or adapters after each round. Every touched view was eyeballed live against real adapters, including the condensed `log` on a prose-heavy Polish session and the bundled-skill views.

The surface 0.4 adds: `log --follow` (a bounded stream replacing the `--wait-new` + cursor loop, with three endings — session end 0, timeout 124, output budget 4); `steer <id> <instruction>` (cancel-and-redirect as one verb, pinned preamble stored verbatim in `prompt.md`); an early `-- session <id> | dir <path>` line on blocking dispatch so the id is usable mid-run; `status` idle age plus a resolved-model column; a `daemon stop` guard for targets with active sessions (`--force` bypasses); a stderr note when `--since` runs past the transcript's end; duration suffixes on every `--timeout`; and a root `--help` regrouped by the caller's decision rather than by command name. Waves 4 and 5 then added: a `daemon status` idle column; blank-line separation between an answer's messages; hints for the `docker`/`systemctl` daemon spellings; a condensed `log` view that marks events continuing across a message boundary; an optional `description` on every entry, shown in `agents`; the gemini adapter retired; column headers with computed widths on every table view; and `acpc skills`, which serves the bundled `provider-bringup` skill so the recipe costs context only when invoked.

Acceptance: full bar twice back-to-back, both green (535 pytest, ruff check + format, pyright 0 errors, shellcheck, smoke 495/495), zero leaked processes after each. Live tier 1 (Luna over OpenRouter) covered all three follow endings with exact cursor resume, early-line timing (t+1s versus t+11s for the summary), and steer end to end. Live tier 2 (real codex) covered steer — the cancel landed in about a second — and one follow smoke. Every new guard was mutation-checked red before landing.

The plan and slice contract are local-only under `docs/plans/0.4/`.

## Done

- **0.4 (2026-08-06, Fable orchestrating, Luna implementing):** eight slices on `feat/0.4`, one commit each, SPEC edit and implementation and tests together in every commit.
  - `62e7789` **S1 `log --follow`** — the largest slice, implemented by the orchestrator. The tail replay is a *start point, not a filter* (a review fix: `--tail 0` originally replayed the whole transcript), and `--max-output` budgets the whole stream rather than each page. New exit code 4 for budget exhaustion, with a footer naming the exact resume cursor.
  - `7eaa060` **S2 early session line** — `format_session_line` and `format_summary` share one segment builder, so the early line and the end summary cannot drift.
  - `46e5203` **S3 `daemon stop` guard** — refuses a target holding `running` or `starting` sessions; `--force` keeps the old behavior. Review fix: the guard duplicated the state vocabulary instead of using `meta.is_active`.
  - `35ed8fe` **S4 `status` idle age + resolved model** — needed a new read primitive, `transcript.last_event_time()`, because `Transcript.__init__` truncates a torn trailing line and `status` must stay read-only; a byte-identity test pins that.
  - `5083cae` **S5 `steer`** — composed from the existing cancel and continue paths. The race branch (turn finishes before the cancel lands) degrades to a plain follow-up with a stderr note, tested by stubbing the `cancel_turn` IPC boundary since timing-based tests would flake.
  - `4742930` **S6 `--since` beyond-max note** — review fix: the max cursor was computed on every `log` call, a third full transcript parse; now lazy.
  - `82ccd17` **S7 duration suffixes + the help sweep** — one shared Click `ParamType` for all five `--timeout` options, global `show_default`, and a sweep test that walks the Click tree and fails on any option without help text. Found and fixed a real bug: `acpc agents -h` did not work.
  - `1ae69b6` **S8 cheat sheet** — root `--help` regrouped by the caller's decision, 64 lines.
  - **S4 rider (Damian-approved, landed after acceptance)** — a resolved-model column between entry and state in the `status` text view, the same field in both `--json` shapes. It proved its own case immediately: while live-testing I ran `explorer` believing it was real codex, and the resolution shows it inherits `gpt-5.6-luna` and the OpenRouter home from `general` through `extends`. The entry name said nothing.
  - Also fixed: a latent smoke race where the `--wait-new` long-poll reused the shared ~64s mock session; on a loaded machine the section reached it at t+90s, after that session was already done. It now dispatches its own victim.
  - **Wave 4 (S9–S12, three of them dispatched in parallel on separate worktrees):** `eda10e2` the resolved-model column, `a9b6a8e` **S10** `daemon status` idle age (the 0.3 backlog item — uptime cannot say how close a daemon is to being reaped), `a9ce3f1` **S11** blank-line separation between an answer's messages at a detected boundary, `36420b6` **S12** hints for the `docker`/`systemctl` daemon spellings. `af01337` defines the *message boundary* once in SPEC, and both S11 and S13 reference that one definition rather than restating it.
  - **Wave 5 (S13–S15):** `aaffb5c` **S13** condensed `log` view (continuation markers, coverage range in the footer), `54c75f3`+`8b440a6`+`65c2d65` **S14** an optional entry `description` — respecced mid-flight from a hard 80-char parse error to no limit at all, with truncation moved into the list view (`405fa57`), so context protection lives where the context is spent; `e7ab440` **S15** column headers and computed widths, after a live roster sheared on a 26-character model id.
  - **Review fix on top of S15** (`4a1c9dc`): S15 pinned two conventions in SPEC but implemented them in four views. `agents --models` (no name) still built its preset and variant rows with hardcoded 10/24-wide f-strings and no header, and `agents <name> --commands` padded names to 18 against real catalogs carrying 32-character names. Both fixed, SPEC's examples regenerated from the actual renderer, and smoke — which had no header coverage at all — now asserts each header by its column labels rather than by spacing.
  - **S16 `acpc skills`** (`d090f30` + `2b2b791` + `7d75504`) — a list view and a body view over `data/skills/*/SKILL.md`, bundled-only, no YAML dependency (frontmatter is hand-parsed, including `>-`), directory name wins over frontmatter `name`, body verbatim on stdout with `-- skill <name> | dir <path>` on stderr so a caller finds `references/` without a flag. Brief authored by Damian outside the slice contract and embedded verbatim in the dispatch. Review fixes: the skills Click group was a verbatim copy of the agents group's fifteen-line `resolve_command` (now one shared `_NamedViewGroup`; breaking it turns 21 tests red across both), a frontmatter `name` was parsed and never read, and the list `--json` emitted a bare array where every other list view emits an object under a named key.
  - **The daemon runs the client code**, so a live test of a client-side change can fail against correct code: S11's separator did nothing until `acpc daemon stop`, because the running daemon had been started before the cherry-pick and version-skew self-heal keys only on the version string. That is why `daemon stop` is item 4 of the landing checklist.

**0.3 — landed as `v0.3.0`, the globally installed tool.** Its full live-test report is local-only at `docs/plans/stage3/live-test-report.md`.

Stage 3 was complete through section 4 when the branch went to the gate. Acceptance review, full green bar (**432 tests**, ruff + format + pyright + shellcheck clean, `./smoke.sh` 417/417), and live testing against OpenRouter-backed and real codex found and fixed **four product defects** — transcript chunk fragmentation (`c46b41f`), variant inheritance dropping adapter contract lists incl. the bypass-mode guard (`dc729de`), a dead adapter poisoning its daemon target (`487a2fe`), and meta.json storing the pre-TTY-resolution permission policy (`b799dc4`). Guessed codex vendor facts were verified live and corrected (`1057164`), the SPEC catalog-cap discrepancy settled (`5dc157c`), README rewritten for the 0.3 surface (`ea5e54b`) and the standing live-test plan committed (`6e629ea`). Zero leaked processes after every run. Post-report, one more defect from Damian's manual testing was fixed at the gate (`62f5c8e`, the new branch tip): an answer without a trailing newline glued the stderr `--` summary to its last line in a merged blob — the CLI now leads the next stderr metadata line with a newline (on stderr only, stdout stays byte-identical to `answer.md`), across run/continue/wait summaries, detach notices and log footers; SPEC's output contract states the rule.

**A cold-start UX test round (2026-08-06, uninstructed Sonnet, --help-only, real adapters) landed five more fixes at the gate** — see the Stage 3 UX round entry under *Done*.

**The Damian-approved convention-friction package is landed (2026-08-06)** — see the convention package entry under *Done*. New tip: `5ee3797`.

- **Stage 3 (2026-08-06, Fable):**
  - **Section 1 — acceptance review:** whole tree read against SPEC. Frozen-file check: all seven sanctioned Stage 2 harness edits verified as plumbing, none changes an assertion or SPEC behavior. The catalog-cap discrepancy settled the other way from the prose: **modes always print in full** (`5dc157c`) — adapter detail is the only place legal `--mode` values appear, so capping them would hide the contract; models and commands keep first-3-plus-count. SPEC prose narrowed, `cli.py` aligned, test extended to assert all five mock modes.
  - **Section 2 — green bar:** 432 pytest, ruff + format + pyright + shellcheck clean, three consecutive smoke runs 417/417, zero leaked daemons (checked via read-only `/proc` cmdline scans, never `pgrep -f`).
  - **Section 3 — live tests** (tier 1 OpenRouter-backed codex, tier 2 real codex; E4 TTY prompt skipped, operator away; claude/gemini excluded by operator decision, their TOMLs keep `TODO(stage3)`). Four product defects found, each with a regression test that was mutation-checked red:
    1. **Transcript chunk fragmentation** (`c46b41f`): real codex streams word-sized chunks — a 6 s turn produced 631 one-word `msg` events and `log --tail 20` showed 20 fragments. The mock emits whole messages, so the suite never saw it. Fixed with write-side coalescing in `client.py` (gap 1 s / age 2 s / size 4096 / boundary / turn-end flushes); SPEC gained the "an event is a readable unit, not a wire chunk" bullet in the same change.
    2. **Variant inheritance dropped adapter contract lists** (`dc729de`): `extends` passes parent fields as tuples but `registry._to_resolved` accepted only lists, so variants silently lost `efforts`, `bypass_modes` and `env_passthrough` — skipping effort validation *and* the bypass-mode permission guard (security-relevant). Found because a bad `--effort` still passed after the TOML fix.
    3. **Dead adapter poisoned its daemon target** (`487a2fe`): after `kill -9` on the adapter, every turn on that target failed "Connection closed" until `daemon stop` — `AdapterHost.ensure` returned the stored connection without a liveness check. Now the host detects the dead process, respawns under the start lock, and a failed turn resets a dead host.
    4. **Stored permission policy pre-dated TTY resolution** (`b799dc4`): meta.json got `null` when the policy was defaulted, violating "meta.json stores everything `--dry-run` shows" — a `continue` of a TTY-default prompt session silently ran `read`. The resolved policy is now folded into the stored resolution; `continue`'s rejection messages split by cause to mirror `run`'s.
  - **Vendor facts verified live and corrected** (`1057164`): codex modes are `read-only`/`agent`/`agent-full-access`, efforts `low`/`medium`/`high`/`xhigh`, bypass mode `agent-full-access`; `TODO(stage3)` markers dropped from `codex.toml`. Recorded caveats: default `agent` mode auto-allows workspace edits *without emitting permission requests*, so `--permissions` below `all` only bites in `read-only` mode; keyring auth works without DBus passthrough; `codex login status` is not a credential check; a codex callee's shell re-sources the operator's profile, so ambient secrets are visible downstream even though acpc's constructed adapter env was verified clean at the `/proc` level (11 vars, exactly the declared set).
  - **Section 4 — docs:** README rewritten for the 0.3 surface (`ea5e54b`); the 0.2 `live-test-home.md` (which referenced a nonexistent `tests/test_live.py`) replaced by the standing `docs/live-test-plan.md` with measured environment facts (`6e629ea`). Full live-test report with quoted output stays local-only under `docs/plans/stage3/` (gitignored).
  - The Stage 2 daemon-leak mystery did not recur across all Stage 3 runs; per the standing decision it was not re-litigated from code. The S11 done-callback hardening means any recurrence now leaves a stop reason in the per-target log.

- **Stage 3 UX round (2026-08-06):** a cold-start UX test (fresh Sonnet, no instructions beyond --help, real adapters) surfaced defects fixed before the gate:
  - **claude failed 100% with a bare "Internal error"** (`212eb86`): acpc hardcoded the effort config id `reasoning_effort`; codex accepts it, claude-agent-acp rejects it (its id is `effort`), and the JSON-RPC `data` member carrying the real diagnosis was dropped at every layer. The config id is now an adapter fact in the entry TOML (`effort_config_id`, inherited, stored for continue); claude.toml carries live-verified facts (config id + effort values, TODO(stage3) dropped); one `describe_error` appends JSON-RPC data+code everywhere; rejected options are named; daemon-path failures point at the per-target adapter log and say when it is empty. Live: claude runs green.
  - **Default cwd reached session/new as literal "."** (`95f3c6e`): resolved by the adapter's host process (the daemon's directory, not the caller's) and rejected outright by claude. The default now resolves to the caller's absolute directory at the CLI; meta.json stores it, continue reuses it.
  - **`log --wait-new` "hang"** (`951e0fe`): forensics on the tester's transcript showed no hang — both calls exited 124 exactly on their own timeout, but with zero bytes of output. The timeout exit now prints the footer (the S11 ruling's own termination signal), rendered from meta re-read after the wait (it previously reported the pre-wait state).
  - **`agents --check` said ok while runs failed** (`4314598`): the probe stopped before the option configuration a run performs next. It now applies resolved mode/model/effort; a rejected config fails the check. Still promptless — model access surfaces at run time; SPEC row says exactly what the probe covers.
  - **Non-defects, pinned anyway:** `daemon status` with no daemons already exits 0 — the reported exit 1 was `ps -p` on dead pids at the end of the tester's compound shell line (`fe85b88` pins it). The `stop`/`rm --help` dead end was already fixed by the cheat-sheet one-liners (`55478a7`).
  - Harness edit flagged: the mock now answers an unknown config id with claude's exact -32603 error shape.
  - UX positives from the report: root --help "unusually good"; run/--bg/wait/status/continue happy path exactly as documented; concurrency visible in status; continue kept session memory.

- **Stage 2 wave 1 (2026-08-05):**
  - **S02 — session store** (`11f6151`, Opus, tier max): `src/acpc/sessions.py` + 81 tests. Session dirs, `meta.json` under a per-session file lock, pinned id alphabet with collision re-roll via `mkdir` as the claim, turn rotation, name aliases with rebind/hard-error semantics, rm/prune primitives. Orphan detection persists on read and writes the placeholder `answer.md`; the 30 s grace covers only the window before a pid is recorded. Mutation-checked: disabling liveness verification (12 tests red), making the lock a no-op (1), gating orphan detection behind the grace (10), letting rotation clobber an earlier turn (1 — that guard was untested until a test was added to reach it).
  - **S01 — config + registry** (`35a2fab`, Luna, 2 rounds): strict `config.toml` loader, `parse_duration` + `retention_seconds`/`daemon_ttl_seconds`, registry with nearest-wins inheritance, cycle/missing-base diagnostics, presets, effort validation, install status/executor, and the three shipped adapter TOMLs. Vendor facts copied verbatim from the donor; presets match SPEC's `agents --models` examples exactly; gemini ships presetless; `TODO(stage3)` on every guessed value.
  - **S03 — transcript** (`b26be12`, Luna, 2 rounds): `Transcript` with `append`/`read`, versioned header, global index, torn-tail tolerance and repair, `since`/`tail` selection with `next_cursor`.
  - **Review rounds:** both Luna slices were sent back once, for the same two problems. (1) Speculative API surface — S01 shipped 8 unused aliases/entry points, S03 shipped 9 names for 4 operations; the ground rules forbid this and both were cut to one name per operation. (2) A real defect each: S01 typed provenance as `Mapping[str, Path]` and used a fake `Path("<call>")` to mean "came from a flag" (replaced with `FieldSource(kind, path)`, which is what `--dry-run` and `agents <name>` actually need); S03's `append` re-read and re-parsed the whole transcript per event (O(N²) on the streaming path — restructured to scan once at open and track the index). Both fixed in round 2; no escalation to `--effort max` was needed.
  - One reviewer fix applied directly rather than spending a third round: S01's duration error said "must be greater than zero" for any malformed value; it now names the actual value and the accepted syntax.

- **Stage 2 wave 2 + S06 (2026-08-05):**
  - **S04 — ACP client** and **S05 — output/render** landed (both Luna, 2 rounds each). S04's round-2 fix was a vacuous test: `assert "thought" not in client.answer` could never fail because the frozen mock never emits `AgentThoughtChunk`; the client is now driven with a real thought chunk instead (2 tests).
  - **S06 — runner + `run` verb** (Opus, tier max): `runner.py`, `cli.py` (`run` only), `daemon_client.py` and `cache.py` as the sanctioned stubs, plus `tests/test_runner.py` + `tests/test_cli_run.py` (65 tests). Full sync path against the mock: resolve → session create → spawn → client → finalize; exit codes 0/1/2/124/130/143; `--timeout` cancels into state `timeout`; SIGINT/SIGTERM go through ACP `session/cancel` with the bounded ack wait; the direct-child fallback note rides the single `--` summary line. Mutation-checked 8/8 caught (timeout exit code, SIGTERM state, answer finalization, bypass guard, non-TTY permission default, `set_session_mode`, route note, prompt-source count).
  - S06 found a defect in already-landed S01: with no `--model`, the model resolved to `None` because the `standard` preset was not treated as the adapter default. The whole suite passed before *and* after, which is what proved nothing covered it. Fixed in place with 4 tests.
  - `exit_code_for` had no case for `terminated` (SIGTERM on the direct path), so it returned 1 instead of 143. Caught by a new test, fixed.

- **Stage 2 S07 — daemon (2026-08-05, Opus, tier max):** `daemon.py` (new), `daemon_client.py` (sanctioned takeover of the S06 stub), `runner.py` (daemon routing, `--bg`, `wait`), `cli.py` (`--bg`, `wait`, `daemon status|stop`), `tests/test_daemon.py` + `tests/test_daemon_client.py` (22 tests), `tests/conftest.py` (new).
  - **One adapter process per target, multiplexed.** ACP adapters host many sessions on one connection, so a `_MultiplexClient` demuxes callbacks back to per-session `AcpcClient`s by ACP session id. That is what makes "warm" mean anything, and it is what `continue` needs: a turn on a session the daemon still holds is prompted directly, and `session/load` is reserved for the cold path.
  - Verified end to end that a warm second turn produces SPEC's exact continuation text, which is what the S09 smoke section asserts.
  - `DaemonConnection` gained separate `start_turn`/`await_turn`: `--bg` starts and walks away, and a SIGTERM'd client stops awaiting without touching the turn. The S06 stub's single `run_turn` could not express either.
  - **Three real bugs found by their own tests**, all concurrency: (1) a cancel sent down the awaiting connection deadlocked behind the reply it was meant to prevent, so SIGINT waited out the whole turn — cancels now get their own connection; (2) two turns arriving on a cold target both spawned an adapter, the loser orphaned with a session already bound to it — `AdapterHost.ensure` is now locked; (3) the frozen `bind()` unlinks whatever is at the socket path, so a later daemon silently steals the endpoint and the displaced one lives on unreachable, holding an adapter and answering to nobody — a daemon now checks socket *identity* (device, inode), not existence, and retires when it loses it. That last one also retires the daemons an acceptance run leaves behind when it deletes its throwaway state root.
  - `tests/conftest.py` defaults every test to the direct path; daemon tests opt in via `live_daemon`, which stops what they started. Without it a stray `run` leaves a 30-minute-TTL process behind. Verified: three consecutive full runs, zero leaked daemons, and zero after smoke.
  - Mutation-checked 10/10 caught (warm-session reload, stop-leaves-active, TTL, queued flag, broadcast demux, version skew, adapter respawn, adapter start lock, endpoint ownership, cancel routing). Two further mutations on `daemon_client`'s start lock are equivalent in a single process — the cross-process race is what smoke's six parallel `--bg` dispatches cover.
  - A call with `--permissions prompt` stays on the direct path: the daemon has no terminal to ask on, and SPEC already says that policy needs one. The reason rides the same visible `direct child (…)` note as the sandbox fallback.

- **Stage 2 S09 — `continue` (2026-08-05, `6849e41`, Luna, 2 rounds):** `cli.py` (the `continue` verb), `runner.py` (the continue path), `daemon.py` (capability guard), `tests/test_cli_continue.py` (13 tests), `tests/no_load_session_agent.py` (new). Turn rotation at the start of the turn, the stored resolution rather than a re-resolved entry, `run`-only flags rejected with SPEC's own wording, continuous cursor space across turns, and `-o`/`--bg`/`--timeout`/`--max-output`/`--quiet`/`--json` reusing `run`'s machinery.
  - The warm-vs-cold contract was written into the slice prompt rather than left to be rediscovered, and both branches are now covered by tests that say which one they are: `test_a_warm_continue_keeps_the_adapter_history` (needs `live_daemon`) and `test_continue_cold_resume_does_not_replay_adapter_history`.
  - **Round 2, finding 1:** the slice had added a 15-field `entry_definition` block to `runner.resolution_payload` — which is the `--dry-run` view, dumped verbatim by `--dry-run --json`. A persistence need had changed a user-facing output that SPEC does not describe, and only two of those fields (`home_env`, `bypass_modes`) are read on the continue path at all; `command` and `env` were stored twice. Split into `resolution_payload` (the printed view, restored) and `session_resolution` (the persisted shape, one extra `adapter` key). `run`'s `create_session` call was the single authorized touch outside the slice's lane.
  - **Round 2, finding 2:** the `loadSession` capability check landed in `runner._drive_turn`, the *direct* path, while `continue` normally routes through the daemon — whose cold branch called `session/load` unchecked, and whose `AdapterHost` threw the initialize result away. Scope was widened to `daemon.py` (my own S07 code) to keep the capabilities and raise the same error, through one shared `require_load_session_capability`, so the two paths cannot drift in wording. Untested on both paths before this; now covered by a test-only agent that subclasses the frozen mock and overrides nothing but the advertised capability.
  - Mutation-checked 5/5 in round 1 (stored resolution, rotation, `--permissions` rejection, running-session rejection, transcript cursor reset) and 3/3 in round 2 (re-injected `entry_definition`, dropped `home_env`, removed daemon capability check).

- **Stage 2 S10 — `agents`, advertised cache, `install` (2026-08-05, `e3a246e` + `985928d` + `a7f3363`, Luna, 2 rounds + 1 reviewer fix):** `cache.py` (took over the S06 stub), `cli.py` (`agents`, `agents init`, `install`), `tests/test_cache.py` + `tests/test_cli_agents.py` (27 tests). Adapter-keyed cache so variants inherit their parent's catalogs, `commands.md` for full descriptions, live probe on a cache miss, `--models`/`--commands`/`--check`, variant rows showing only their delta, and `--json` on both verbs.
  - **The slice found a real integration bug on its own:** a warm daemon turn never issues `session/new`, so the ACP client captures nothing and the cache was being overwritten with empty catalogs on every turn after the first. Fixed by merging each empty incoming catalog against what is already stored.
  - **Round 2:** that fix preserved the data but still re-stamped `cached_at` on every call, which made the cache-age footer decorative rather than readable — SPEC has the footer precisely so a reader can judge staleness. Reproduced against the round-1 commit with a back-dated cache: `-- cached 9d ago`, then one turn that learned nothing and left the catalogs byte-identical, then `-- cached now`. On a busy target it would have read "cached now" forever. Now an unchanged merge leaves both the file and the timestamp alone. Round 2 also added tests for four DoD items that neither the slice nor smoke covered (`~`-abbreviated home, the first-3-plus-count catalog cap, variant→parent delegation, adapter-keyed inheritance) and split five two-behavior tests.
  - **Reviewer fix applied directly rather than spending a third round** (`a7f3363`): `refresh_advertised` and `cache_age` had grown a `now: float | Callable | None` parameter that dispatched on the argument's type, so the same keyword meant a timestamp in one function and a clock in the other. Four modules had already settled this — `clock: Clock | None` through one `_resolve_clock` — so it now matches them.
  - Accepted a **modes/models asymmetry that reads like a contradiction in SPEC**: the prose says advertised lists are capped at "first 3 + count", but the worked example prints all four of `claude`'s modes in full and caps only models and commands. The slice followed the worked example, which is what its brief told it to do when the two disagree. Worth a Stage 3 look at the prose.

- **Stage 2 S11 — `stop`, `rm`, `prune` + daemon hardening (2026-08-05, `6f9a8df` + `8f281ea` + `eea9fb7`, Luna + Opus, 1 round):** `cli.py` (the three verbs), `daemon.py` (idle-loop guard, then lifecycle hardening), `tests/test_cli_maintenance.py` (23 tests). `stop` cancels through S07's existing cancel transport and is a successful no-op on every finished state; `rm` and `prune` refuse active sessions; age measured from `finished_at`. Mutation-checked 5/5 by the slice, plus 2/2 on the hardening.
  - **This slice switched on smoke's dormant `SLOW_MACHINERY` block** — roughly 90 seconds of cross-cutting assertions against three long-lived background sessions that had never executed once in this rewrite. It failed 5 assertions on the first run, in S08, and the slice handled it exactly right: reproduced twice, changed nothing outside its lane, reported with evidence.
  - **Cause was in smoke, not in any product code.** The S07 section runs `daemon stop mock` while SLOW1 and SLOW2 are long-lived sessions on `mock`, so the probe killed them and S08 later polled a session the run had already destroyed. `daemon stop <target>` is target-wide by definition, so no product change could avoid it. Fixed with a second isolated target (`stopper`), which is the same fix smoke already applies via `loner` for the orphan test's `kill -9`, and for the same stated reason. That took smoke from 348/353 to 367/368.
  - **The last assertion was a contract question, escalated rather than decided.** `log --wait-new times out (124) with nothing new` ran against SLOW1 *while it was live*: the mock emits every 2.0 s, and about fifteen `uv run acpc` invocations happen between the last cursor refresh and that line, so events had piled up and `--wait-new` correctly returned them with exit 0. The product was right and the assertion's premise was stale; refreshing the cursor first would not have fixed it either, since a 0.5 s window against a 2 s cadence is a coin flip. **Ruled by the lead:** `--wait-new` on a finished session keeps blocking its full timeout and exits 124, because no exit-code shape terminates a naive poller anyway — the real termination signal is the footer, which every call prints and which already names the finished state. Waiting on activity and waiting on completion stay separate verbs. Written into SPEC's `--wait-new` row (`ed0fc1b`), the exit-code table's 124 gloss corrected alongside it, and the assertion repointed at the finished `UTIL_ID`, where nothing new can ever arrive.

- **Stage 2 S12 — help, TTY rules, CLI hardening (2026-08-05, `7648e02` + `fcee626`, Luna + Opus, 1 round):** `cli.py` (final pass), `tests/test_cli_help.py` (18 tests), `smoke.sh` (flag flip). Two-level help with a 33-line root cheat sheet; `stop`/`rm`/`install` render the root page verbatim rather than stub pages; `-h` ≡ `--help` and `-V` ≡ `--version`; TTY rules uniform across verbs; every usage error one actionable line on stderr with no traceback anywhere. Mutation-checked 5/5 (oversized help, stub-page divergence, missing `-h`, silent permission downgrade, non-TTY `last`).
  - The error contract needed Click's default two-line `Usage:` + `Error:` shape collapsed to one line, done by intercepting `UsageError` in a `click.Group` subclass. Corrupt transcript state now becomes the same one-line error instead of a traceback, including on the `--wait-new` setup path.
  - **Reviewer fix applied directly** (`fcee626`): the `--permissions prompt` rejection had grown to serve both of its cases at once — a `(terminal)` gloss so one string matched two different assertions, plus an unconditional "cannot be used with `--bg`" that a plain non-TTY caller saw without having typed `--bg`. Both causes are real but they are different situations, so they now get different sentences. "Needs a terminal to ask on" is baffling advice to someone sitting at one, which is exactly the `--bg` case.

- **Stage 2 prep (2026-08-05):**
  - Fresh Opus review of PLAN/HANDOFF/AGENTS vs SPEC/ARCHITECTURE. All findings fixed: smoke gates now passable in dispatch order (S08 snippet assertion via `--all`, long-lived prelude guarded on S09/S11 too, orphan kill isolated on the `loner` target), HANDOFF uses the dev1 CLI's real verbs (`run -s`, `status -s --tail`; no `continue`/`log`).
  - PLAN.md precision pass: `meta.pid` semantics pinned (turn-hosting process; daemon kill orphans its whole target), transcript per-type fields pinned, `command` = shlex-split string, S06 ships `daemon_client` + `cache` stubs (sanctioned takeovers by S07/S10), S02 grace only until pid recorded + orphan placeholder `answer.md`, S04 captures advertised data, S05 owns footer variants, S07 builds the cancel transport for S11's `stop`, S01 owns the `install` executor, gemini ships presetless with `TODO(stage3)` on guessed vendor facts, `--json` added to S06/S07/S10/S11 DoDs, injectable time sources + smoke-section reading in ground rules.
  - Tier ladder final: Luna (`builder` @ xhigh) → `builder --effort max` → Opus takeover; tier-max slices (S02/S06/S07) and all reviews are Opus. Recorded in AGENTS.md + PLAN.md.
  - Cosmetics: SPEC daemon log name `<entry>~<hash>` (matches frozen `targets.py`), `help.py` noted in ARCHITECTURE.
  - Verified after edits: shellcheck clean, `./smoke.sh` exit 0 all sections pending.

- **Stage 1 (2026-08-05, Fable):**
  - Scaffold: fresh `uv_build` package, version `0.3.0.dev2` (`uv run acpc -V`), click entry point, dev group (ruff/pyright/pytest/timeout/xdist). `platformdirs` and `pytest-cov` dropped; no new deps.
  - `ARCHITECTURE.md`: module map derived from SPEC.md, layer seams, 6 pinned key decisions (entry schema, daemon dir, id alphabet, transcript header, …).
  - Harvested foundation (frozen for Stage 2): `vocab.py`, `paths.py`, `proc.py`, `spawn.py`, `environment.py`, `permissions.py`, `ipc.py`, `targets.py` + adapted tests. Full harvest log with take/trim/rewrite/drop rationale in PLAN.md.
  - Test harness: `tests/mock_agent.py` speaks **real ACP over stdio** (donor mock extended with MVP scenario keywords `fail`/`perm`/`huge`/`slow`, advertised modes incl. bypass `yolo`, models, efforts with unsupported-level rejection, commands). `tests/test_mock_agent.py` proves initialize → prompt → answer round-trips through the harvested spawn + permission policy.
  - `smoke.sh` ported from the MVP, every assertion re-derived from current SPEC.md (stderr footers, `--tail`, two-level help, …), sectioned by PLAN slices with pending gates. Runs now: all sections pending, exit 0.
  - `PLAN.md`: 12 slices (S01–S12), tiers (S02/S06/S07 = max), DoD + smoke mapping + wire contracts + dispatch order + gate rule + spec gaps.
  - Acceptance: `uv run pytest` 96 passed · ruff clean · pyright clean · shellcheck clean.
  - Testing-rules audit (AGENTS.md *Testing*): replaced private-state assertions in `tests/test_ipc.py` with observable ones (peer-visible EOF, `/proc/self/fd` descriptor accounting, real >10 MiB frame instead of a patched limit, long `ACPC_HOME` instead of a patched path limit). Mutation-checked all foundation tests: 7/9 mutations red; 2 survivors are equivalent mutants (cleanup's socket unlink — asyncio ≥3.13 removes it on server close; spawn's stream limit — acp ≥0.11 reassembles oversized lines itself, comment updated). Documented exceptions: `test_proc` kernel-call ordering test (TOCTOU contract at the OS boundary), `test_ipc` delay-wrap of the connection callback (scheduling instrumentation, real callback still runs).

## Next

### 0.4.1 — the mode is invisible (**S1/S2/S4 released as `v0.4.1` 2026-08-07**; S3 absorbed into 0.5)

**Released.** `main` fast-forwarded to the slice tip (no merge commit — commitlint rejects them), bumped and tagged `v0.4.1`, `uv tool install --force`, daemons stopped, slice worktree and branch deleted. `v0.4.0` left where it was, per the decision below. The bump commit carries `uv.lock` this time: 0.4.0's touched only `pyproject.toml`, so the lock sat a version behind and dirtied the tree on every `uv run` — which cost a reviewer real time.

Two checks on the *installed* binary rather than the source tree: an entry carrying `mode = "read-only"` now resolves and renders `mode read-only (entry)`, where 0.4.0 refused it as an unknown key; and **E4 was finally run for real** — under a PTY, `y`/`n`/`y` to edit/execute/delete mapped exactly onto allowed/denied. That is the check whose skipping let the broken prompt ship.

Bar at release: 618 pytest, ruff check + format, pyright 0 errors. Slice A went through two Opus review rounds, both of which found a real must-fix (see the fix commits); every new guard was mutation-checked red.

One theme, found by probing `session/new` raw during a `/dev/tty` post-mortem: **the mode decides whether permission requests exist at all, and acpc neither pins it, stores it, nor shows it.** Measured that day — claude ships `default` but `~/.claude/settings.json` `defaultMode` overrides it (Damian's is `dontAsk`, which denies without ever asking); codex's default `agent` auto-allows workspace edits without asking. Both make `--permissions` inert, at opposite ends, silently. `builder-deepseek` works only because its own `home` happens to carry no `defaultMode`.

| # | Change | Files |
|---|---|---|
| S1 | `mode` becomes an entry field: `_ENTRY_KEYS`/`_FIELD_NAMES`, provenance in `agents` + `--dry-run`, stored in `meta.json` so `continue` reapplies it (SPEC:153 omits it today, and nobody has checked whether `session/load` keeps it) | `registry.py`, `runner.py`, `cli.py`, SPEC:153+286 |
| S2 | **Security gate for S1** — `_guard_bypass_mode` must fire on the *resolved* mode, not the flag, or an entry file becomes a way to smuggle `bypassPermissions` past the policy. SPEC:313 already states the rule in terms of the mode, so no wording changes | `cli.py:317` |
| S3 | Keep `current_mode_id` from `session/new` instead of dropping it, plus a new adapter fact listing modes that emit no permission requests (codex `agent`; claude `dontAsk`, `auto`). One stderr note when the policy is below `all` and the session starts in one | `client.py:136-142`, `data/agents/*.toml` |
| S4 | **Landed 2026-08-07.** Claude's vendor facts refreshed live: six modes, `auto · default · acceptEdits · plan · dontAsk · bypassPermissions`, and `auto` joins `bypass_modes` — a model classifier answers the prompts, so no request reaches acpc, which is exactly the evasion the list exists for. `dontAsk` stays off it: it emits nothing either, but denies rather than allows | `data/agents/claude.toml`, SPEC:98 |

Order as run: S4 → S1+S2 (dispatched as one slice, since S1 without S2 opens a hole) → S3 still open. Two defects came out of review rather than tests, both in the daemon: it re-resolved a rebuilt turn's fields through the entry file, where an override of `None` reads as "not set on this call" — so an entry that gained a `mode` after dispatch reclaimed it on `continue`, past the guard, falsifying the very SPEC line the slice pinned. The backstop added for that then raised past `_start`'s hand-kept `except` tuple and killed the connection instead of replying. Payload values are now final and the seam answers every build failure the same way.

**Still to do after S3:** the six entries in `~/.acpc/agents/` carry no `mode`, because until 0.4.1 the key was a parse error. `explorer` is the one that matters — `permissions = "read"` against codex's `agent` start mode (verified live 2026-08-07 by raw probe), which auto-allows workspace edits without emitting a request, so its policy is decorative and it can write.

**Deliberately not in scope:** giving the shipped `claude` entry its own `home`. It runs on `~/.claude` today, so it inherits the operator's personal permission settings and subscription credentials — but changing that default would break auth for anyone who has already installed acpc, which is not a patch-release move. S3's note surfaces the symptom; home isolation stays a per-entry choice, as `builder-deepseek` already does it.

Release: bump `0.4.0` → `0.4.1` (the pending `uv.lock` version line rides here), tag `v0.4.1`, `uv tool install --force`, then `acpc daemon stop` — item 4 of the landing checklist, because a warm daemon keeps serving the old client code until it is stopped. Then run E4 from `docs/live-test-plan.md` for real: it is the check that was skipped for want of a human and let the broken prompt ship. Until that reinstall happens the globally installed `acpc` still has the silent-denial bug, whatever `main` says.

- **Fixed at the gate (Damian's ruling — effort is a property of the model, not the preset):** a preset's `effort` is now optional (`fast = { model = "claude-haiku-4-5" }` runs haiku at its own built-in level), `claude.toml`'s fast preset drops its effort, absent effort renders `·`/`null`, and the adapter's "unknown config option" rejection gains a hint naming the model. Explicit `--effort` on a knobless model stays a loud failure. Deliberately no runtime capability probing — the knowledge lives in the entry TOML with the other vendor facts.
- **Recorded, not fixed:** a user TOML named after a shipped adapter merges per key, so it cannot *clear* an inherited preset effort by omission — only the file that defines the preset can drop it. Worth a SPEC sentence when presets next change.
- **`docs/plans/` is gitignored, so PLAN.md has no history** — the cheat sheet's source of truth is an untracked file that one `git checkout` could destroy, and no commit can ever carry a change to it atomically with the code it governs. Decide before 0.5 whether the plan gets tracked.
- Open: the claude TOML still carries `TODO(stage3)` vendor-fact markers — verify live when that adapter is in scope (the standing checklist is `docs/live-test-plan.md`). The gemini adapter was retired 2026-08-07: the Gemini CLI no longer exists.
- Done post-landing: every entry in `~/.acpc/agents/` carries a `description` (rendered in `acpc agents`); the operator's global agent instructions point at `acpc --help` + `acpc agents` with a purpose table.

- **Convention-friction package (2026-08-06, approved by Damian):** conventions agents carry in from neighboring tools, made to work or answered with a pointer. Implementation dispatched to the `builder` variant (Luna) from pinned-wording specs under `docs/plans/stage3/`; SPEC/doc wording authored by the orchestrator, folded into each implementation commit per the AGENTS.md docs contract.
  - **H3+M1** (`7fa332f`): `log --wait-new` on a finished session returns immediately (the `logs -f` convention — following a stopped stream ends) with 124 and the finished footer; a timeout on a *running* session says so on stderr (`-- still running (gave up waiting after Ns) — session continues; acpc stop <id> to cancel`), for `wait` too.
  - **Batch A** (`74ef98a`): real `--help` pages for `stop`/`rm`/`install` (SPEC's no-stub rule replaced — a redirected `--help` was a dead end); `--permissions` documents its tiers inline (`write (= edit + execute)`, `read (incl. network fetch)`) in `run --help` and the cheat sheet; the SIGTERM detach line pinned in SPEC and now naming both follow-ups (`-- detached, still RUNNING: <id> — answer: acpc wait <id> · cancel: acpc stop <id>`) with the cheat-sheet corollary "Killing acpc does not stop the session — acpc stop does."; `-f`/`--follow`, `-d`/`--detach`, `-C` and `logs` are usage errors naming the acpc spelling. smoke's SIGTERM id extraction re-anchored (the old first-base32-run grep would have matched "deta" in "detached").
  - **Batch B** (`5ee3797`): the end-of-run summary counts denials under a *defaulted* policy (`denied: 3 write (default read policy — pass --permissions write)`, remedy escalating to cover all denied categories; explicit policies deny quietly), tally and `permissions_source` in meta.json so `wait` reports from disk; bare `prune` with zero retention is a usage error and zero retention disables the auto-prune sweep (review catch: the dispatched change made `"0d"` valid config, which would have armed the opportunistic sweep into a silent wipe-all on the next `run`).
  - **Docs de-staging** (`09efc08`): ARCHITECTURE.md stripped of build-era framing + same-change maintenance rule; AGENTS.md docs contract (which doc moves with which change; dispatched implementers get doc wording verbatim, the orchestrator authors it); README finished-product sweep, Python floor corrected to 3.13.
  - Full bar per batch: pytest (446 → 453 → 462), smoke (418 → 424/424), ruff + format + pyright clean, every new guard mutation-checked red.

## Backlog (post-0.4)

- **The daemon re-derives a turn's env from the entry file, and only a cold adapter notices.** Slice A pinned SPEC's five resolved fields to the dispatch payload; `adapter_environment` reads `declared_env` and `env_passthrough` from the fresh lookup instead, and the payload carries neither. Mostly inert: env is read only at `AdapterHost.ensure` (`daemon.py:207`), which returns the warm connection untouched, and `call_target` keys targets on `declared_env`, so a fresh `run` after an edit routes to a different daemon and stays consistent. The one live case is `continue` after an `[env]` edit: the client computes the target from the *stored* env (`resolution_from_session` builds its entry entirely from `meta.json`) and lands on the old target, where a cold daemon then spawns the adapter with the *live* env. So restarting the daemon does not avoid this, it is what triggers it. Not a SPEC violation — SPEC:154 promises only the five — and no policy evasion, since env is the provider switch. Fix if it ever bites: carry env on the wire like the five, or key the promise explicitly to what `meta.json` stores.

- Every 0.3 backlog item shipped in 0.4: `log --follow`, the `--since` beyond-max guard, `--timeout` duration suffixes, the `daemon status` idle column (S10) and the missing separator between an answer's messages (S11).
- **A transcript event boundary can fall mid-word**, so a condensed `log` row can open with a word fragment (`"rawnień i coś odrzu"` / `"cono, podsumowanie…"` observed live). The `↪` marker makes it readable, and the alternative — re-chunking on word boundaries — would mean rewriting transcript content rather than rendering it. Cosmetic, recorded rather than fixed.
- **A backgrounded `acpc wait` did not rouse an idle waiter** (2026-08-07): the wait exited 0 and its completion surfaced only ~20 minutes later. The cheat sheet sells `wait` as a completion push; that claim needs a caveat if the push can be missed. Poll with explicit sleeps is the workaround.
- **`available_commands_update`, `config_option_update` and `current_mode_update` set the message-boundary flag but write no transcript event**, so in theory S11 (separator) and S13 (continuation marker) could disagree about where a boundary is. Verified not reachable today — all three arrive at session setup, before any message chunk — but the two views derive the same fact from different sources, which is what makes the divergence possible at all.
- **Daemon version-skew self-heal keys on the version string alone**, so during development a warm daemon serves stale client code until a manual `daemon stop`. Finer keying (source hash?) is a 0.5 design question.
- **Vendor drift is now a live failure mode:** the haiku-effort break (see *Now*) came from a routine claude CLI auto-update. The candidate guard — consult the advertised config options after the model set instead of writing blind — would absorb this whole class.
- **Shipped presets name concrete model versions and go stale when a vendor retires one** (1.3.2 refreshed codex and agy): nothing tells a maintainer before a user hits `the adapter rejected model`. Options: a periodic `agents check` of every shipped adapter on a clean state root, or `agents check` naming the stale preset and the adapter's current catalogue in its hint.
- **`test_continue_rejects_an_adapter_without_load_session` keeps failing on ubuntu CI** (two of the day's runs on 2026-12-11): `continue` exits 0 where the test expects the agent error, so the daemon the test stops is likely still serving when the next call connects. Fix the race instead of rerunning.
- **`auth/status_update` is dropped, not used** (1.3.1): it carries the adapter's sign-in state (`state`, `accounts`), which could feed `failure.class` `auth` before a turn fails. Draft ACP, so wait for the spec. The `agent-client-protocol` library is at 1.1.0 while acpc pins `<0.12`; an upgrade is its own slice.
- **The direct-path notification test forces the fallback with a file at `<home>/daemon`** (1.3.1 review): if the daemon directory layout changes, `test_blocking_run_ignores_unknown_adapter_notifications` passes without checking the direct path and its subprocess may leave a daemon behind.
- **acpc does not introduce itself to the adapter** (2026-11-23, Damian: backlog): `initialize` carries only the protocol version, no `clientInfo`. Send `clientInfo` (`acpc` and its version) at every `initialize` (`cache.py`, `probe.py`, `daemon.py`, `runner.py`). agy answers the same either way today; a named client is what Damian's question to Google about acpc is about.
- **An adapter without `home_env` accepts a home it cannot deliver** (agy slice review, 2026-11-23): `acpc resolve agy --home /tmp/x` shows the new home and changes the daemon target, but nothing reaches `agy`, which keeps `~/.gemini` and the personal sign-in. agy is the first shipped adapter without `home_env`. Reviewer's recommendation: `run` and `resolve` refuse a non-default home on such an adapter (`not_supported`), SPEC clause first. agy has `--gemini-dir` and `--app-data-dir` flags, so a flag route is the alternative.
- **agy, not measured:** the API-key and Google Cloud sign-ins (`gemini-api-key`, `agent-platform`), the system prompt append agy advertises under `_meta.antigravity`, images, steering, client-passed MCP servers, `--process-per-session`.
- SPEC examples say "Claude Code (Anthropic)" where adapters render "Claude Code" — pre-existing cosmetic gap, flagged during the wave-5 SPEC alignment check.

## Decisions

- 2026-09-21 (1.0 closing, slice 23): **A cancel that lands before any prompt keeps its own stop reason, `canceled during preparation`, in the public spelling.** SPEC's new "one spelling of a canceled turn" sentence would have folded it into `canceled`, but the distinction is observable and load-bearing: the answer file is a placeholder, and `steer --steer-mode cancel-then-start` reports "nothing was interrupted" off it. Both historical spellings are normalized on read; the ACP wire literal `cancelled` stays in protocol objects only.
- 2026-09-21 (1.0 closing): **The branch is merged as-is, version 1.0.0, no squash.** The refactor of `cli.py` stayed at consolidation (helpers, two function splits) rather than a package split, because the structure recon found duplication, not architecture; the version jump records the surface break MIGRATION.md describes (`status`→`list`, `rm`→`delete`, `stop`→`cancel`, `-o`→`--output-file`, tagged text off a terminal, exit 124 without a result).
- 2026-09-20 (phase 0.2, slices 16-19): **A client deadline returns no result and creates no file; `wait` reports the turn it started on.** Before, `--timeout` printed a partial document and could describe a newer turn than the one the caller watched. Both are false reports; the answer so far is in the session files and `log --tail` reads it.
- 2026-09-20 (slice 17): **A usage limit is waited out inside the same acpc turn.** ACP has no continuation, so the resumption is a second `session/prompt` on the same adapter session; the turn number, answer file and token count stay one turn's, and `cancel` in `waiting` drops the resumption without contacting the adapter.
- 2026-09-20 (slice 18): **Off a terminal, `text` is a tagged document; the answer is never escaped, only bounded by counted tags.** Escaping the six wrapper tags inside the answer (draft.9) altered the agent's words; draft.10's `<answer-N>` keeps them verbatim and lets a reader validate the boundary by line count. `next` is always the last metadata key so it lands after `truncated`/`output_file`.
- 2026-09-20 (slice 19): **`continue` with no message is a resumption, not an empty turn.** Accepted after canceled/failed/unknown with acpc's fixed instruction; a usage error after succeeded; the active-session conflict is checked before the message, so a running session never gets `invalid_input`. `pending_corrections` is always `null` because acpc cannot see the adapter's queue and must not report zero.
- 2026-09-14 (slice 13, Damian): **`steer` defaults to in-place where the adapter supports it; cancel-then-start stays as the explicit second mode.** The 2026-08-06 decision that steer is interrupt-based rested on ACP having no mid-turn injection; both installed adapters now ship `_session/steering`, measured live. Mode names and `correction_result` follow the standard's `conversational` vocabulary without declaring the extension, so a later declaration is not a rename. `--cancel-after` requires an explicit `--steer-mode cancel-then-start`, a static rule rather than one that depends on runtime capability. An adapter that starts its own turn (`startedNewTurn`) is cancelled and reported `outcome_unknown`; no outcome ever falls back to cancel-then-start automatically.
- 2026-08-12 (0.6): **Stage B promises a settled state, not the same state.** The bullet first promised that a `continue` following a cancelled restore "starts from the same state the cancelled one did". Round 1 proved that undeliverable: ACP defines no cancellation for `session/load` or `session/resume`, so the restore completes adapter-side after the cancel and mutates the session, and the only mechanism that reliably prevents it is closing the ACP connection — which destroys the warm adapter and every other session on it. The promise now covers what acpc actually controls, what a turn is allowed to run against, and the limit it does not control is stated in the same bullet rather than omitted. Keeping the old wording would have made the SPEC assert something the tool does not do; nobody later reads the weaker promise as a quiet retreat if the retreat is written down.
- 2026-08-12 (0.6): **`probe`'s measurement engine descopes to 0.7 under a rule armed in advance.** Any further instance of the derive-a-fact-from-the-wrong-operation class ended the slice, and review 9 returned one: causal membership is append-only while the marker predicate beneath it is not, so a verdict could change with nothing but a frame's arrival order. Two architectural attempts is the budget. `probe --discover` ships alone, and a bare `probe` is a usage error rather than a silent answer to the cheaper question.
- 2026-08-12 (0.6): **A signal handler records which signal arrived; what it means is resolved where the route is known.** The routing window had been given Ctrl-C's semantics wholesale, so SIGTERM there exited 130 and one arriving as the route resolved killed a daemon-owned turn instead of detaching. The fix is structural rather than careful: the handler is no longer given the route, so it can no longer guess it.
- 2026-08-12 (0.7 scope, Damian): **network access becomes a measured mode fact.** What a mode permits on the network is recorded alongside the filesystem facts, and the probe engine's rework accounts for it from the start rather than gaining it later — the same vocabulary change backlog 16 already needs for `requires` and loud divergence.

- 2026-08-08: **Permissions and modes collapse into one scale, and acpc always sets the mode.** Leaving `session/set_mode` unsent hands the policy to the vendor's config: measured, `acpc run claude --permissions all` produced a callee that could do nothing, because the vendor home pins `defaultMode: "dontAsk"`. The highest policy acpc offers was inert and said so nowhere.
- 2026-08-08: **A mode is described by two facts, not one.** Sol's review killed the single-scalar version and the probe agrees: `acceptEdits` auto-allows edits *and* shell writes while still delegating the destructive call, and claude's `default` runs commands its own classifier deems read-only without emitting a request. `grants` bounds what happens unasked; `delegates` says whether anything arrives. Only `grants` is a bound acpc can state, so `edit` promises what a callee may change, never that no shell ran.
- 2026-08-08: **`switch_mode` is a re-selection, not a permission kind.** The first draft classified it as read, which would have let a callee under `--permissions read` ask to enter `bypassPermissions` and be allowed — reinstating the bypass the redesign deletes, and `plan` requests a switch in normal use. The target now goes through the same ceiling as the initial selection; a refusal ends the turn naming the mode and the policy that would admit it, so the caller raises the ceiling and resumes with `continue` (variant A, chosen over parking the turn on a reverse IPC channel).
- 2026-08-08: **The `delete` rung is dropped and `other` stays unknown.** Neither claude nor codex ever emitted `delete` or `move` — a deletion arrives as `execute`, because the callee shells out. Across 48 sessions and 266 permission requests on this machine the only kinds seen were `execute`, `edit`, `switch_mode` and `fetch`. Review feedback had argued `other` was common enough that denying it made behaviour arbitrary; on this evidence it does not occur, so the `execute` rung is not widened to admit it.
- 2026-08-08: **The ceiling is inherited across re-dispatch, and the resolved policy joins the daemon target key.** A callee holding `execute` can run `acpc` itself and pick any policy for the child. `ACPC_CEILING` clamps it, but an adapter's environment is fixed at spawn while the policy varies per turn, so a warm target would hand later turns a stale ceiling. Keying by policy costs only the fixed per-target overhead — roughly 156 MB, against the ~300 MB per *session* that is paid regardless — and idle targets expire. It remains a guardrail, not a boundary: a callee with a shell can unset the variable.
- 2026-08-07: **Slice A makes `mode` part of the inspectable call resolution.** Entries may pin and inherit the vendor mode; `--mode` overrides it; the resolved value is shown with provenance, persisted in `meta.json`, reapplied by `continue`, and checked by the bypass guard before an adapter starts. Missing mode in older metadata remains unset and emits no `session/set_mode`. Mode-name validation and adapter current-mode facts stay in Slice B.
- 2026-08-07: **`prompt` stays TTY-only; asking over a non-TTY channel is rejected.** Raised after the `/dev/tty` fix, on the reasoning that if a PTY can be manufactured for a test, a pipe could serve too. It cannot: `script` *supplied* a terminal precisely because there was none. Of the three ways a non-TTY caller could answer, stdin is already the prompt source and SPEC's output contract forbids asking there (a pipe answers EOF, which is today's denial by a longer road); a classifier is `write`/`all` renamed; and delegating to the calling agent is the only coherent one but needs a control channel, paused-session state and a polling caller — a feature, not a policy tweak. The non-TTY case is already served: `_denied_summary` names the minimum policy that would have allowed what was denied, so one re-run fixes it, statelessly.
- 2026-08-07: **`v0.4.0` is not moved; the `/dev/tty` fix ships as 0.4.1.** The tag never left this machine, so moving it would be cheap — but the bug was user-visible in the build that was actually installed, and a moved tag would erase that. A patch release records what happened and supplies the reinstall the fix needs anyway.

- 2026-08-07: **0.4.0 landed on Damian's blanket go** ("leć z pracą dalej" after the pause), executed as the parked five-item checklist: ff `main`, bump + tag via `bump-my-version` (same mechanism as 0.3.0), forced reinstall, `daemon stop`, sanity dispatch. The sanity step earned its place immediately by catching the haiku-effort vendor regression.
- 2026-08-06 (0.4): exit code **4** is pinned to output-budget exhaustion. `log --follow` needed an ending distinguishable from both a clean session end (0) and a timeout (124), because the caller's next move differs: resume from the cursor rather than wait or give up.
- 2026-08-06 (0.4): `--follow`'s `--tail` replay is a **start point, not a filter** — it picks the cursor the stream begins at, and everything after it streams. Read as a filter, `--tail 0` replayed the whole transcript.
- 2026-08-06 (0.4): `--max-output` budgets the **whole follow stream**, not each page. A per-page budget would let an unbounded stream past an explicitly bounded call.
- 2026-08-06 (0.4): `steer` is **interrupt-based**, because ACP has no mid-turn injection — only `session/cancel` touches a running turn, and `session/prompt` mid-turn is protocol-undefined. The preamble is pinned in SPEC and stored verbatim in `prompt.md` so the interruption is visible on disk rather than inferred.
- 2026-08-06 (0.4): the root `--help` groups by **the decision the caller is making** (task length, then checking, supervising, steering, continuing), not by command name. A list of commands assumes the reader already knows which one their situation calls for.
- 2026-08-06: `daemon stop` guards `running` and `starting` sessions across every addressed target; one active session refuses the whole stop, while `--force` preserves the existing failed-session shutdown.
- 2026-08-05: `requires-python >= 3.13` kept from the donor (harvested `ipc.py` uses `asyncio.Server.close_clients`, a 3.13+ API); skill's 3.12 floor waived deliberately.
- 2026-08-05: daemon sockets/locks live in `daemon/` next to the per-target logs (spec names only the logs).
- 2026-08-05: adapter definitions deliver `home` via a `home_env` field (delivery mechanism, not spec surface).
- 2026-08-05: S07 (daemon) dispatches after S08/S09 — riskiest slice last among the core, everything else works on the direct path. **Superseded below.**
- 2026-08-05: **serial tail reordered to S06 → S08 → S07 → S09 → S10 → S11 → S12.** PLAN claimed S09 was "testable with daemon stopped"; it is not. Probed directly: after `continue` rotates the turn, the direct path spawns a *fresh* adapter process, `session/load` succeeds, and the mock answers "(turn 1)" with no reference to the earlier prompt — its history lives in process memory, which is the honest behavior for an adapter whose process is gone. smoke's `continue's answer references the earlier turn` therefore only passes on the warm path, where the adapter still holds the session and the runner prompts it without re-loading. Every dependency PLAN states is still satisfied by the new order; only the "riskiest last" preference is given up, and the claim that justified it is false.
- 2026-08-05: field provenance is `FieldSource(kind, path)` with `kind` ∈ `entry | adapter-default | call | default | unset`, not a bare file path. SPEC's own `agents <name>` examples label sources that have no file behind them (`(adapter default)`, `(default)`, `(unset)`) and `--dry-run` must name call-site flags, so a `Path` cannot carry the contract. Views render the label; the registry only supplies the data.
- 2026-08-05: the transcript assumes a single writing process per session, which the per-session lock in `sessions.py` already guarantees (ARCHITECTURE decision 4). That is what lets `append` track the index in memory instead of re-parsing the file per event; readers still parse from disk, so another process's writes are always visible.
- 2026-08-05: slices land on `rewrite/0.3` by cherry-pick, not merge — one commit per slice, no merge commits (the repo's commitlint hook rejects merge subjects anyway).
- 2026-08-05: **four edits to frozen files** (`smoke.sh`, `tests/mock_agent.py`), taken under the handoff's "orchestrator decides if the fix is trivially obvious" clause. All four are harness plumbing: none changes an assertion, an expected value, or any SPEC behavior — each one only lets an assertion actually reach the code it claims to test. **Flag for Stage 3 review.**
  1. `smoke.sh`: `export SCRIPT_DIR`. The existing `export -f acpc` is plainly meant to make the `acpc` shell function usable inside `bash -c`, but the function body expands `$SCRIPT_DIR`, which was never exported — so both `bash -c` probes ran `uv run --project "" acpc` and died with exit 2 no matter what the code did.
  2. `smoke.sh`: the stdin probe was `printf … | run_acpc run mock - --quiet`. A pipeline runs `run_acpc` in a subshell, so its `LAST_RC`/`LAST_OUT` never came back and the assertion read the *previous* command's exit 2. Changed to a file redirect; the bytes on stdin are identical.
  3. `smoke.sh`: the SIGINT probe now `exec`s. `bash -c` cannot exec-optimize away when `acpc` is a function, so `kill -INT $!` hit the wrapper shell and never reached acpc. Verified separately that acpc exits 130 under SIGINT delivered directly and via `exec`.
  4. `tests/mock_agent.py`: `slow:`/`chunkslow:` parsed the whole tail as an int, but smoke sends `slow:30 run-timeout probe` (descriptive text so concurrent probes are distinguishable in `status`). Added `_leading_delay` to read only the first token.
  5. `smoke.sh` (S07): the SIGTERM probe now `exec`s, same as fix 3. Without it SIGTERM killed the wrapper shell — which exits 143 on its own, so the assertion on the exit code passed while acpc never got to detach and printed nothing, and the id-grep that followed then killed the run under `set -e`.
  6. `smoke.sh` (S07): the `daemon stop` victim is now `slow:30 …`. The assertion is "daemon stop fails its **active** sessions", but the setup dispatched a default mock turn that finishes well inside the following `sleep 1`, so the assertion could never see an active session. The assertion itself is untouched; only the setup now produces what it claims to test. **This one changes test setup rather than pure plumbing — worth a look in Stage 3.**

- 2026-08-05: **open defect — a daemon can outlive its idle loop and become immortal. Must be fixed in S11.** Found while checking for leaks after S09's gate: two daemons from an earlier full-suite run were still alive 27 minutes later, holding live `mock_agent.py` children, with `ACPC_HOME` pointing at long-deleted pytest tmp dirs (`popen-gw0`/`gw1`, from `test_a_daemon_whose_socket_is_gone_stops_itself` and `test_a_daemon_that_loses_the_endpoint_retires`). `Daemon._expire_when_idle` checks `_endpoint_gone()` before anything else, and their sockets were gone with the state root, so the check would have retired them had it run at all — which points at the idle task itself having died. It is created with `asyncio.create_task` and never awaited until shutdown, and its `while True` body has no exception guard, so any raise inside it disappears silently and leaves the daemon with nothing to retire it. `kill -TERM` cleaned both up and their adapters went with them, so only the *decision* to stop is broken, not the shutdown path. **Not reproducible on demand:** 5 targeted runs of those two tests and 3 consecutive full-suite runs all left zero daemons. That also means S07's "no leaks over three consecutive runs" was never sufficient evidence — the failure is rarer than the check.
  - **Cause never established, and the comfortable explanation does not survive the timeline.** The lead's reading of the committed code is right on the merits: every operation in that loop is exception-safe, `_endpoint_identity` catches `OSError` and returns `None`, so a deleted state root should fire `_endpoint_gone()` within one `IDLE_CHECK_INTERVAL`, and there is no visible path for the task to die. The proposed explanation was that the leaked daemons ran an *intermediate* S07 code state, since a detached daemon keeps whatever was on disk when it spawned. The spawn times do not support it: both started at 21:23:38–39 and S07 was committed at 21:25:19, 101 seconds later — that is the final verification run, not an early edit. The working tree at that exact instant cannot be reconstructed, so the hypothesis is neither confirmed nor excluded — but on seeing the timeline the lead withdrew it, and **the cause is recorded as genuinely unknown.** Stage 3 should not re-litigate it from the code alone; the useful evidence now would be a recurrence, which the per-target log will explain.
  - **Fixed as hardening rather than a bug hunt** (S11, `c0d40ce`), which is the right call precisely because the cause is unknown: a done-callback on both the idle and accept loops turns any death into a recorded shutdown, so the failure class is impossible whatever caused it. It also covers a case the in-loop guard never could — `_accept_forever` legitimately returns on a socket error, which previously left a daemon alive that could no longer accept anyone. The stop reason now goes to the per-target daemon log, verified end to end, so a future occurrence leaves a post-mortem trail.
  - `_expire_when_idle`'s docstring claimed two conditions (no turn in flight *and* no owned session active) where `_busy()` checks one. Checked: the code is right and the docstring was misleading. A turn stays in `self.turns` from dispatch until `_finish` pops it, regardless of whether a client is still watching, so a detached session keeps the daemon busy on its own and the TTL cannot retire a daemon out from under one.


- 2026-08-05: **SPEC.md edited during S10 — one sentence, kept, but the process was wrong.** The `agents` section said advertised data is "refreshed on every real run", which the round-2 cache fix made literally false, so the slice added "a run whose merged catalogs are unchanged leaves the cache file and its age untouched." The sentence is accurate and it documents a contract decision I made, so I kept it rather than reverting a correct clarification. **Settled by the lead, not a Stage 3 item:** SPEC's own preamble requires a behavior change to land there in the same change as the code, so the sentence belongs. The process problem — a slice editing SPEC unasked — is real, and the fix is the explicit "SPEC.md is not yours to edit" line now in the S11 brief.

- 2026-08-05: **seventh frozen-file edit — `smoke.sh` gets a second isolated target (`stopper`).** The S07 section runs `daemon stop mock` while SLOW1 and SLOW2 are long-lived sessions on `mock`, so the probe killed them and S08 later polled a session this run had already destroyed: 5 failed assertions, reproduced twice. `daemon stop <target>` is target-wide by definition, so no product change could avoid this — the probe simply must not share a target with the long-lived sessions. smoke already contains this exact fix for the same hazard: `loner` exists so the orphan test's `kill -9` cannot take the shared daemon with it, and its comment says so. `stopper` applies the same isolation to the `daemon stop` probe; it cannot reuse `loner`, because the orphan test kills that target at roughly the same point. No assertion, expected value or SPEC behavior changed. Took smoke from 348/353 to 367/368. **Flag for Stage 3 review.**
- 2026-08-05: **open question, blocks S11's gate and therefore S12 — smoke's `log --wait-new` timeout assertion cannot pass reliably.** `assert_eq "log --wait-new times out (124) with nothing new" "124"` runs against SLOW1, which is *live*: the mock emits 32 events at 2.0 s intervals (`SLOW_EVENT_COUNT`/`SLOW_EVENT_INTERVAL`). `poll_slow1` last advanced the cursor just before the S08 section, and roughly fifteen `uv run acpc` invocations run between there and this assertion, so several events have accumulated past the cursor by the time it fires and `--wait-new` correctly returns them with exit 0. The product is right and the assertion's premise is stale. Refreshing the cursor immediately beforehand does not fix it either: a 0.5 s timeout against a 2 s cadence is roughly a 1-in-4 flake. Testing "nothing new" deterministically needs a source where nothing new can arrive, and the obvious candidate — a finished session — depends on `--wait-new` blocking rather than returning early on finished sessions. That is currently true but is arguably wrong behavior and is exactly the kind of thing S12 might change, so it is a contract question, not harness plumbing. **Escalated rather than decided.**

- 2026-08-05: **caught one of my own tests being vacuous, in the S11 hardening.** `test_a_cancelled_lifecycle_task_does_not_claim_a_failure` asserted that a cancelled lifecycle task records no stop reason — which passes with or without the `task.cancelled()` guard, because `task.exception()` on a cancelled task raises *inside* the done-callback and asyncio hands that to the event loop's exception handler rather than to anyone waiting. The mutation check is what exposed it: removing the guard left the test green. Rewritten to install a loop exception handler and assert it never fires, which is the observable difference — without the guard every clean shutdown would write a spurious traceback into the per-target daemon log. Same failure mode I sent S04 back for, in my own code.

- 2026-08-05: **`--wait-new` on a finished session blocks its full timeout and exits 124** (lead's ruling, now in SPEC). The friendlier immediate return was considered and rejected: no exit-code shape terminates a naive poller on its own — immediate 124 tight-loops it and immediate 0 is worse — so the real termination signal is the footer, which every call prints and which already names the finished state. Given that, returning early buys little and costs a `cli.py` change plus assertion churn. Blocking is also the honest reading of the verb: `--wait-new` waits on *activity*, completion is `wait`'s job.
- 2026-08-05: **seventh frozen-file edit approved** (the `stopper` target). Same class and reasoning as `loner`; assertions unchanged.

- 2026-08-05: **Stage 2 acceptance evidence.** Two consecutive full acceptance runs on the landed tree, both `417/417` smoke and `424 passed`, with zero leaked daemons after each — repeated deliberately because the `SLOW_MACHINERY` block is new, long-lived and concurrent, and a single green run would not distinguish "correct" from "lucky". Note for Stage 3: eight clean runs did not reproduce the daemon leak either, so a green suite is evidence about the common path, not proof about the rare one.
