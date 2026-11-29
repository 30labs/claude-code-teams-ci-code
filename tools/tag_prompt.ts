// Build the prompt claude-code-action's tag mode gives Claude for a
// pull request comment, with the action's own code.
//
// Usage: bun run tag_prompt.ts <action checkout> < event.json
//
// event.json describes the pull request and the comment (see
// runs/mention.py). Prints {"prompt", "user_request"} as JSON: the
// two text blocks of the first message the action sends.

const actionDir = process.argv[2];
if (!actionDir) {
  console.error("usage: bun run tag_prompt.ts <action checkout>");
  process.exit(2);
}

const event = JSON.parse(await Bun.stdin.text());

// The prompt names these; the runner sets them. Placeholders keep
// machine paths out of the recorded prompt.
process.env.GITHUB_ACTION_PATH = "$ACTION_PATH";
process.env.GITHUB_RUN_ID = "$RUN_ID";

const prompt = await import(`${actionDir}/src/create-prompt/index.ts`);

const [owner, repo] = event.repository.split("/");
const context = {
  runId: "$RUN_ID",
  eventName: "issue_comment",
  eventAction: "created",
  repository: {
    owner,
    repo,
    full_name: event.repository,
    default_branch: event.base,
  },
  actor: event.commenter,
  payload: {
    action: "created",
    issue: {
      number: event.number,
      title: event.title,
      body: event.body,
      user: { login: event.author, id: 1 },
      pull_request: {},
    },
    comment: {
      id: 2,
      body: event.comment,
      user: { login: event.commenter, id: 3 },
      created_at: event.created_at,
      updated_at: event.created_at,
    },
  },
  entityNumber: event.number,
  isPR: true,
  inputs: {
    prompt: "",
    triggerPhrase: event.trigger_phrase,
    assigneeTrigger: "",
    labelTrigger: "claude",
    branchPrefix: "claude/",
    useStickyComment: false,
    classifyInlineComments: true,
    useCommitSigning: false,
    sshSigningKey: "",
    botId: "0",
    botName: "claude[bot]",
    allowedBots: "",
    allowedNonWriteUsers: "",
    trackProgress: false,
    includeFixLinks: true,
    includeCommentsByActor: "",
    excludeCommentsByActor: "",
  },
};

const files = event.files.map((f: Record<string, unknown>) => ({
  path: f.path,
  additions: f.additions,
  deletions: f.deletions,
  changeType: "MODIFIED",
}));
const githubData = {
  contextData: {
    title: event.title,
    body: event.body,
    author: { login: event.author },
    state: "OPEN",
    labels: { nodes: [] },
    createdAt: event.created_at,
    additions: event.additions,
    deletions: event.deletions,
    baseRefName: event.base,
    headRefName: event.head,
    headRefOid: event.head_sha,
    isCrossRepository: false,
    commits: { totalCount: 1, nodes: [] },
    files: { nodes: files },
    comments: { nodes: [] },
    reviews: { nodes: [] },
  },
  comments: [],
  changedFiles: files,
  changedFilesWithSHA: files.map((f: Record<string, unknown>) => ({
    ...f,
    sha: event.head_sha,
  })),
  reviewData: { nodes: [] },
  imageUrlMap: new Map(),
};

// An open pull request: the action works on its own
// branch, so there is no claude/ branch, and the base is the
// pull request's base (src/github/operations/branch.ts).
const prepared = prompt.prepareContext(
  context,
  "$COMMENT_ID",
  event.base,
  undefined,
);
const text = prompt.generatePrompt(prepared, githubData, false, "tag");
const request = prompt.extractUserRequestFromContext(
  prepared,
  githubData,
);
console.log(JSON.stringify({ prompt: text, user_request: request }));
