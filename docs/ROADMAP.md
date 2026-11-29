# The long-term goal

Where Aegis is going: from ten agents in one running repository today, to a family of repositories and about twenty-two agents that a client can run on their own systems. All ten repositories of the family exist on GitHub. Four of them hold working code, one holds the shared checks, and five hold only their name so far.

| | Today | The goal |
|---|---|---|
| Repositories | 10 on GitHub: the war room runs incidents; `aegis-web`, `aegis-deploy` and `aegis-infra` give sign-in and a cluster; `aegis-pipelines` has the shared checks; five are placeholders | 10, plus one private configuration repository per client |
| Agents | 10 | 22, in seven squads |
| Branches | Gitflow (`main` and `develop`) in `aegis-war-room` only; `main` and short-lived branches in the other nine | Gitflow in each repository once it has releases to steady |
| How agents talk | function calls inside one process | separate services speaking open protocols (A2A between agents, MCP to tools) |
| Where it runs | your laptop | Kubernetes, deployed by GitOps |

This document is the what and the when. The how is in [`BLUEPRINT.md`](BLUEPRINT.md): what must exist first, the folder layout of every repository, where each of today's files ends up, and how you know each step is finished.

One rule keeps this honest: **a repository or an agent is added only when its trigger is met.** Each one costs something to run, to secure and to explain. The tables below give the trigger for every one.

## The picture

```mermaid
flowchart TB
    subgraph People
        web[Screen and voice]
        chat[Slack or Teams]
    end
    subgraph Core["aegis-war-room (the orchestrator)"]
        flow[Incident flow and go / no-go]
        audit[Audit log]
    end
    subgraph Agents["aegis-agents (seven squads)"]
        detect[Detect] --> investigate[Investigate] --> decide[Decide] --> act[Act]
        communicate[Communicate]
        learn[Learn]
    end
    subgraph Guard["aegis-guard"]
        defender[Defender and policy]
        codeguard[Code Guard, Patch, Red Team, Compliance]
    end
    subgraph Connectors["aegis-connectors (MCP servers)"]
        read[Read-only: metrics, logs, traces, changes]
        write[Write: the approved action only]
    end
    systems[(The client's systems)]
    models[(Azure, Bedrock, Vertex or offline rules)]

    People <--> Core
    Core <--> Agents
    Agents --> read --> systems
    decide --> defender --> flow
    act --> write --> systems
    Agents <--> models
    codeguard -. scans every repository .-> Core
```

## The repositories

All ten exist on GitHub. A placeholder holds only a README until its trigger is met; then its code moves in.

| # | Repository | What lives there | Today, and when the rest moves in |
|---|---|---|---|
| 1 | `aegis-war-room` | The orchestrator: incident flow, go / no-go, API, audit log. Today it also holds every agent, the screen and the voices | Working code |
| 2 | `aegis-web` | The console: a Next.js app where people sign in once through Keycloak, and an admin invites people on the People page and decides who can change things and who can only look. The war-room screen and voice move here later | Working code: sign-in and People. The screen moves in when a second front end appears (a Slack or Teams app), or someone works on the screen full time |
| 3 | `aegis-deploy` | What Argo CD installs on the Aegis clusters, and in the end the one place that says which version of everything runs where | Working code: Keycloak on your own machine (Docker Compose, realm `aegis`, groups `admin` and `read`) and a script that creates users from a file. Charts and environments come when Aegis first runs on a shared cluster |
| 4 | `aegis-infra` | Creates a Kubernetes cluster and puts Argo CD on it, with OpenTofu and Terragrunt: kind on a laptop, bare metal (Talos), AKS, GKE or EKS | Working code |
| 5 | `aegis-contracts` | The shapes agents exchange (finding, plan, verdict, decision), the model toggle, telemetry. The shared library every agent uses | Placeholder. Code moves in when agents move out of the core repository |
| 6 | `aegis-agents` | The agents, grouped by squad, each released on its own | Placeholder. Code moves in when a second person or team writes agents |
| 7 | `aegis-connectors` | One MCP server per outside system: Prometheus, logs, Kubernetes, Argo CD, Datadog, PagerDuty, Slack. Read and write servers are separate | Placeholder. Code moves in when the third connector is written |
| 8 | `aegis-guard` | The defender's policy engine and policy packs, Code Guard, the Patch agent, the red-team drill, compliance evidence | Placeholder. Code moves in when a second product (Argus, for example) wants the same guard |
| 9 | `aegis-pipelines` | The CI and security workflows, written once for every repository to call | Working code, released as `v0.1.0` |
| 10 | `aegis-evals` | Recorded incidents and scoring: which model and which prompt handle them best. Blocks a release that scores worse | Placeholder. Code moves in when the second cloud model is in real use |
| + | `aegis-config-<client>` (private) | One client's runbooks, policy, voices and connector settings. Mounted at run time | Not created. Comes with the first client. Their data never enters the public code |

