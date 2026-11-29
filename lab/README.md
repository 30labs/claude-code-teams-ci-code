# Lab for One Setup, Whole Team

Every file a chapter builds, and the runs that check them.

- `team-repo/`: the files a team's repository carries (`.github/`, and from Part 1 on
  `.claude/` and `CLAUDE.md`).
- `practice/`: the practice repository the runs review. `base/` is `main`; each directory
  under `branches/` is one branch's tree.
  `practice/reports/` is a second one, a small report service, laid out the same way, with
  its own `.github/review-focus.toml`, for chapter 10.
- `marketplace/`: the team's plugin marketplace, with the `team-conventions` plugin.
- `container/`: a clean machine with one pinned Claude Code, and the steps chapters 4
  to 6 run inside it.
- `managed/`: chapter 5's managed settings files, mounted at the system path by
  `runs/managed.py`.
- `hooks/`: chapter 6's guard hook, its shared and managed settings, and the local file
  that switches project hooks off.
- `keys/`: chapter 7's key helpers and its two managed files that limit the models.
- `tools/stub_api.py`: chapter 7's stand-in for the Messages API, which records the
  credential headers and model of each request.
- `runs/`: scripts that run a chapter's setup and record its output under `../sessions/`.
- `tests/`: `uv run pytest -q` holds chapter excerpts to these files, every workflow to
  `actionlint` (on `PATH`, or named by `ACTIONLINT`) and each recorded run to what the
  chapter says about it.

`uv run python runs/review_step.py median-bug` runs the review workflow's Claude step
locally on the `median-bug` branch, on the signed-in Claude Code subscription; it never uses
`ANTHROPIC_API_KEY`. `uv run python runs/mention.py` does the same for the mention workflow:
it needs `bun` and network access to fetch the pinned action, whose own code
(`tools/tag_prompt.ts`) builds the prompt, and `tools/comment_server.py` records the comment
Claude would post.

The workflows themselves never use a subscription: on GitHub they read the organisation's
Console key from the `ANTHROPIC_API_KEY` secret.

`uv run python runs/review_step.py --repo reports --repeat 5 paging-bug` runs the prepare
step and the Claude step on a branch of the report service five times, and records each run
under `../sessions/review/`. `--without-focus` runs the same prompt without its focus.

`runs/marketplace.py`, `runs/managed.py` and `runs/hooks.py` need the image (`docker build -t teams-ci-lab:2.1.332 container`)
and a `CLAUDE_CODE_OAUTH_TOKEN` from `claude setup-token` in their environment, which they
pass to the container as a variable and never write down.

`uv run python runs/keys.py` runs chapter 7's scenarios in the same image against the stub,
with no token: it needs only Docker, and it spends nothing.

`uv run python runs/cost.py --repeat 3` records chapter 13's review runs with their token usage
under `../sessions/cost/`, on the signed-in subscription.

`uv run python runs/week.py` plays chapter 14's week of pull requests against the review workflow
with its limits taken out and as committed, and records every event under `../sessions/week/`, on
the signed-in subscription.

`uv run python runs/telemetry.py` starts an OpenTelemetry collector in a container, runs one
review session for chapter 15 with telemetry pointed at it, and records what the collector received
under `../sessions/telemetry/`, on the signed-in subscription. It needs Docker.
