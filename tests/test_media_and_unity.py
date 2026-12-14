from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

SYSTEM_DIR = Path(__file__).resolve().parents[1] / "sistem"
sys.path.insert(0, str(SYSTEM_DIR))

from actions.unity_builder import run_unity_builder
from actions.youtube_stats import (
    _format_duration,
    _normalize_channel_ref,
    _parse_duration_seconds,
)


class UnityAndYouTubeTests(unittest.TestCase):
    def test_unity_plan_is_explicit_and_does_not_claim_editor_execution(self):
        result = json.loads(run_unity_builder({"action": "plan", "description": "Emir map"}))
        self.assertEqual(result["status"], "plan_ready")
        self.assertIn("çarpışmalar çalışıyor mu", result["validation"])

    def test_unity_generated_controller_matches_declared_2022_editor(self):
        with tempfile.TemporaryDirectory() as directory:
            result = json.loads(run_unity_builder({"action": "generate", "project_path": directory}))
            self.assertTrue(result["files_written"])
            version = Path(directory, "ProjectSettings", "ProjectVersion.txt").read_text(encoding="utf-8")
            controller = Path(directory, "Assets", "Scripts", "JarvisMarbleController.cs").read_text(encoding="utf-8")
            self.assertIn("2022.3.0f1", version)
            self.assertIn("body.drag", controller)
            self.assertIn("body.angularDrag", controller)
            self.assertNotIn("linearDamping", controller)

    def test_youtube_channel_reference_and_duration_helpers(self):
        self.assertEqual(_normalize_channel_ref("https://www.youtube.com/@emir"), ("forHandle", "@emir"))
        self.assertEqual(_normalize_channel_ref("UC1234567890123456789012"), ("id", "UC1234567890123456789012"))
        self.assertEqual(_parse_duration_seconds("PT1H2M3S"), 3723)
        self.assertEqual(_format_duration("PT1H2M3S"), "1s 2dk")


if __name__ == "__main__":
    unittest.main()