### In what order

| Phase | When | Repositories | Agents |
|---|---|---|---|
| 0. Hackathon | Done | 1 | 10 |
| 1. First hosted demo | A client can open it in a browser. Under way: sign-in, Keycloak and the cluster exist; the war room is not deployed yet | 4: add `aegis-web`, `aegis-deploy`, `aegis-infra` | 15 |
| 2. Platform | Agents run as separate services | 9: add contracts, agents, connectors, guard, pipelines | 18 |
| 3. Product | A paying client | 10 plus client config: add `aegis-evals` | 22 |

## Branches and releases

What is true today:

- **Only `aegis-war-room` uses Gitflow.** It is the only repository with a `develop` branch. The other nine have `main` and short-lived branches merged by pull request.
- **Only `aegis-pipelines` has a release tag** (`v0.1.0`). No other repository tags its merges yet, `aegis-war-room` included.
- **Each repository has one ruleset, on `main`:** changes only by pull request with one approval, and no force pushes or deletion. No ruleset requires status checks, so a red `ci` or `security` run does not block a merge by itself. `develop` in `aegis-war-room` has no protection.

The Gitflow below is how `aegis-war-room` works, and what each repository moves to once it has releases to steady:

| Branch | What it holds | Starts from | Merges into | Deploys to |
|---|---|---|---|---|
| `main` | Released code only. Each release is meant to be tagged (`v1.4.0`); none is yet | | | Production |
| `develop` | The next release. Always passes CI | | | The dev environment, on every merge |
| `feature/<name>` | One piece of work | `develop` | `develop`, by pull request | |
| `release/<version>` | A release being steadied. Fixes only, no new features | `develop` | `main` (then tagged), and back into `develop` | Staging |
| `hotfix/<name>` | An urgent fix to what is live | `main` | `main` (then tagged), and back into `develop` | Production |

The rules:

1. Every change to `main` is a pull request with one approval; the ruleset enforces this. On `develop` it is a habit, not a rule.
2. Where a repository has `ci` and `security` workflows, they run on every pull request and should be green before merging. Making them required checks in the rulesets is still to do.
3. In `aegis-war-room`, `.github/CODEOWNERS` names the owner for the policy file, the security code and the pipelines. The rulesets do not require a code-owner review yet.
4. Versions follow semantic versioning: breaking change, new feature, fix.
5. In `aegis-war-room`, Dependabot opens its pull requests against `develop`. A security fix for something already live goes through a `hotfix/` branch.

### How the repositories will stay in step

- Each repository releases on its own. A tag on `main` builds a versioned image or package.
- `aegis-deploy` pins the version of each piece per environment. Promoting from dev to staging to production is a pull request there, and rolling back is reverting it.
- Every agent says which version of `aegis-contracts` it speaks. The orchestrator refuses an agent that speaks a version it does not know.

## The agents: 10 today, 22 at the goal

Each agent has one job. "Today" means it is in this repository and tested.

