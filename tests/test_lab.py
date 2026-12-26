"""The runner must fail closed on partial results and only own its test project."""

import os
import subprocess
import unittest
from unittest.mock import patch

from bench.lab import database


class ProjectTests(unittest.TestCase):
    @patch.dict(os.environ)
    @patch("bench.lab.subprocess.run")
    def test_isolated_cleanup_on_startup_failure(self, call):
        call.side_effect = [subprocess.CalledProcessError(1, ["compose"]), None]
        with self.assertRaises(subprocess.CalledProcessError):
            with database("graph", "compose.neo4j.yaml", "NEO4J_PASSWORD"):
                self.fail("unhealthy database accepted")
        up, down = [entry.args[0] for entry in call.call_args_list]
        self.assertRegex(up[3], r"^tgl-[0-9a-f]{16}$")
        self.assertEqual(up[:6], down[:6])
        self.assertEqual(down[6:], ["down", "-v"])
        self.assertNotIn(os.environ["NEO4J_PASSWORD"], up)
