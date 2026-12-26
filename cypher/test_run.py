"""Offline profile checks and opt-in tests against the isolated fixture graph."""

import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from cypher.run import compact_profile, connect, run


class RunnerTests(unittest.TestCase):
    def test_profile_leaf_omits_server_metadata(self):
        plan = compact_profile({
            "operatorType": "NodeByLabelScan@neo4j",
            "rows": 9,
            "dbHits": 10,
            "args": {"Details": "not exported", "EstimatedRows": 8.5},
        })
        self.assertEqual(plan, {
            "operator": "NodeByLabelScan",
            "children": [],
            "db_hits": 10,
            "rows": 9,
            "estimated_rows": 8.5,
        })

    def test_missing_password(self):
        with patch.dict(os.environ, {"NEO4J_PASSWORD": ""}):
            with self.assertRaisesRegex(ValueError, "NEO4J_PASSWORD"):
                connect()


@unittest.skipUnless(os.getenv("TGL_NEO4J_TESTS") == "1", "requires a disposable Neo4j instance")
class IntegrationTests(unittest.TestCase):
    def test_reload_and_reject_mismatched_event(self):
        fixtures = Path("tests/fixtures")
        events = fixtures / "events.csv"
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            first = run(events, out)
            self.assertEqual(first["graph"]["events"], 29)
            self.assertEqual(first["graph"]["users"], 27)
            for name in ("static", "strict", "day"):
                profile = out / "neo4j" / f"profile-{name}.json"
                self.assertEqual(json.loads(profile.read_text())["rows"], 1)
                self.assertEqual(
                    (out / "neo4j" / f"{name}.csv").read_bytes(),
                    (fixtures / "expected" / f"{name}.csv").read_bytes(),
                )

            # Same number of messages and users, different timestamp.
            changed = out / "modified.csv"
            changed.write_text(events.read_text().replace("1,1,2,1\n", "1,1,2,9\n", 1))
            with self.assertRaisesRegex(ValueError, "MESSAGE"):
                run(changed, out)
            repeated = run(events, out, profile=False)
            self.assertTrue(repeated["graph"]["reused"])
            self.assertEqual(repeated["graph"]["events"], 29)
            self.assertFalse(list((out / "neo4j").glob("profile-*.json")))
            for name in ("static", "strict", "day"):
                self.assertEqual(
                    (out / "neo4j" / f"{name}.csv").read_bytes(),
                    (fixtures / "expected" / f"{name}.csv").read_bytes(),
                )
