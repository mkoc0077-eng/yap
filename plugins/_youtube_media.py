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


def local_storyboard_video(topic: str, storyboard: list[dict], output: str) -> dict:
    """Create a quota-free, deterministic explainer video using local FFmpeg.

    This is the guaranteed fallback when no cloud video provider is available:
    animated title cards, scene labels and readable text are rendered locally.
    It never calls an AI API and therefore consumes no provider quota.
    """
    if not storyboard:
        raise ValueError("storyboard is required")
    destination = Path(output).expanduser().resolve()
    if destination.suffix.lower() != ".mp4":
        raise ValueError("output must be an .mp4 file")
    destination.parent.mkdir(parents=True, exist_ok=True)
    palette = ["#102a43", "#243b53", "#334e68", "#486581", "#627d98", "#829ab1"]
    with tempfile.TemporaryDirectory(prefix="jarvis-local-yt-") as tmp:
        clips: list[str] = []
        for index, shot in enumerate(storyboard):
            clip = Path(tmp) / f"shot-{index:02d}.mp4"
            text = Path(tmp) / f"shot-{index:02d}.txt"
            label = str(shot.get("purpose") or f"Sahne {index + 1}").upper()
            text.write_text(f"{topic}\n\n{label}\n\nJARVIS yerel üretim", encoding="utf-8")
            duration = max(1, int(shot.get("duration") or 8))
            font = _font_path()
            draw = f"drawtext=fontfile={font}:textfile={text}:fontcolor=white:fontsize=42:line_spacing=14:x=(w-text_w)/2:y=(h-text_h)/2:enable='between(t,0,{duration})'"
            subprocess.run(
                ["ffmpeg", "-y", "-f", "lavfi", "-i", f"color=c={palette[index % len(palette)]}:s=1280x720:r=30:d={duration}", "-vf", draw, "-an", "-c:v", "libx264", "-pix_fmt", "yuv420p", str(clip)],
                capture_output=True,
                text=True,
                timeout=180,
                check=True,
            )
            clips.append(str(clip))
        return assemble_video(clips, str(destination))


def _font_path() -> str:
    for candidate in ("/usr/share/fonts/truetype/noto/NotoSans-Regular.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"):
        if Path(candidate).is_file():
            return candidate
    return "sans"
