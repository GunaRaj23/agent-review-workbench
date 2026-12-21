import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


class WorkflowTests(unittest.TestCase):
    def setUp(self):
        self.cwd = Path(__file__).resolve().parents[1]
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.db = Path(tmp.name) / "test.sqlite3"

    def call(self, *args, ok=True):
        result = subprocess.run([sys.executable, "-m", "workbench", "--db", str(self.db), *args],
                                cwd=self.cwd, capture_output=True, text=True)
        self.assertEqual(result.returncode, 0 if ok else 1, result.stderr)
        return json.loads(result.stdout) if ok else result.stderr

    def test_checkpoint_apply_and_idempotent_replay(self):
        p = self.call("propose", "a")
        self.assertEqual(p, self.call("propose", "a"))
        self.assertIn("decision required", self.call("resume", "a", ok=False))
        self.call("approve", "a")
        self.assertEqual(self.call("show")["draft"]["revision"], 0)
        first = self.call("resume", "a")
        self.assertEqual(first["state"], "applied")
        self.assertEqual(first, self.call("resume", "a"))
        self.assertEqual(self.call("show")["draft"], {"revision": 1, "body": p["body"]})

    def test_denial_never_writes_draft(self):
        self.call("propose", "a")
        self.call("deny", "a")
        self.assertEqual(self.call("resume", "a")["state"], "denied")
        self.assertIn("incompatible", self.call("approve", "a", ok=False))
        self.assertEqual(self.call("show")["draft"]["revision"], 0)

    def test_stale_approved_proposal_does_not_overwrite(self):
        for ident in ("a", "b"):
            self.call("propose", ident)
            self.call("approve", ident)
        self.call("resume", "a")
        self.assertEqual(self.call("resume", "b")["state"], "stale")
        self.assertEqual(self.call("show")["draft"]["revision"], 1)
