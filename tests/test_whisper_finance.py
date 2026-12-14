from __future__ import annotations

import json
import sys
from pathlib import Path
from unittest.mock import patch

SYSTEM_DIR = Path(__file__).resolve().parents[1] / "sistem"
sys.path.insert(0, str(SYSTEM_DIR))

from actions.finance_coach import run_finance_coach
from actions.whisper_finance import record_finance_request, workspace_status


def test_finance_plan_is_recorded_in_golden_whisper_workspace(tmp_path):
    path = tmp_path / "golden_whisper_finance.json"
    with patch("actions.whisper_finance._path", return_value=path):
        result = run_finance_coach({
            "action": "income_plan",
            "target_monthly_income": 20000,
            "current_monthly_income": 5000,
            "available_hours_per_week": 10,
        })
        status = workspace_status()
    assert result["workspace"] == "Golden Whisper Finance"
    assert result["storage"] == "local_only"
    assert status["records"] == 1
    saved = json.loads(path.read_text(encoding="utf-8"))
    assert saved["workspace"] == "Golden Whisper Finance"
    assert saved["records"][0]["storage"] == "local_only"


def test_workspace_never_claims_remote_whisper_connection(tmp_path):
    path = tmp_path / "golden_whisper_finance.json"
    with patch("actions.whisper_finance._path", return_value=path):
        record_finance_request("budget", {"income": 1}, {"ok": True})
        status = workspace_status()
    assert status["remote_service"] is False
    assert "veri gönderilmez" in status["note"]
