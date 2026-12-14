from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

SYSTEM_DIR = Path(__file__).resolve().parents[1] / "sistem"
sys.path.insert(0, str(SYSTEM_DIR))

from actions.creator_pipeline import run_creator_pipeline
from actions.growth_tools import GROWTH_TOOL_NAMES, execute_growth_tool


class CreatorPipelineTests(unittest.TestCase):
    def test_plan_is_explicit_about_external_dependencies(self):
        result = json.loads(run_creator_pipeline({"action": "plan", "topic": "uzay parkuru"}))
        self.assertEqual(result["status"], "plan_ready")
        self.assertIn("YouTube OAuth for upload", result["external_dependencies"])
        self.assertIn("explicit_publish_approval", result["steps"])

    def test_unity_project_writes_inspectable_files_and_result(self):
        with tempfile.TemporaryDirectory() as directory:
            result = json.loads(run_creator_pipeline({
                "action": "unity_project", "run_id": "test-run",
                "output_dir": directory, "topic": "test parkuru",
            }))
            self.assertEqual(result["status"], "unity_prepared")
            project = Path(directory, "test-run", "unity_project")
            self.assertTrue((project / "ProjectSettings" / "ProjectVersion.txt").exists())
            self.assertTrue((project / "Assets" / "Editor" / "JarvisSceneBuilder.cs").exists())
            self.assertTrue(Path(directory, "test-run", "pipeline_result.json").exists())

    def test_draft_never_claims_upload_without_video_and_oauth(self):
        with tempfile.TemporaryDirectory() as directory:
            result = json.loads(run_creator_pipeline({
                "action": "youtube_draft", "run_id": "draft-run",
                "output_dir": directory, "title": "Deneme videosu",
            }))
            self.assertEqual(result["status"], "draft_waiting_for_video")
            self.assertFalse(result["youtube"]["uploaded"])
            self.assertFalse(result["youtube"]["published"])
            self.assertTrue(Path(result["manifest"]).exists())
            self.assertTrue(Path(result["thumbnail"]["path"]).exists())

    def test_tool_is_registered(self):
        self.assertIn("creator_pipeline", GROWTH_TOOL_NAMES)
        result = json.loads(execute_growth_tool("creator_pipeline", {"action": "plan"}))
        self.assertEqual(result["status"], "plan_ready")


if __name__ == "__main__":
    unittest.main()
