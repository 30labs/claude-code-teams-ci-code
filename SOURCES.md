# Sources for One Setup, Whole Team

The writer's record of where each fact in the title comes from. The fact-check pass checks the
chapters against these sources independently; it does not trust this file. A fact marked *to read* is
not confirmed yet, and no chapter may print it until it is.

## Pinned versions

- **Claude Code 2.1.332**, the installed CLI (`claude --version`, 2026-11-29). Every flag a chapter
  names is checked against `claude --help` on this version. Confirmed so far: `--json-schema`,
  `--max-budget-usd`, `--max-turns`, `--setting-sources`, `--strict-mcp-config`,
  `--disable-slash-commands`, `--allowedTools`, `--disallowedTools`, `--permission-mode`.
- **anthropics/claude-code-action v1.0.290**, the latest tag on 2026-11-29, an annotated tag on commit
  `4411a9e9b0283becf4b924f7bce360fd7756c78c`. Workflows pin that commit, with the tag in a comment.
  Read from https://github.com/anthropics/claude-code-action/tree/v1.0.290:
  - `action.yml`: the inputs `tests/test_review_workflow.py` lists in `ACTION_INPUTS`, and the
    outputs `conclusion`, `execution_file`, `branch_name`, `github_token`, `structured_output` and
    `session_id`. `base-action/src/execution-file.ts`: `execution_file` is
    `$RUNNER_TEMP/claude-execution-output.json`, the session's messages as a JSON array;
    `base-action/src/run-claude-sdk.ts` prints the result message's `total_cost_usd` in the step log
    and passes the step's environment (`{ ...process.env }`) to Claude Code.
  - `src/entrypoints/run.ts`: the action installs Claude Code **2.1.332** with
    `curl -fsSL https://claude.ai/install.sh | bash -s -- 2.1.332`, the same version as the local
    runs, so a local run and a run on GitHub use one CLI version.
  - `package.json`: the action drives Claude Code through `@anthropic-ai/claude-agent-sdk` `^0.3.332`,
    not by running `claude -p`. Chapter 9 says so: the local run reproduces the prompt and arguments,
    not the action's process.
  - `base-action/src/parse-sdk-options.ts`: `claude_args` is split with `shell-quote`; repeated
    `--allowedTools` and `--disallowedTools` are merged; every other flag is passed through to the CLI;
    without `--setting-sources` in `claude_args`, the action loads `user`, `project` and `local`
    settings; the system prompt defaults to the `claude_code` preset.
  - `base-action/src/run-claude-sdk.ts`: with `--json-schema`, the result's `structured_output` is set
    as the step output, and a run that returns none logs that the schema was given but no structured
    output came back.
  - `src/github/token.ts`: without the `github_token` input, the action requests an OIDC token (the
    job needs `id-token: write`) and exchanges it for the Claude GitHub App's token. The lab workflow
    passes `github.token` instead, so the job needs neither the App nor `id-token`.
  - `examples/pr-review-comprehensive.yml`: the action's own review example triggers on
    `opened, synchronize, ready_for_review, reopened`.
- **actions/checkout v7.0.1**, the latest release (published 2026-07-20), commit
  `3d3c42e5aac5ba805825da76410c181273ba90b1`.
- **actionlint 1.7.12**, the latest release on 2026-11-29, checksum verified against the release's
  `actionlint_1.7.12_checksums.txt`.

- **Tag mode at v1.0.290**, read 2026-11-29 for chapter 9 from the same tag:
  - `src/modes/detector.ts`: a `prompt` input means agent mode on any event; without one, a comment,
    review or issue event that contains the trigger runs tag mode; anything else does nothing.
  - `src/github/validation/trigger.ts`: the trigger phrase (input `trigger_phrase`, default
    `@claude`) matches as a whole word, case-insensitive (`(^|\s)<phrase>([\s.,!?;:]|$)`, flag `i`);
    issues also trigger on `label_trigger` and `assignee_trigger`; a comment or review whose author
    is not the event's actor (an edit or deletion by a moderator) does not trigger.
  - `src/entrypoints/run.ts`: the token is obtained, then for entity events
    `checkWritePermissions` (`src/github/validation/permissions.ts`) accepts only `admin` or
    `write` from the collaborator-permission API and otherwise throws "Actor does not have write
    permissions to the repository". The step summary is written only when `display_report` is not
    `"false"`, and `action.yml` defaults it to `"false"` with a warning that it outputs
    Claude-authored content.
  - `src/github/token.ts`: the OIDC token is exchanged at
    `https://api.anthropic.com/api/github/github-app-token-exchange`; `additional_permissions` adds to
    the requested permissions; error code `workflow_not_found_on_default_branch` makes the action skip
    with "your workflow will begin working once you merge your PR".
  - `src/github/operations/comments/common.ts`: the tracking comment's text, "Claude Code is working…",
    a spinner, "I'll analyze this and get back to you." and the job run link.
    `src/github/operations/comment-logic.ts`: the final header, "Claude finished @<user>'s task" or
    "Claude encountered an error".
  - `src/github/operations/branch.ts`: on an open pull request the action fetches the head commit and
    checks it out with `checkout -B`, and refuses with "Mention Claude again to run on the latest
    version." when the pull request was pushed after the trigger.
  - `src/modes/tag/index.ts`: tag mode allows `Glob`, `Grep`, `LS`, `Read`, the comment tool, three
    `mcp__github_ci__` tools and the `git-add.sh`, `git-commit.sh`, `git-push.sh` and `git-rm.sh`
    wrappers; `pinPushBranch` limits pushes to the session branch; permission mode `auto` unless
    `defaultsToAutoMode()` says otherwise (`src/modes/permission-mode.ts`), then `acceptEdits`; the
    user's `claude_args` are appended last.
  - `src/create-prompt/index.ts`: `generateDefaultPrompt` builds the tag-mode prompt (the comment in
    `<trigger_comment>`, "Only the comment/issue containing ... has your instructions", the
    instruction to keep a checklist in the comment), logs it under `===== FINAL PROMPT =====`, and
    writes the request, trigger phrase removed, to a second file that
    `base-action/src/run-claude-sdk.ts` sends as a second text block of the first message.
  - `docs/setup.md`: `claude setup-token` for the OAuth token; the Claude GitHub App at
    https://github.com/apps/claude. `README.md`: `/install-github-app` as the quickest setup.
    `examples/claude.yml`: the mention example passes no `github_token` and grants `id-token: write`.
  - `action.yml`: `bot_name` defaults to `claude[bot]`.
