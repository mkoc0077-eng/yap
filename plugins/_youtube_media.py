"""Deterministic media assembly helpers for youtube_automation.

AI providers create individual clips/audio assets; this module validates those
assets and uses ffmpeg to assemble the final MP4 without shell interpolation.
"""
from __future__ import annotations

import json
import subprocess
import tempfile
from pathlib import Path


VIDEO_EXTENSIONS = {".mp4", ".mov", ".mkv", ".webm"}
AUDIO_EXTENSIONS = {".wav", ".mp3", ".m4a", ".aac", ".ogg"}


def _valid_file(path: str | Path, extensions: set[str]) -> Path:
    value = Path(str(path or "")).expanduser()
    if not value.is_file():
        raise FileNotFoundError(str(value))
    if value.suffix.lower() not in extensions:
        raise ValueError(f"unsupported media format: {value.suffix}")
    return value.resolve()


def ffprobe(path: str | Path) -> dict:
    media = _valid_file(path, VIDEO_EXTENSIONS | AUDIO_EXTENSIONS)
    result = subprocess.run(
        ["ffprobe", "-v", "error", "-show_format", "-show_streams", "-of", "json", str(media)],
        capture_output=True,
        text=True,
        timeout=30,
        check=True,
    )
    return json.loads(result.stdout or "{}")


def assemble_video(
    clips: list[str],
    output: str,
    narration: str = "",
    music: str = "",
) -> dict:
    """Concatenate clips and optionally mix narration/music; return media facts."""
    if not clips:
        raise ValueError("at least one video clip is required")
    inputs = [_valid_file(item, VIDEO_EXTENSIONS) for item in clips]
    destination = Path(output).expanduser().resolve()
    if destination.suffix.lower() != ".mp4":
        raise ValueError("output must be an .mp4 file")
    destination.parent.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory(prefix="jarvis-yt-") as tmp:
        concat = Path(tmp) / "clips.txt"
        concat.write_text("".join(f"file '{str(item).replace(chr(39), chr(39) + chr(92) + chr(39) + chr(39))}'\n" for item in inputs), encoding="utf-8")
        base = Path(tmp) / "base.mp4"
        subprocess.run(
            ["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(concat), "-c:v", "libx264", "-c:a", "aac", "-pix_fmt", "yuv420p", str(base)],
            capture_output=True,
            text=True,
            timeout=600,
            check=True,
        )
        extra = []
        if narration:
            extra.append(_valid_file(narration, AUDIO_EXTENSIONS))
        if music:
            extra.append(_valid_file(music, AUDIO_EXTENSIONS))
        if extra:
            args = ["ffmpeg", "-y", "-i", str(base)]
            for audio in extra:
                args += ["-i", str(audio)]
            filters = []
            labels = []
            for index in range(len(extra)):
                filters.append(f"[{index + 1}:a]volume={'1.0' if index == 0 else '0.16'}[a{index}]")
                labels.append(f"[a{index}]")
            filters.append("".join(labels) + f"amix=inputs={len(extra)}:duration=first:dropout_transition=2[aout]")
            args += ["-filter_complex", ";".join(filters), "-map", "0:v:0", "-map", "[aout]", "-c:v", "copy", "-c:a", "aac", "-shortest", str(destination)]
            subprocess.run(args, capture_output=True, text=True, timeout=600, check=True)
        else:
            base.replace(destination)

    facts = ffprobe(destination)
    return {"path": str(destination), "format": facts.get("format", {}), "streams": facts.get("streams", [])}
