# Agent Review Workbench

A local prototype for letting an agent **suggest** a knowledge-base change without letting it publish one. The bundled scenario updates a fictional workshop's tool-loan policy. The agent is a deterministic fixture, not an LLM. It exercises the same read/propose boundary that a real model-backed planner would need; there is no live model integration.

## Run the demo

Python 3.10+; no dependencies, credentials, or network. Run from the repository root. Choose a new database filename if you want to replay the scenario from scratch.

```sh
python -m workbench --db juniper-demo.sqlite3 propose loan-policy
python -m workbench --db juniper-demo.sqlite3 show
python -m workbench --db juniper-demo.sqlite3 approve loan-policy
python -m workbench --db juniper-demo.sqlite3 resume loan-policy
python -m workbench --db juniper-demo.sqlite3 resume loan-policy
python -m workbench --db juniper-demo.sqlite3 show
```

The first `show` displays revision 0, the exact proposed text, and its source. Approval records the decision but leaves the draft unchanged. The first `resume` updates the local draft to revision 1. Running it again reports the existing result without a second edit. To exercise denial, start with a new database and use `deny` instead of `approve`.

## Design

```text
fixture planner → read draft + read policy → typed proposal → pending
                                              human approves → approved
                                              human denies   → denied
                                       resume approved → applied or stale
```

- The planner receives two read-only interfaces. It never receives a database handle or an apply tool.
- Stable proposal IDs deduplicate retries. Proposal text, evidence, and the draft revision are retained with the checkpoint for inspection when restarting.
- The human decision and application are separate operations. `resume` cannot apply a pending or denied proposal. An approved proposal with a mismatched draft revision becomes stale rather than replacing a newer edit.
- Draft updates and the applied marker share a single SQLite write transaction. A restart before commit can retry; after commit it can replay the recorded state without mutating the draft.
- This simulates a single-user local workflow. The CLI is an explicit review boundary, not identity verification or adversarial isolation. There is no publishing, remote action, real policy data, or claim that schema validity guarantees semantic fidelity.

## Test

```sh
python -m unittest discover -s tests -v
```

Tests start separate CLI processes against temporary databases and cover checkpoint persistence across restarts, duplicate proposals, pending approvals, denial, stale proposals, and idempotent application.
