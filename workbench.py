"""Offline, human-reviewed knowledge base editing workflow."""

import argparse
from contextlib import closing
from dataclasses import dataclass
import json
import sqlite3
import sys

FACT = "At the fictional Juniper workshop, loaned tools are due after 14 days."
INITIAL = "Juniper workshop: the tool loan period is being confirmed."


@dataclass(frozen=True)
class Draft:
    revision: int
    text: str


@dataclass(frozen=True)
class Proposal:
    body: str
    evidence: str

    def __post_init__(self):
        if not isinstance(self.body, str) or not self.body.strip() or len(self.body) > 800:
            raise ValueError("Invalid proposed draft")
        if self.evidence != FACT:
            raise ValueError("Proposal does not cite the authorized reference")


class ReadTools:
    """The complete read-only tool surface the fixture agent receives."""

    def __init__(self, draft):
        self._draft = draft

    def read_draft(self):
        return self._draft

    def read_policy(self):
        return FACT


def fixture_agent(tools):
    draft = tools.read_draft()
    fact = tools.read_policy()
    return Proposal(fact if draft.text == INITIAL else draft.text, fact)


def connect(path):
    db = sqlite3.connect(path, isolation_level=None)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys = ON")
    db.executescript("""
       CREATE TABLE IF NOT EXISTS draft (
          id INTEGER PRIMARY KEY CHECK(id=1), revision INTEGER NOT NULL, body TEXT NOT NULL
       );
       CREATE TABLE IF NOT EXISTS proposals (
          id TEXT PRIMARY KEY, base_revision INTEGER NOT NULL, body TEXT NOT NULL,
          evidence TEXT NOT NULL, state TEXT NOT NULL
          CHECK(state IN ('pending','approved','denied','applied','stale'))
       );
    """)
    db.execute("INSERT OR IGNORE INTO draft VALUES (1, 0, ?)", (INITIAL,))
    return db


def operate(db, command, ident=None):
    # IMMEDIATE serializes writers before reading the current revision and state.
    db.execute("BEGIN IMMEDIATE")
    try:
        result = transition(db, command, ident)
        db.execute("COMMIT")
        return result
    except BaseException:
        db.execute("ROLLBACK")
        raise


def transition(db, command, ident):
    current = db.execute("SELECT revision,body FROM draft WHERE id=1").fetchone()
    if command == "show":
        return {"draft": dict(current), "proposals": [
            dict(r) for r in db.execute("SELECT * FROM proposals ORDER BY id")
        ]}
    row = db.execute("SELECT * FROM proposals WHERE id=?", (ident,)).fetchone()
    if command == "propose" and row is None:
        proposal = fixture_agent(ReadTools(Draft(current["revision"], current["body"])))
        db.execute("INSERT INTO proposals VALUES (?, ?, ?, ?, 'pending')",
                   (ident, current["revision"], proposal.body, proposal.evidence))
    elif row is None:
        raise ValueError("Unknown proposal")
    elif command in ("approve", "deny"):
        target = "approved" if command == "approve" else "denied"
        if row["state"] == "pending":
            db.execute("UPDATE proposals SET state=? WHERE id=?", (target, ident))
        elif row["state"] != target and not (command == "approve" and row["state"] in ("stale", "applied")):
            raise ValueError("Proposal already has an incompatible decision")
    elif command == "resume":
        if row["state"] == "pending":
            raise ValueError("Human decision required")
        if row["state"] == "approved":
            stale = row["base_revision"] != current["revision"]
            if not stale:
                db.execute("UPDATE draft SET body=?, revision=revision+1 WHERE id=1", (row["body"],))
            db.execute("UPDATE proposals SET state=? WHERE id=?", ("stale" if stale else "applied", ident))
    return dict(db.execute("SELECT * FROM proposals WHERE id=?", (ident,)).fetchone())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", default="workbench.sqlite3")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("show")
    for verb in ("propose", "approve", "deny", "resume"):
        sub.add_parser(verb).add_argument("proposal_id")
    args = parser.parse_args()
    ident = getattr(args, "proposal_id", None)
    if ident is not None and (not ident.strip() or len(ident) > 64):
        parser.error("Proposal ID must contain 1–64 characters")
    try:
        with closing(connect(args.db)) as db:
            print(json.dumps(operate(db, args.command, ident), indent=2))
    except (ValueError, sqlite3.Error) as exc:
        print(str(exc), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
