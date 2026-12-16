import tempfile
import unittest
from pathlib import Path

import plugins.youtube_automation as youtube


class YouTubeAutomationTests(unittest.TestCase):
    def test_project_package_and_missing_video_are_safe(self):
        with tempfile.TemporaryDirectory() as directory:
            original = youtube._state_file
            youtube._state_file = lambda: Path(directory) / "youtube.json"
            try:
                created = youtube.run({
                    "action": "create_project",
                    "topic": "E-ticarette ürün açıklaması nasıl iyileştirilir",
                })
                self.assertIn("YouTube projesi oluşturuldu", created)
                project_id = youtube._load()["projects"][0]["id"]

                prepared = youtube.run({"action": "generate_package", "project_id": project_id})
                self.assertIn("Önizleme gösterildi", prepared)
                project = youtube._load()["projects"][0]
                self.assertEqual(project["status"], "awaiting_preview")
                self.assertIn("script", project["package"])

                storyboard = youtube.run({"action": "storyboard", "project_id": project_id})
                self.assertIn("Storyboard", storyboard)
                project = youtube._load()["projects"][0]
                self.assertEqual(len(project["storyboard"]), 6)
                self.assertEqual(project["storyboard"][0]["duration"], 8)

                result = youtube.run({
                    "action": "upload",
                    "project_id": project_id,
                    "video_path": str(Path(directory) / "missing.mp4"),
                })
                self.assertIn("onayı istenmedi", result)
            finally:
                youtube._state_file = original

    def test_blocked_topic_is_not_created(self):
        with tempfile.TemporaryDirectory() as directory:
            original = youtube._state_file
            youtube._state_file = lambda: Path(directory) / "youtube.json"
            try:
                result = youtube.run({"action": "create_project", "topic": "kumar bahis tanıtımı"})
                self.assertIn("oluşturulmadı", result)
                self.assertEqual(youtube._load()["projects"], [])
            finally:
                youtube._state_file = original


if __name__ == "__main__":
    unittest.main()