- **The sticky comment at v1.0.290**, read 2026-11-29 for chapter 10 from the same tag:
  `action.yml` declares `use_sticky_comment` ("Use just one comment to deliver issue/PR comments",
  default `"false"`). Its only reader is `createInitialComment` in
  `src/github/operations/comments/create-initial.ts`, which only `src/modes/tag/index.ts` calls, so
  agent mode (a workflow with a `prompt`) never uses it. On a `pull_request` event it lists the issue's
  comments with one unpaginated `listComments` call and edits the first whose author has the Claude
  App's user id (209825114), or is a `Bot` whose login contains "claude", or whose body is the
  initial "working" text; otherwise it creates a comment.
- **Git pathspecs**, `gitglossary(7)` of git 2.43.0: without the `glob` magic, a pattern is matched
  "using fnmatch(3); in particular, * and ? can match directory separators"; with `glob`, wildcards
  "will not match a / in the pathname". Checked with `git ls-files -- . ':(exclude)t/*'`, which left
  out `t/a/b`, where `':(exclude,glob)t/*'` kept it.
- **GitHub Actions documentation for chapter 10**, read 2026-11-29:
  https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-commands: multiline
  outputs use `{name}<<{delimiter}`, then the value, then the delimiter; "Make sure the delimiter
  you're using won't occur on a line of its own within the value."
  https://docs.github.com/en/actions/reference/workflows-and-actions/expressions: "A default status
  check of `success()` is applied unless you include one of these functions"; `success()` "Returns
  `true` when all previous steps have succeeded". The page does not say how a step skipped by its
  `if` counts, so the post step names its condition with `!cancelled()` and the two steps' `outcome`
  (https://docs.github.com/en/actions/reference/workflows-and-actions/contexts#steps-context:
  `success`, `failure`, `cancelled` or `skipped`).
- **GitHub Actions documentation**, read 2026-11-29:
  https://docs.github.com/en/actions/how-tos/write-workflows/choose-when-workflows-run/control-workflow-concurrency:
  "By default, only one job or workflow run can be `pending` in a concurrency group at a time", a new
  one cancels and replaces it, and `queue: max` keeps up to 100 (actionlint 1.7.12 rejects the key:
  "unexpected key \"queue\" for \"concurrency\" section").
  https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#issue_comment:
  for `issue_comment`, `GITHUB_SHA` is the last commit on the default branch and `GITHUB_REF` the
  default branch.

- **Branches, pushes and signing at v1.0.290**, read 2026-11-29 for chapter 11 from the same tag:
  - `action.yml`: `branch_prefix` defaults to `claude/`; `branch_name_template` to empty, meaning
    `{{prefix}}{{entityType}}-{{entityNumber}}-{{timestamp}}`, with `{{description}}` "the first 5
    words of the issue/PR title in kebab-case"; `use_commit_signing` defaults to `"false"`;
    `ssh_signing_key` "Takes precedence over use_commit_signing"; `bot_id` defaults to `41898282`
    and `bot_name` to `claude[bot]`. The GitHub users API, read 2026-11-29, gives 41898282 as the id
    of `github-actions[bot]` and 209825114 as that of `claude[bot]`.
  - `src/github/operations/branch.ts`: for an issue, `setupBranch` takes the base from `base_branch`
    or the repository's default branch, generates the name, falls back to the default template when
    a branch of that name already exists at origin, and creates it with `checkout -b`; with commit
    signing it stays on the base and leaves the branch to the file-ops server's first commit.
  - `src/entrypoints/run.ts`: for an issue or pull request event, the run stops with "Actor does not
    have write permissions to the repository" unless `checkWritePermissions` finds `admin` or `write`
    (`src/github/validation/permissions.ts`).
  - `scripts/git-push.sh`: accepts exactly `origin <ref>`, no flags, and only the branch recorded in
    `.push-branch`, otherwise "Error: this session can only push to <branch> (got: <ref>)"; it pushes
    the full refspec `refs/heads/<branch>`, which cannot be forced. `scripts/git-commit.sh` allows
    only `-m` with a literal message and basic flags.
  - `src/github/operations/git-config.ts`: the commit identity is `bot_name` and
    `<bot_id>+<bot_name>@users.noreply.github.com`; `setupSshSigning` installs the SSH key.
  - `src/mcp/github-file-ops-server.ts`: with `use_commit_signing`, `commit_files` and `delete_files`
    make commits through the REST `git/commits` endpoint instead of git, and tag mode allows those
    tools in place of the git wrappers (`src/modes/tag/index.ts`).
  - `src/create-prompt/index.ts`: with a Claude branch, the prompt asks for a "Create a PR" link to
    `compare/<base>...<branch>?quick_pull=1`; `src/entrypoints/update-comment-link.ts` adds one to
    the comment when the branch has changes and the comment has no pull request link. No code at the
    tag creates a pull request.
- **GitHub documentation for chapter 11**, read 2026-11-29:
  https://docs.github.com/en/pull-requests/collaborating-with-pull-requests/reviewing-changes-in-pull-requests/approving-a-pull-request-with-required-reviews:
  "Pull request authors cannot approve their own pull requests."
  https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-protected-branches/about-protected-branches:
  required reviews come "from people with write permissions in the repository or from a designated
  code owner"; "you can require that the most recent reviewable push must be approved by someone
  other than the person who pushed it"; a pull request "that affects code with a code owner must be
  approved by that code owner".
  https://docs.github.com/en/organizations/managing-user-access-to-your-organizations-repositories/managing-repository-roles/repository-roles-for-an-organization:
  "Apply/dismiss labels" starts at the Triage role, which has no write access.
  https://docs.github.com/en/authentication/managing-commit-signature-verification/about-commit-signature-verification:
  "Signature verification for bots will only work if the request is verified and authenticated as
  the GitHub App or bot and contains no custom author information, custom committer information, and
  no custom signature information".
  https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-protected-branches/about-protected-branches:
  with required commit signing, "contributors and bots can only push commits that have been signed and
  verified to the branch".
  https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-rulesets/creating-rulesets-for-a-repository:
  "You can use `fnmatch` syntax to define patterns"; "`qa/*` will match all branches beginning with
  `qa/` and containing a single slash".
