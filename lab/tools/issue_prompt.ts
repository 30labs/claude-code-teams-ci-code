// Build the prompt and branch name claude-code-action's tag mode
// uses for an issue given the trigger label, with the action's
// own code.
//
// Usage: bun run issue_prompt.ts <action checkout> < event.json
//
// event.json describes the issue, the label and the workflow's
// branch inputs (see runs/issue_fix.py). Prints {"branch",
// "prompt", "user_request"} as JSON.

const actionDir = process.argv[2];
if (!actionDir) {
  console.error("usage: bun run issue_prompt.ts <action checkout>");
  process.exit(2);
}

const event = JSON.parse(await Bun.stdin.text());

// The prompt names the git wrappers under the action's path, so
// the caller passes the directory the run will really use.
process.env.GITHUB_ACTION_PATH = event.action_path;
process.env.GITHUB_RUN_ID = "$RUN_ID";

const prompt = await import(`${actionDir}/src/create-prompt/index.ts`);
const template = await import(`${actionDir}/src/utils/branch-template.ts`);

// What setupBranch passes generateBranchName for an issue
// (src/github/operations/branch.ts).
const branch = template.generateBranchName(
  event.branch_name_template,
  event.branch_prefix,
  "issue",
  event.number,
  event.base_sha,
  event.label,
  event.title,
);

const [owner, repo] = event.repository.split("/");
const context = {
  runId: "$RUN_ID",
  eventName: "issues",
  eventAction: "labeled",
  repository: {
    owner,
    repo,
    full_name: event.repository,
    default_branch: event.base,
  },
  actor: event.labeller,
  payload: {
    action: "labeled",
    label: { name: event.label },
    issue: {
      number: event.number,
      title: event.title,
      body: event.body,
      user: { login: event.author, id: 1 },
      created_at: event.created_at,
    },
  },
  entityNumber: event.number,
  isPR: false,
  inputs: {
    prompt: "",
    triggerPhrase: "@claude",
    assigneeTrigger: "",
    labelTrigger: event.label,
    branchPrefix: event.branch_prefix,
    branchNameTemplate: event.branch_name_template,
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

const githubData = {
  contextData: {
    title: event.title,
    body: event.body,
    author: { login: event.author },
    state: "OPEN",
    labels: { nodes: [{ name: event.label }] },
    createdAt: event.created_at,
    comments: { nodes: [] },
  },
  comments: [],
  changedFiles: [],
  changedFilesWithSHA: [],
  imageUrlMap: new Map(),
};

const prepared = prompt.prepareContext(
  context,
  "$COMMENT_ID",
  event.base,
  branch,
);
const text = prompt.generatePrompt(prepared, githubData, false, "tag");
const request = prompt.extractUserRequestFromContext(
  prepared,
  githubData,
);
console.log(JSON.stringify({ branch, prompt: text, user_request: request }));
