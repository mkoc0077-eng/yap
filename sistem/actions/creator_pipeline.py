"""JARVIS creator pipeline: Unity project -> local video package -> YouTube draft manifest.

This module never claims that an external upload or Unity execution happened unless the
underlying command returned success. It creates inspectable local artifacts and a clear
state machine for the remaining account/editor steps.
"""
from __future__ import annotations

import json
import shutil
import subprocess
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from app_paths import data_path
from actions.unity_builder import run_unity_builder


PIPELINE_VERSION = "1.0"


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _safe_text(value: Any, limit: int = 5000) -> str:
    return str(value or "").strip()[:limit]


def _output_root(args: dict[str, Any]) -> Path:
    raw = _safe_text(args.get("output_dir"))
    root = Path(raw).expanduser().resolve() if raw else data_path("creator_runs")
    root.mkdir(parents=True, exist_ok=True)
    return root


def _metadata(args: dict[str, Any]) -> dict[str, Any]:
    topic = _safe_text(args.get("topic"), 180) or "JARVIS ile oluşturulan Unity haritası"
    game = _safe_text(args.get("game_name"), 120) or "JARVIS Unity Projesi"
    audience = _safe_text(args.get("audience"), 180) or "Unity ve oyun geliştirme ile ilgilenenler"
    title = _safe_text(args.get("title"), 100) or f"{game}: {topic}"
    description = _safe_text(args.get("description"), 4000) or (
        f"Bu videoda {game} içinde hazırlanan {topic} gösteriliyor. "
        "Harita ve içerik JARVIS üretim hattında oluşturulmuştur.\n\n"
        f"Hedef kitle: {audience}\n"
        "Not: Oyun ve kayıt sonuçları kullanılan Unity sürümüne göre değişebilir."
    )
    tags = args.get("tags") or ["Unity", "oyun geliştirme", "Türkçe", "JARVIS"]
    if isinstance(tags, str):
        tags = [item.strip() for item in tags.split(",") if item.strip()]
    return {"title": title, "description": description, "tags": list(tags)[:30], "category": "Gaming"}


def _make_thumbnail(path: Path, title: str) -> dict[str, Any]:
    try:
        from PIL import Image, ImageDraw, ImageFont
    except ImportError:
        return {"status": "dependency_missing", "path": str(path), "dependency": "Pillow"}
    image = Image.new("RGB", (1280, 720), (9, 17, 32))
    draw = ImageDraw.Draw(image)
    draw.rectangle((30, 30, 1250, 690), outline=(0, 220, 255), width=5)
    font = None
    for candidate in ("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", "C:/Windows/Fonts/arialbd.ttf"):
        try:
            font = ImageFont.truetype(candidate, 58)
            break
        except Exception:
            pass
    draw.text((70, 110), "JARVIS UNITY", fill=(0, 220, 255), font=font)
    draw.text((70, 250), title[:42], fill=(255, 255, 255), font=font)
    draw.text((70, 610), "Otomatik taslak — yayın öncesi kontrol gerekli", fill=(255, 190, 80), font=font)
    image.save(path, format="PNG", optimize=True)
    return {"status": "created", "path": str(path), "width": 1280, "height": 720}


def _validate_video(path: Path | None) -> dict[str, Any]:
    if path is None or not path:
        return {"status": "missing", "valid": False, "reason": "Video yolu verilmedi."}
    if not path.exists():
        return {"status": "missing", "valid": False, "path": str(path)}
    if path.stat().st_size <= 0:
        return {"status": "empty", "valid": False, "path": str(path)}
    ffprobe = shutil.which("ffprobe")
    if not ffprobe:
        return {"status": "file_present_unverified", "valid": True, "path": str(path), "reason": "ffprobe bulunamadı."}
    try:
        completed = subprocess.run(
            [ffprobe, "-v", "error", "-show_entries", "format=duration:stream=codec_type", "-of", "json", str(path)],
            capture_output=True, text=True, timeout=30,
        )
        if completed.returncode != 0:
            return {"status": "invalid", "valid": False, "path": str(path), "detail": completed.stderr[-1000:]}
        return {"status": "validated", "valid": True, "path": str(path), "probe": json.loads(completed.stdout or "{}")}
    except Exception as exc:
        return {"status": "probe_error", "valid": False, "path": str(path), "detail": str(exc)}