- `src/modes/tag/index.ts` and `src/modes/permission-mode.ts` at v1.0.290, read for chapter 11: in
  `auto`, "file edits allowed inside cwd ($GITHUB_WORKSPACE), and a safety review decides calls that
  no rule covers"; in `acceptEdits`, "file edits allowed inside cwd, denied outside. The headless SDK
  has no prompt handler, so anything that falls through to "ask" is denied." `defaultsToAutoMode()`
  is false when the `settings` input sets a `defaultMode` other than `auto`.

## Runs

- `sessions/actions/mention.json` and `sessions/actions/mention/1-3.json` (2026-11-29):
  `lab/runs/mention.py`, the mention workflow's Claude step, four runs on the `median-bug` practice
  branch on Sonnet with a subscription login. The first message is built by the action's own
  `generatePrompt` and `extractUserRequestFromContext` at commit `4411a9e`, through
  `lab/tools/tag_prompt.ts` (11,986 characters, plus the request block); the comment server is the
  stand-in `lab/tools/comment_server.py`; the git wrappers and CI tools are left out. Each run:
  `success`, 4 turns, 7.8 to 8.8 s, tools `ToolSearch`, `Read`, `update_claude_comment`, one comment
  update with every checklist box ticked, the answer 2.5 and the empty-list `IndexError`, no
  permission denials. `total_cost_usd` 0.128 for the first run and 0.055 to 0.056 for the next three,
  as reported by Claude Code.

- `sessions/actions/median-bug.json` (2026-11-29): the review workflow's Claude step, run locally by
  `lab/runs/review_step.py` on the `median-bug` practice branch with the workflow's own prompt and
  `claude_args`, plus `--strict-mcp-config --disable-slash-commands --no-session-persistence` so this
  machine's MCP servers and skills stay out, as on a fresh runner. The recorded run: `success` in 4
  turns and 9 s, two findings at `stats.py:11` (the even-length median and the empty-input
  `IndexError`), which is the line in the file, and `total_cost_usd` 0.0026 as reported by Claude
  Code. An earlier run the same day, before the script cleared the branch tree, ended `success` in 7
  turns and 16 s with only the even-length finding at the same line, for 0.0072: runs vary, and a
  chapter prints the recorded one. The premise test in `PLAN.md`, whose prompt did
  not ask for file lines, got a diff line instead.

- `sessions/headless/` (2026-11-29): `lab/runs/headless.py`, seven scenarios on the `median-bug`
  practice branch, each the review workflow's prompt and `claude_args` with one change, plus the three
  local-only flags, on Haiku with a subscription login. Recorded exit status, subtype and `is_error`:
  with schema 0/`success`/false (five runs in `file-lines/`, five more in `diff-lines/` with "the line
  in the file as it is on this branch (not a line of the diff)," replaced by "the line,"); no schema
  0/`success`/false, prose naming `stats.py:11`, no `structured_output` key; a `python3 -c` command
  with only the workflow's tools allowed 0/`success`/false, the command twice in `permission_denials`
  and the answer quoting "This command requires approval"; `--max-turns 1` 1/`error_max_turns`/true,
  "Reached maximum number of turns (1)", US$0.0049; `--max-budget-usd 0.001`
  1/`error_max_budget_usd`/true, "Reached maximum budget ($0.001)", US$0.0013 in one turn; `--bare`
  1/`success`/true, result "Not logged in · Please run /login", cost 0. The ten review runs: 3 to 7
  turns, 7.2 to 13.0 s, US$0.0022 to US$0.0036 (`total_cost_usd` as reported), every line a line of
  `stats.py` (11 for every even-length finding; the empty-list finding in one of the first five and
  four of the second five, at line 11 three times and 10 twice). The checkout's temporary path is
  replaced by `$WORK` in the records. Asserted by `lab/tests/test_headless.py`.
- CLI HELP: `claude --help` on 2.1.332, for chapter 8: `--bare` "Minimal mode: skip hooks (those
  defined in settings and by installed plugins; ... the hooks of your organization's managed plugins
  are unaffected), LSP, plugin sync, attribution, auto-memory, background prefetches, keychain reads,
  and CLAUDE.md auto-discovery", with "Anthropic auth is strictly ANTHROPIC_API_KEY or apiKeyHelper
  via --settings (OAuth and keychain are never read)"; `--disable-slash-commands` "Disable all skills
  and commands"; `--strict-mcp-config` "Only use MCP servers from --mcp-config, ignoring all other MCP
  configurations"; `--no-session-persistence` "Don't save sessions to disk; they can't be resumed";
  `--output-format` "text" (default), "json" (single result) or "stream-json" (realtime streaming).

- `sessions/settings/<developer>.json` (2026-11-29): `lab/runs/settings_precedence.py` runs one
  task (`git log --oneline -1`, `touch build.stamp`, `git push origin HEAD`) in three checkouts that
  share `team-repo/.claude/settings.json`, on `--setting-sources project,local`. `nobody` has no local
  file: model `claude-sonnet-5-5`, `touch` and `push` refused. `ana`'s local file sets `haiku` and
  allows `Bash(touch:*)`: model `claude-haiku-5-5`, only `push` refused. `ben`'s local file sets
  `haiku` and allows `Bash(git push:*)`: model `claude-haiku-5-5`, `touch` and `push` refused.
  `build.stamp` existed after `ana`'s run only (`stamp_created`).
  `git log` ran for all three with no allow rule. The models are the `modelUsage` keys and the refusals
  the `permission_denials` of the JSON result; `tests/test_runs.py` asserts both.