| Squad | Agent | Its one job | Phase |
|---|---|---|---|
| **Detect** | Watch | Notices trouble across many alerts, merges duplicates, opens one incident | 1 |
| | Triage | How bad is it, and which service is hurt? | Today |
| **Investigate** | Metrics | What do the numbers say? | 1 (today's Signals, split in three) |
| | Logs | What do the logs say? Quarantines text aimed at the AI | 1 |
| | Traces | Where does the time or the error come from? | 1 |
| | Changes | What changed just before? | Today |
| | Topology | What depends on the broken service? How far can this spread? | 2 |
| | Knowledge | Which runbook fits, and has this happened before? | Today as Runbook; past incidents in 2 |
| **Decide** | Planner | The root cause and one proposed action | Today |
| | Challenger | Argues against the plan. The planner must answer before the defender sees it | 2 |
| **Guard** | Defender | Checks the plan against fixed rules. Never a model | Today |
| | Code Guard | Scans every repository for vulnerabilities | Today |
| | Patch | Turns a scanner finding into a fix pull request. A human merges it | 2 |
| | Red Team | Invents new attacks every night. The ones that work become new drills | 3 |
| | Compliance | Collects the evidence an auditor asks for: who approved what, which checks ran | 3 |
| **Act** | Executor | Runs the approved action and nothing else | Today |
| | Verifier | Did it really recover? Raises the alarm if it gets worse | Today |
| **Communicate** | Briefer | The voice. Answers questions about the incident, not only reads the briefing | 1 |
| | Comms | Sends the approved update to Slack, Teams or the status page | 1 |
| | Scribe | Writes the postmortem draft | Today |
| **Learn** | Coach | After each incident, proposes a new alert, runbook or policy as a pull request | 3 |
| | Evaluator | Replays recorded incidents against every model and prompt change | 3 |

The human seats grow too:

| Seat | Their job | Phase |
|---|---|---|
| Incident commander | Go or no-go | Today |
| Service owner | Receives what the agents hand over | 1 |
| Second approver | A second go for any action rated medium risk or higher | 2 |

### Before an agent is added

It needs all six: one job; an answer with a fixed shape; its own identity with only the access that job needs; a test set that shows the incident goes better with it than without; offline rules to fall back to; a station on the screen. An agent that cannot show it helps is not added. Every agent is one more cost, one more delay and one more thing that can fail.

## How the ecosystem works

One incident, at the goal:

1. An alert arrives. **Watch** sees it belongs with two others and opens one incident. **Triage** rates it.
2. The **Investigate** squad works side by side. Each agent reads through a read-only connector. None of them can change anything.
3. **Planner** proposes one action from the allowed list. **Challenger** argues against it. The plan that survives goes on.
4. **Defender** checks the plan against the client's policy. Blocked plans go back once, then to a human.
5. **Briefer** tells the incident commander, by voice or in chat. For a risky action, a second approver is asked as well.
6. On go, **Executor** runs exactly the approved action through the one write connector it alone may use. **Verifier** watches the numbers.
7. **Comms** sends the approved update. **Scribe** drafts the postmortem. **Compliance** files the evidence.
8. Overnight, **Coach** proposes what would have caught this sooner, **Red Team** attacks the defences, and **Evaluator** replays the incident against any new model before it is released.

### How the pieces talk

| Between | Today | At the goal |
|---|---|---|
| Orchestrator and agents | Function calls in one process, sharing typed data | Each squad is its own service. They speak A2A, the open agent-to-agent standard |
| Agents and outside systems | Python functions in `aegis/connectors/` | MCP servers from `aegis-connectors`. Read-only for investigators, one write server for the executor |
| Agents and AI models | `aegis/brain.py` and `config/models.yaml` | The same toggle, plus a model and a spending limit per agent: a small model for triage, a strong one for planning |
| Who is who | One process, one identity | Every agent has its own identity. Messages are signed. Unknown agents are refused |
| The record | A chained log file on disk | The same chain, written to storage that cannot be edited |
| Seeing inside | The strips on screen | One OpenTelemetry trace per incident and one span per agent step, with cost, speed and test scores on dashboards |

## What stays true at any size

These are the reasons to trust it. No phase is allowed to weaken them.

1. Nothing changes without a human go, tied to the exact plan.
2. Agents choose from an allowed list. They never write their own commands.
3. The defender is rules, not a model.
4. Untrusted text is quarantined before any model reads it.
5. Every step is in the audit log.
6. It works with no cloud: every agent has offline rules.
7. The model and the cloud are settings, never code.

## Decisions still open

| Decision | The options |
|---|---|
| The shared library | A new `aegis-contracts`, or grow `agent-harness-sdk` so Argus and Aegis stand on one foundation |
| GitHub's default branch | Keep `main` (visitors see released code), or `develop` (pull requests target it without thinking) |
| Agents as services | One service per squad (cheaper, simpler) or one per agent (stronger isolation). Decide in phase 2 with real load |
| Licence | Keep everything MIT, or keep `aegis-guard` and the client configuration private |
