import json
from pathlib import Path
import subprocess
import sys
import unittest


class ReleaseTests(unittest.TestCase):
    def invoke(self, *flags):
        return subprocess.run([sys.executable, "verify_release.py", *flags],
                              cwd=Path(__file__).resolve().parent, text=True, timeout=10, capture_output=True)

    def test_healthy_release_promotion(self):
        run = self.invoke("--require-promotion")
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertEqual(json.loads(run.stdout), {"candidate_http_status": 200, "active_build": "candidate", "decision": "promoted"})

    def test_unhealthy_candidate_blocks_pipeline_and_keeps_stable(self):
        run = self.invoke("--simulate-unhealthy", "--require-promotion")
        self.assertEqual(run.returncode, 1, run.stderr)
        self.assertEqual(json.loads(run.stdout), {"candidate_http_status": 503, "stable_http_status": 200,
                         "active_build": "stable", "decision": "candidate_rejected_rollback_verified"})


if __name__ == "__main__":
    unittest.main()