def run_creator_pipeline(args: dict[str, Any]) -> str:
    action = _safe_text(args.get("action"), 40).lower() or "plan"
    root = _output_root(args)
    run_id = _safe_text(args.get("run_id"), 80) or uuid.uuid4().hex[:12]
    run_dir = root / run_id
    run_dir.mkdir(parents=True, exist_ok=True)
    metadata = _metadata(args)
    result: dict[str, Any] = {
        "pipeline_version": PIPELINE_VERSION, "run_id": run_id, "action": action,
        "created_at": _now(), "run_dir": str(run_dir), "metadata": metadata,
    }

    if action in {"plan", "prepare"}:
        result.update({
            "status": "plan_ready",
            "steps": ["unity_project", "build_or_user_recording", "validate_video", "thumbnail", "youtube_draft_manifest", "explicit_publish_approval"],
            "external_dependencies": ["Unity Editor for build/test", "screen recorder or captured MP4", "YouTube OAuth for upload"],
            "publish_policy": "JARVIS does not publish without a separate explicit ONAYLIYORUM action.",
        })
    elif action in {"unity", "unity_project"}:
        unity_args = {
            "action": _safe_text(args.get("unity_action"), 30) or "generate",
            "project_name": args.get("game_name") or "JarvisUnityProject",
            "project_path": args.get("project_path") or str(run_dir / "unity_project"),
            "description": args.get("topic") or args.get("description") or "JARVIS Unity map",
            "map_type": args.get("map_type") or "3D mermer/fizik parkuru",
            "unity_editor_path": args.get("unity_editor_path") or "",
        }
        result["unity"] = json.loads(run_unity_builder(unity_args))
        result["status"] = "unity_prepared" if result["unity"].get("files_written") else result["unity"].get("status", "unity_result")
    elif action in {"package", "thumbnail", "validate"}:
        video_raw = _safe_text(args.get("video_path"))
        video = Path(video_raw).expanduser().resolve() if video_raw else None
        result["video"] = _validate_video(video)
        thumbnail_path = run_dir / "thumbnail.png"
        result["thumbnail"] = _make_thumbnail(thumbnail_path, metadata["title"])
        (run_dir / "youtube_metadata.json").write_text(json.dumps(metadata, ensure_ascii=False, indent=2), encoding="utf-8")
        result["metadata_file"] = str(run_dir / "youtube_metadata.json")
        result["status"] = "package_ready" if result["video"].get("valid") else "package_incomplete"
        if not result["video"].get("valid"):
            result["blocked_reason"] = "Geçerli bir MP4/WebM dosyası verilmedi; JARVIS video çekmiş gibi davranmaz."
    elif action in {"draft", "youtube_draft"}:
        video_raw = _safe_text(args.get("video_path"))
        video = Path(video_raw).expanduser().resolve() if video_raw else None
        result["video"] = _validate_video(video)
        result["thumbnail"] = _make_thumbnail(run_dir / "thumbnail.png", metadata["title"])
        result["youtube"] = {
            "status": "oauth_required",
            "uploaded": False,
            "published": False,
            "message": "YouTube OAuth bağlantısı bu sandbox'ta başlatılmadı; yalnız yükleme öncesi manifest hazırlandı.",
        }
        manifest = run_dir / "youtube_draft_manifest.json"
        manifest.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
        result["manifest"] = str(manifest)
        result["status"] = "draft_ready" if result["video"].get("valid") else "draft_waiting_for_video"
    else:
        result = {"status": "invalid_action", "action": action, "allowed": ["plan", "unity_project", "package", "validate", "youtube_draft"]}

    (run_dir / "pipeline_result.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    return json.dumps(result, ensure_ascii=False, indent=2)