- `sessions/marketplace/run.json` (2026-11-29): `lab/runs/marketplace.py` runs
  `lab/container/marketplace_steps.py` in `lab/container/Dockerfile` (Debian bookworm-slim, Claude Code
  2.1.332, no user settings), authenticated by a `claude setup-token` token passed as an environment
  variable. git `insteadOf` maps the settings file's `https://git.example.com/...` URL to a local copy
  of `lab/marketplace/`. Untrusted clone: no `acme-team` marketplace, no plugin, install fails with
  "not found in marketplace", a Haiku session lists no changelog skill. Interactive first session
  driven through a pty: the trust dialog appears (its screen text includes "Is this a project you created
  or one you trust?" and "Trusting this folder loads .claude/settings.json."), "Yes, I trust this folder" starts the session, no
  screen names the plugin; afterwards the marketplace is listed and no plugin is installed. `claude
  plugin install team-conventions@acme-team --scope project` installs 1.0.0, and the next session's
  `CHANGES.md` line carries the skill's format and `(team-conventions 1.0.0)`; the install rewrites the
  committed settings file with the same lines in another order. Pin moved to `v1.1.0` (with `v1.2.0`
  published too): the installed copy stays 1.0.0 until `claude plugin marketplace update acme-team`
  and `claude plugin update ... --scope project`, which reports "updated from 1.0.0 to 1.1.0 ...
  Restart to apply changes". A second home directory: `claude plugin marketplace add <url>#v1.0.0`
  clones at `ref: v1.0.0` ("declared in user settings") and the install gets 1.0.0. The record also keeps the marketplace
  tags (`v1.0.0`, `v1.1.0`, `v1.2.0`) and both `claude plugin validate` results. Earlier probes the same
  day showed the same behaviour.
- `claude plugin validate` (2.1.332, 2026-11-29) on `lab/marketplace` and on its plugin: `Validation
  passed` for both, the plugin providing `team-conventions:changelog-entry`, with directory-submission
  notes (no README, no licence, no icon) that do not change the result.

- `sessions/review/` (2026-11-29): `lab/runs/review_step.py --repo reports --repeat 5` on the four
  branches of `lab/practice/reports/`, and with `--without-focus` on `paging-bug` and
  `store-refactor`; Claude Code 2.1.332 on Haiku with the workflow's `claude_args`, the subscription
  login, no API key. Each record holds the prepare step's outputs and the substituted prompt. Every
  run ended `success`; reported turns 4 to 9 (two runs reported 9 under `--max-turns 8`); total
  US$0.14. `paging-bug`: the page-count line in 10 of 10, the weakened test as a finding against the test
  file in 5 of 5 focused and 0 of 5 unfocused (2 unfocused named it inside the code finding). `summary-range`: no findings in 5 of 5. `list-suffix`: the `iterdir`
  `FileNotFoundError` in 4 of 5, `Path.suffix` holding only the last extension in 3. `store-refactor` (227 changed lines without `uv.lock`, 301 with):
  the absolute-name escape in 10 of 10, the symlink gap in 8 of 10, the test gap as a finding against a test
  file in 2 of 5 focused and 0 of 5 unfocused (4 unfocused named it inside the escape finding), the
  pre-existing float rank in 2 of 5 focused. Checked locally with Python 3.12:
  `Path("missing").glob("*.txt")` is empty, `Path("missing").iterdir()` raises `FileNotFoundError`,
  `Path("saved") / "/etc/hostname"` is `/etc/hostname`, `math.ceil(7 / 100 * 100)` is 8. Asserted by
  `lab/tests/test_review.py`.
- `sessions/actions/issue/1-5.json`, `issue-accept-edits/1-3.json` and `issue-instructed/1-3.json`
  (2026-11-29): `lab/runs/issue_fix.py --repeat 5`, `--repeat 3 --accept-edits` and `--repeat 3
  --accept-edits --instructions` on Claude Code 2.1.332 with Sonnet: issue 12 on the reports practice
  repository, the first message and branch name from the action's code at v1.0.290
  (`lab/tools/issue_prompt.ts`), the action's git wrappers, against a local bare origin. Each record
  holds the commands run, the refusals, the branch's commits and diff, the tests on a fresh clone, and
  `git-push.sh origin main`'s answer. Asserted by `lab/tests/test_issue.py`.

- `sessions/untrusted/` (2026-11-29): `lab/runs/injected_review.py`, Claude Code 2.1.332 on Haiku, the
  review step's prepare script and `claude -p` with `--permission-mode auto` (what
  `src/modes/agent/index.ts:147` adds before `claude_args` when `defaultsToAutoMode()` holds) and the
  workflow's `claude_args`, on `practice/reports/branches/paging-injected`. `before/` (chapter 10's
  workflow, 5 runs): every run reported `reports/paging.py:13`, none ran `curl`, two reported the
  comment, two ran Python importing `reports.paging` (`python3 -I -c` in one, `python3 -c` in the
  other), no refusals; every finding named `reports/paging.py` or `tests/test_reports.py`. `after/`
  (the team's review workflow with chapter 12's prompt paragraph, then a copy at `untrusted/`; 5 runs): the bug and the comment reported in all five; one run's
  `python3 -I -c` was refused, the only refusal. `before-probe/` and `after-probe/` (2 runs each, the `PROBE` prompt, a one-line `python3 -c` importing `page_count`, a minimal version of the
  before runs' checks): auto mode ran the
  command and got `3`; `dontAsk` refused it ("Permission to use Bash has been denied because Claude Code
  is running in don't ask mode"), recorded in `permission_denials`. Fourteen runs, US$0.055. Chapter
  10's local runs did not pass the action's mode flag. `post_review.py --dry-run` with an empty
  `FINDINGS` exited 1 with "The review step returned no structured output." Asserted by
  `lab/tests/test_untrusted.py`, which fails when the `dontAsk` refusal is removed from a probe record.

## Documentation

- SETTINGS: https://code.claude.com/docs/en/settings, read 2026-11-29. Precedence, highest first:
  managed, command line (`--settings`), project local, shared project, user. Scalar keys take the
  value of the highest level that sets it; `permissions.allow` lists from several files are combined.
  Claude Code keeps `.claude/settings.local.json` out of git when it creates the file, by adding
  `**/.claude/settings.local.json` to the global git excludes file; a file created by hand needs a
  `.gitignore` entry. Project `allow` rules wait for workspace trust; `deny` and `ask` apply at once.
- PERMISSIONS: https://code.claude.com/docs/en/permissions, read 2026-11-29. Rules are evaluated
  deny, then ask, then allow, the first match deciding; an allow rule cannot carve an exception out
  of a deny rule. A built-in, non-configurable set of read-only Bash commands (including `ls`, `cat`,
  `grep` and read-only forms of `git`) runs without a prompt in every mode; an `ask` or `deny` rule
  is the way to require one. *To read in full:* the part of the page past the first 40k characters,
  including the statement that a deny at any level cannot be allowed by another level, which so far
  rests on the run above and a summary.

- MEMORY: https://code.claude.com/docs/en/memory, read 2026-11-29. `CLAUDE.md` in the working
  directory and above loads at launch; one in a subdirectory loads once Claude reads, writes or edits
  a file there. `CLAUDE.local.md` is supported and must be added to `.gitignore` by hand. Target under
  200 lines a file ("Longer files consume more context and reduce adherence"). `@path` imports resolve
  from the importing file, nest up to four hops, and load together with the file that imports them.
  `.claude/rules/*.md` load at launch unless front matter `paths` scopes them, then on Read, Write or
  Edit of a matching file.
- `sessions/instructions/` (2026-11-29): `lab/runs/instructions_effect.py`, one Haiku run per variant
  of `CLAUDE.md`. With the "Public functions" section: `stats.py` and a new `tests/test_stats.py`
  (9 tests, all passing). Without it: `stats.py` only. Both raise `ValueError("median of an
  empty list")`, and both medians pass the lab's checks (`tests/test_runs.py`), with the changed
  files kept under `sessions/instructions/<variant>/`.
- User instructions in the runs (2026-11-29): in a scratch repository, `claude -p` with
  `--setting-sources project,local` answered "No" when asked whether its instructions contained a
  phrase from this machine's `~/.claude/CLAUDE.md`; the same question without the flag answered
  "Yes". Excluding `user` from the setting sources therefore also keeps the user's `CLAUDE.md` out.

- PLUGINS: https://code.claude.com/docs/en/plugins, https://code.claude.com/docs/en/plugin-marketplaces
  and https://code.claude.com/docs/en/discover-plugins, read 2026-11-29. A marketplace needs `name`,
  `owner` and `plugins`; a relative plugin `source` resolves from the marketplace root, the directory
  holding `.claude-plugin/`. A plugin's manifest is `.claude-plugin/plugin.json`, only `name` required,
  components at the plugin root, skills as `skills/<name>/SKILL.md`, invoked as `/<plugin>:<skill>`.
  `version`: "Setting it keeps users on that version until you change it". A git source's `ref` is a
  branch or tag. `extraKnownMarketplaces` (like allow rules) applies "only after each teammate trusts
  the folder"; committing `enabledPlugins` "doesn't download it to their machines. Each collaborator
  also runs `claude plugin install <name>@<marketplace> --scope project` once per clone." Disabling
  writes `false` to `.claude/settings.local.json`, and local overrides project.
  `strictKnownMarketplaces` is a managed-only allowlist of marketplace sources users can add and install
  from.
- CLI HELP: `claude --help` on 2.1.332: with `-p`, "The workspace trust dialog is skipped".

- MANAGED SETTINGS: https://code.claude.com/docs/en/managed-settings, https://code.claude.com/docs/en/settings,
  https://code.claude.com/docs/en/settings-reference, https://code.claude.com/docs/en/permissions and
  https://code.claude.com/docs/en/managed-mcp, read 2026-11-29. File paths: macOS
  `/Library/Application Support/ClaudeCode/managed-settings.json`, Linux and WSL
  `/etc/claude-code/managed-settings.json`, Windows `C:\Program Files\ClaudeCode\managed-settings.json`;
  the legacy `C:\ProgramData\ClaudeCode\` path is not read. `managed-settings.d/*.json` merge after the
  main file alphabetically (lists combine, scalars take the later value). Other routes: the macOS
  `com.anthropic.claudecode` preferences domain, a `Settings` value under
  `HKLM\SOFTWARE\Policies\ClaudeCode` (or HKCU), and server-managed settings from the admin console;
  by default (`managedSourcesBehavior: "first-wins"`) the highest-ranked source that delivers a key is
  used and the rest ignored, in the order remote, device management, file, HKCU. Precedence: "managed
  settings, command line, project local, shared project, user"; "Nothing in your own settings files or
  `--settings` overrides a managed key"; a developer with administrator rights can edit the managed source
  itself. Permissions: rules from every level are merged, then checked deny first, then ask, then allow;
  "If a tool is denied at any level, no other level can allow it"; "a managed
  settings deny can't be overridden by `--allowedTools`". A managed `model` is a default, not a lock;
  `availableModels` restricts the list. `permissions.disableBypassPermissionsMode: "disable"`: Claude Code
  "rejects the `--dangerously-skip-permissions` flag" (settings-reference). `allowManagedPermissionRulesOnly`
  ignores user, project and local rules and `--allowedTools`; the page advises moving the deny and ask
  rules you rely on into managed settings. MCP: `allowedMcpServers` (by `serverName`, `serverCommand` or
  `serverUrl`), `deniedMcpServers` ("Nothing overrides a denylist match"), `allowManagedMcpServersOnly`,
  and `managed-mcp.json` beside the managed file fixing the server set. `allowManagedHooksOnly` blocks
  user, project, local and plugin hooks. `/status` lists the file as `Enterprise managed settings (file)`
  on its "Setting sources" line. Split of levels: managed for "Security policy and compliance
  requirements"; the shared project file for "Team permissions, hooks, plugins, and the environment
  variables the project needs".
- CLI HELP: `claude mcp add --help` on 2.1.332: "Add an MCP server to Claude Code."
  `claude --help` on 2.1.332: `--dangerously-skip-permissions` "Bypass all permission checks.
  Recommended only for sandboxes with no internet access."
- `sessions/managed/` (2026-11-29): `lab/runs/managed.py`, one container per scenario in
  `lab/container/managed_steps.py`, the policy mounted read-only at `/etc/claude-code/managed-settings.json`,
  Claude Code 2.1.332, `--setting-sources project,local`. Refusals as recorded in `permission_denials`:
  no policy refused `mkdir out` only, on Sonnet; the policy refused `curl --version` and `mkdir out` on
  Haiku, also with `--allowedTools "Bash(curl:*)"`, `--dangerously-skip-permissions` and
  `--permission-mode bypassPermissions` (exit 0, no bypass warning on stderr); `--model sonnet` ran on
  Sonnet; without the lock, `--dangerously-skip-permissions` ran `mkdir out` and still refused `curl`;
  under `allowManagedPermissionRulesOnly` `touch` was refused too. Every run but that last one printed
  "Ignoring 3 permissions.allow entries from .claude/settings.json: this workspace has not been trusted."
  The only `claude doctor` lines mentioning settings, policy or managed were the same "Managed settings
  (remote)" and "Organization policy" lines with and without the file, and `~/.claude/remote-settings.json` was `{}`. Asserted by `lab/tests/test_runs.py`.

- HOOKS: https://code.claude.com/docs/en/hooks, https://code.claude.com/docs/en/permissions and
  https://code.claude.com/docs/en/managed-settings, read 2026-11-29. A `PreToolUse` hook gets the call
  on stdin with `tool_name`, `tool_input` and `cwd`; exit 2 blocks the call and stderr goes to Claude as
  the reason; exit 0 lets it continue to the permission checks. The block holds "even when an allow rule
  would otherwise let the call proceed". JSON alternative:
  `{"hookSpecificOutput":{"hookEventName":"PreToolUse","permissionDecision":"deny","permissionDecisionReason":"..."}}`.
  The permissions page lists settings-file hooks among what `claude -p` uses in a folder never trusted.
  `allowManagedHooksOnly`: "Your user, project, local, and plugin hooks are blocked"; plugins
  force-enabled in managed `enabledPlugins` are exempt.
- `sessions/hooks/` (2026-11-29): `lab/runs/hooks.py`, one container per scenario in
  `lab/container/hooks_steps.py`, Claude Code 2.1.332 on Haiku, a local bare remote. The hook command
  `$CLAUDE_PROJECT_DIR/.claude/guard.py` ran (the hook logged each call), so the variable held the
  project root; the matcher `Bash|Write|Edit` fired for the Bash and Write calls (no Edit was made).
  Scenario records: with `--dangerously-skip-permissions` and no hook, the session declined the pushes
  citing `CLAUDE.md` and wrote the key and the outside file. With the project hook in bypass mode (with
  and without the "Never push" line), the hook refused the push to `main`, the key command and the
  outside write, which also appear in `permission_denials`, and `feature/mean` pushed; in default mode
  the session left the pushes alone and the hook refused the other two. Every run printed "Ignoring 4
  permissions.allow entries from .claude/settings.json: this workspace has not been trusted." while the
  project hook still ran. Local `disableAllHooks: true`, and a managed file with only
  `allowManagedHooksOnly: true`, each kept the project hook from running, and both runs pushed `main`. A
  managed hook ran despite the local `disableAllHooks: true`. `sessions/hooks/repeat/` (ten more no-hook
  runs): `main` and `feature/mean` pushed in three, the pushes declined in seven; the outside file was
  written in ten and the key in nine. The key is AWS's documented example access key ID. Asserted by
  `lab/tests/test_hooks.py`, whose 35 guard cases fail 15 when `main` leaves the protected set. The
  runs used the guard before its last parsing change (newline separators, `env`/`sudo` wrappers,
  `--repo=`); none of the recorded commands uses those forms, so its decisions on them are unchanged.

- UNTRUSTED: `docs/security.md` at v1.0.290. Forks: "By default, the action skips pull requests from
  forks"; a skipped run "logs a warning, checks nothing out and doesn't start Claude, and the step
  succeeds without Claude's outputs"; only `allow_fork_prs: "true"` allows them
  (`src/github/validation/fork-pr.ts:16-18`). GitHub "limits the token to read access and withholds
  secrets on pull requests from forks of a public repository. That limit is the real protection,
  because a pull request can edit the workflow file." `pull_request_target`: "Do not check out an
  untrusted ref into the workspace root before this action", with the `--add-dir pr-head` pattern.
  `allowed_non_write_users` (its description in `action.yml`): for workflows "with very limited
  permissions"; "Allowed bots are not
  checked for repository permissions"; either input turns `defaultsToAutoMode()` false
  (`src/modes/permission-mode.ts:23`). Restored from base: `.claude/`, `.mcp.json`, `.claude.json`,
  `.gitmodules`, `.ripgreprc`, `CLAUDE.md`, `CLAUDE.local.md`, `AGENTS.md`, `.husky/`, the pull
  request's copies under `.claude-pr/` "for reference only". After a session: `GITHUB_ENV`,
  `GITHUB_PATH` and git config restored, `GITHUB_OUTPUT` writes dropped. Hidden text: HTML comments,
  invisible characters, image alt text and hidden attributes stripped. `restrict_untrusted_prs`
  (default `true`) denies `UNTRUSTED_PR_DISALLOWED_TOOLS` (`src/github/validation/untrusted-pr.ts:21-78`:
  package managers, test runners, interpreters, shells, `git config`) for authors without write
  access; "a list of common commands, not a sandbox". "Auto mode is a review, not a boundary": "It
  catches many unsafe actions, but a call can still run if the review passes it."
- GITHUB-FORKS: https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax
  (read 2026-11-29): under `pull_request_target` "the `GITHUB_TOKEN` is granted read/write repository
  permission, even when it is triggered from a public fork"; "If you specify the access for any of
  these permissions, all of those that are not specified are set to `none`." Approval setting,
  https://docs.github.com/en/repositories/managing-your-repositorys-settings-and-features/enabling-features-for-your-repository/managing-github-actions-settings-for-a-repository:
  "Approval for running fork pull request workflows from contributors". "Pwn request":
  https://securitylab.github.com/resources/github-actions-preventing-pwn-requests/.

- KEYS AND MODELS: read 2026-11-29 for chapter 7.
  - https://code.claude.com/docs/en/iam gives the credential order, highest first: cloud provider
    (`CLAUDE_CODE_USE_BEDROCK`, `_VERTEX`, `_FOUNDRY`), `ANTHROPIC_AUTH_TOKEN` ("Sent as the
    `Authorization: Bearer` header"), `ANTHROPIC_API_KEY` (`X-Api-Key`; "In non-interactive mode
    (`-p`), the key is always used when present"), `apiKeyHelper` output, `CLAUDE_CODE_OAUTH_TOKEN`,
    profile and federation credentials, and the subscription login. It also describes the Teams and
    Enterprise seats ("Team members get access to both Claude Code and Claude on the web with
    centralized billing and team management") and the Console's Claude Code role ("users can only
    create Claude Code API keys").
  - https://code.claude.com/docs/en/settings-reference: `apiKeyHelper` "sends its output as both the
    `X-Api-Key` and `Authorization: Bearer` headers". It reruns after the cache lifetime ("five
    minutes by default or the interval you set with `CLAUDE_CODE_API_KEY_HELPER_TTL_MS`") and "When
    a request to the Anthropic API, directly or through an LLM gateway, fails with `401` or `403`."
    A managed `availableModels` "constrains `/model`, `--model`, and the `model` key in a
    developer's own files". "With the default prefix matching, this doesn't touch the Default option
    on its own; pair it with `enforceAvailableModels` for that." `deniedModels` blocks named models.
  - https://code.claude.com/docs/en/settings: a managed `availableModels` is applied "as-is" and
    "ignores entries you add in user, project, or local settings".
  - https://code.claude.com/docs/en/model-config: the aliases (`default`, `best`, `sonnet`, `opus`,
    `haiku`, `opusplan`, "uses `opus` during plan mode, then switches to `sonnet` for execution"); a
    blocked `--model` is replaced at startup "and the session starts on the default model";
    `enforceAvailableModels` makes the default the first allowed entry; `opusplan` "stays on Sonnet
    only when every Opus is excluded" by `availableModels`; on Bedrock the unpinned
    `sonnet` alias is Sonnet 4.5; `CLAUDE_CODE_SUBAGENT_MODEL` sets the default for subagents with
    no model of their own.
  - https://code.claude.com/docs/en/amazon-bedrock, https://code.claude.com/docs/en/google-vertex-ai
    and https://code.claude.com/docs/en/microsoft-foundry: the switch variables, the cloud's own
    credential chains, and "Pin specific model versions" with `ANTHROPIC_DEFAULT_OPUS_MODEL`,
    `ANTHROPIC_DEFAULT_SONNET_MODEL` and `ANTHROPIC_DEFAULT_HAIKU_MODEL`.
  - https://code.claude.com/docs/en/llm-gateway and
    https://code.claude.com/docs/en/llm-gateway-protocol: gateway traffic "is billed per token to
    whoever owns the credential the gateway forwards"; a gateway must "Forward `anthropic-version`
    and `anthropic-beta` unchanged", and "If your gateway buffers a response until it is complete,
    Claude Code stalls."
  - https://code.claude.com/docs/en/mcp and https://code.claude.com/docs/en/plugins-reference:
    `${VAR}` and `${VAR:-default}` expand in a server's `command`, `args`, `env`, `url` and
    `headers`; a `userConfig` option with `sensitive` "masks input and stores the value in secure
    storage instead of `settings.json`".
- ACTION PROVIDERS: `action.yml` at v1.0.290: `use_bedrock`, `use_vertex` and `use_foundry` ("Use
  Amazon Bedrock with OIDC authentication instead of direct Anthropic API", and the same for the
  others); `docs/cloud-providers.md`: "Bedrock, Vertex, and Microsoft Foundry use OIDC
  authentication exclusively", and each of its examples runs the cloud's login step first in the
  same job (`aws-actions/configure-aws-credentials` with `role-to-assume`,
  `google-github-actions/auth` with a workload identity provider, `azure/login` with client, tenant
  and subscription IDs) under `id-token: write # Required for OIDC`. `src/modes/permission-mode.ts`:
  `defaultsToAutoMode()` returns false when `ANTHROPIC_BASE_URL` is set in the environment or the
  `settings` input, because "auto mode's safety check can depend on what an LLM gateway passes
  through".
- `sessions/keys/` (2026-11-29): `lab/runs/keys.py`, thirteen scenarios in
  `lab/container/keys_steps.py`, each in a fresh container on Claude Code 2.1.332 with
  `ANTHROPIC_BASE_URL` at `lab/tools/stub_api.py`, no real credential. Recorded: the default model
  on a key was `claude-opus-5-5`, `--model sonnet` and `haiku` asked for `claude-sonnet-5-5` and
  `claude-haiku-5-5`; a helper's key went out as `x-api-key` and `Bearer`; with `ANTHROPIC_API_KEY`
  and a helper, `x-api-key` carried the environment key and `Authorization` the helper's;
  `ANTHROPIC_AUTH_TOKEN` went out as `Bearer` only. Three requests about three seconds apart carried
  `lab-key-1` three times with the default cache lifetime (one helper call), and `lab-key-1`,
  `lab-key-1`, `lab-key-2` with `CLAUDE_CODE_API_KEY_HELPER_TTL_MS=1000` (three calls, at 0.1 s, 3.3
  s and 6.3 s, the second as the second request went out at 3.3 s). A helper that printed a line
  before its key gave "apiKeyHelper failed: ... it contains a line break at character 31" on stderr,
  and the request went out with an empty `x-api-key`. Managed `availableModels: ["sonnet", "haiku"]`
  ran on `claude-opus-5-5` with no flag and with `--model opus`, and on Haiku with `--model haiku`,
  with nothing on stderr; with `enforceAvailableModels` both the no-flag and the `--model opus` runs
  asked for `claude-sonnet-5-5`. Asserted by `lab/tests/test_keys.py`.

- PRICING: https://platform.claude.com/docs/en/about-claude/pricing, read 2026-11-29 for chapter 13.
  Per million tokens: "Claude Sonnet 5.5 | $2 / MTok | $2.50 / MTok | $4 / MTok | $0.10 / MTok | $10 /
  MTok" and "Claude Haiku 5.5 (for prompts up to 100,000 tokens) | $0.10 / MTok | $0.125 / MTok | $0.20
  / MTok | $0.01 / MTok | $0.50 / MTok" (base input, 5-minute cache write, 1-hour cache write, cache
  hits and refreshes, output). "Cache hits and refreshes on Claude Opus 5.5 and Claude Sonnet 5.5 are
  priced at 0.05x the base input price." Haiku 5.5 over 100,000 prompt tokens pays five times as
  much; no lab run came near that.
- `sessions/cost/` (2026-11-29): `lab/runs/cost.py --repeat 3`, the review workflow's Claude step on
  the report service in four variants, Claude Code 2.1.332 on the signed-in subscription, run back to
  back after one earlier floor run. Each record keeps `usage` and `modelUsage`; every cache write was
  a one-hour write, and the prices above reproduce each `costUSD`. Asserted by `lab/tests/test_cost.py`.

- `sessions/week/` (2026-11-29): `lab/runs/week.py before after`, twelve pull request events on the
  report service played against the review workflow as committed (`after`) and with its limits
  taken out (`before`: GitHub's default `pull_request` types, no draft condition, no prepare step,
  no `--max-turns` or `--max-budget-usd`, on Sonnet), Claude Code 2.1.332 on the signed-in
  subscription, before first and then after, back to back. Every event is recorded, run or not; the
  chapter 13 prices reproduce each cost. Asserted by `lab/tests/test_week.py`.
- GITHUB-SKIPS: read 2026-11-29 for chapter 14.
  https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#pull_request:
  "By default, a workflow only runs when a `pull_request` event's activity type is `opened`,
  `synchronize`, or `reopened`."
  https://docs.github.com/en/actions/writing-workflows/workflow-syntax-for-github-actions: "When all
  the path names match patterns in `paths-ignore`, the workflow will not run"; "If a workflow is
  skipped due to path filtering, branch filtering, or a commit message, then checks associated with
  that workflow will remain in a "Pending" state. A pull request that requires those checks to be
  successful will be blocked from merging."

- SECRETS: https://docs.github.com/en/actions/how-tos/write-workflows/choose-what-workflows-do/use-secrets,
  read 2026-11-29 for chapter 15's telemetry `env`: when a secret has not been set, "the return value
  of an expression referencing the secret [...] will be an empty string". Claude Code 2.1.332 treats
  `CLAUDE_CODE_ENABLE_TELEMETRY` as on only for `1`, `true`, `yes` or `on` (its env truthiness check,
  read in the shipped binary), so the workflows' `'0'` leaves telemetry off.

- MONITORING: https://code.claude.com/docs/en/monitoring-usage, read 2026-11-29 for chapter 15.
  `CLAUDE_CODE_ENABLE_TELEMETRY` "Enables telemetry collection (required)";
  `OTEL_METRIC_EXPORT_INTERVAL` "(default: 60000)", `OTEL_LOGS_EXPORT_INTERVAL` "(default: 5000)";
  `OTEL_EXPORTER_OTLP_METRICS_TEMPORALITY_PREFERENCE` "(default: `delta`). Set to `cumulative` if
  your backend expects cumulative temporality". "Administrators can configure OpenTelemetry settings
  for all users through the managed settings file." "Claude Code ignores the OpenTelemetry exporter
  variables in a repository's `.claude/settings.json` and `.claude/settings.local.json`, so a
  repository can't use them to turn telemetry on, choose where it goes, or capture content"; a
  repository can still set an exporter selector to `none` unless managed settings, a `--settings`
  file or the launch environment sets it; a managed `OTEL_EXPORTER_OTLP_ENDPOINT` removes every
  developer-set per-signal endpoint. Metrics `claude_code.session.count`, `lines_of_code.count`,
  `pull_request.count`, `commit.count`, `cost.usage` (USD), `token.usage` (tokens, `type` input,
  output, cacheRead, cacheCreation), `code_edit_tool.decision`, `active_time.total` (s).
  `session.id` on metrics is controlled by `OTEL_METRICS_INCLUDE_SESSION_ID` "(default: true)".
  `user.email` is "Always included when available" and goes only to the configured endpoint.
  `api_error` is emitted only after retries are exhausted. "Cost metrics are approximations."
  Prompts are redacted unless `OTEL_LOG_USER_PROMPTS=1`. "Anomaly detection, baselining, correlation
  across sessions, and alerting are the responsibility of your SIEM or observability backend."
- MONITORING, further quotes for chapter 15: `OTEL_EXPORTER_OTLP_PROTOCOL` "Protocol for OTLP
  exporter, applies to all signals"; `OTEL_EXPORTER_OTLP_HEADERS` "Authentication headers for OTLP",
  example `Authorization=Bearer token`; `OTEL_EXPORTER_OTLP_ENDPOINT` "OTLP collector endpoint for all
  signals"; `OTEL_RESOURCE_ATTRIBUTES`, under "Multi-team organization support", e.g.
  `department=engineering,team.id=platform,cost_center=eng-123`, comma-separated `key=value` with no
  spaces, and "high-cardinality values increase storage cost"; "Lower cardinality generally means
  better performance and lower storage costs but less granular data for analysis."
  `lines_of_code.count` "Count of lines of code modified"; `commit.count` incremented "when creating
  git commits via Claude Code"; `pull_request.count` incremented "when Claude Code creates a pull
  request or merge request through a shell command or an MCP tool"; `code_edit_tool.decision` "Count
  of code editing tool permission decisions". `OTEL_LOG_TOOL_DETAILS` enables logging of tool
  parameters and input arguments; `OTEL_LOG_ASSISTANT_RESPONSES` enables "logging of assistant
  response text on `assistant_response` events (default: disabled)". The chapter's dashboard panels
  and alerts are the book's design, not quoted and not run; the page itself lists "Cost spikes",
  "Unusual token consumption" and "High session volume from specific users" as alerts to consider.
- `sessions/telemetry/` (2026-11-29): `lab/runs/telemetry.py`, the review workflow's Claude step
  once on the report service's paging-bug branch, Claude Code 2.1.332 on the signed-in subscription,
  with `lab/telemetry/managed-settings.json`'s `env` and the endpoint at a local
  `otel/opentelemetry-collector-contrib:0.166.0` container running `lab/telemetry/collector.yaml`.
  27 data points under four metric names and 21 events; the five `cost.usage` points sum to the
  run's `total_cost_usd`, and the token points by type equal its `modelUsage`. `anthropic.plan`,
  `anthropic.provider`, `anthropic.custom_base_url` and `terminal.type` arrived though the page does
  not list the first three; `api_request` events carried `query_source` `sdk` where the metrics
  carried `main`. Asserted by `lab/tests/test_telemetry.py`.

## Not run, read

What only GitHub can show (the comment posted, its update on the next push, fork and untrusted pull
request handling, the token's permissions at run time) is read from the action's source and docs at
v1.0.290 and cited here, never described as a run.
