from __future__ import annotations

import json
import sys
from pathlib import Path
from unittest.mock import patch

SYSTEM_DIR = Path(__file__).resolve().parents[1] / "sistem"
sys.path.insert(0, str(SYSTEM_DIR))

import self_improvement as si


def test_detect_capabilities_reports_status_without_secret_values():
    with patch.object(si, "_module_available", side_effect=lambda name: name in {"google.genai", "cv2"}), \
         patch.object(si, "_ollama_available", return_value=True), \
         patch.object(si, "_key_present", return_value=False):
        result = si.detect_capabilities()
    assert result["ollama_text"]["status"] == "available_locally"
    assert result["gemini_live_voice"]["status"] == "partially_available"
    assert "GEMINI_API_KEY" in result["gemini_live_voice"]["checks"]
    assert all("value" not in item for item in result.values())


def test_queue_improvement_deduplicates_and_never_executes_code(tmp_path):
    queue_file = tmp_path / "improvement_queue.json"
    with patch.object(si, "_state_path", return_value=queue_file):
        first = si.queue_improvement("Yerel Türkçe ses", "İnternetsiz sesli kullanım", "high")
        second = si.queue_improvement("Yerel Türkçe ses", "Daha iyi cihaz bağımsızlığı", "normal")
    state = json.loads(queue_file.read_text(encoding="utf-8"))
    assert len(state["items"]) == 1
    assert second["title"] == first["title"]
    assert state["items"][0]["status"] == "proposed"
    assert "exec" not in queue_file.read_text(encoding="utf-8").lower()


def test_report_explicitly_states_safe_boundary():
    with patch.object(si, "detect_capabilities", return_value={
        "demo": {"label": "Demo", "status": "not_verified", "kind": "local", "checks": {}}
    }):
        report = si.improvement_report()
    assert "Demo: not_verified" in report
    assert "paket veya hesap işlemi kendiliğinden çalıştırılmaz" in report
