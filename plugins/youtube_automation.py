"""Approval-gated YouTube production workflow for JARVIS.

JARVIS can plan a channel episode, draft the script and metadata, and upload a
user-provided/rendered MP4 through the user's own YouTube OAuth account. Upload
is always parked behind core.confirm; no video is published without a human
pressing CONFIRM on the PC or phone.
"""
from __future__ import annotations

import json
import re
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any

from plugins._google_core import build_settings, explain, get_service

_NS = "youtube_automation"
_SCOPES = [
    "https://www.googleapis.com/auth/youtube.upload",
    "https://www.googleapis.com/auth/youtube.readonly",
]

PLUGIN = {
    "level": "advanced",
    "label": "YouTube Automation",
    "summary": "Plans, produces, assembles and uploads YouTube videos only after human approval.",
    "setup": [
        "Configure a Google OAuth Desktop client and enable the YouTube Data API v3.",
        "Enter the OAuth client ID and secret in plugin settings, then authorize your own channel.",
        "Ask JARVIS to create a YouTube project with a topic and language.",
        "Review the generated script, storyboard, title, description and media manifest.",
        "Render AI-generated clips, narration and music into a final MP4 with the render action.",
        "Say 'upload this video' only after reviewing it; JARVIS will still show a confirmation card.",
    ],
    "name": _NS,
    "description": (
        "YouTube channel assistant. Creates an episode project, script, storyboard, title, "
        "description, tags and upload checklist. It can assemble generated clips, narration "
        "and music into an MP4, then upload it to the user's own "
        "YouTube channel only after an explicit PC or phone confirmation. It does not use "
        "copyrighted material, fake engagement, misleading claims or automatic publishing."
    ),
    "brief": "Create and approval-upload a YouTube episode for the user's channel.",
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "action": {"type": "STRING", "description": "authorize | channel | create_project | generate_package | storyboard | local_render | render | list | status | upload"},
            "project_id": {"type": "STRING", "description": "YouTube project ID."},
            "topic": {"type": "STRING", "description": "Episode subject."},
            "language": {"type": "STRING", "description": "Video language, default Turkish."},
            "video_path": {"type": "STRING", "description": "Local rendered MP4 path to upload."},
            "title": {"type": "STRING", "description": "Optional video title."},
            "privacy": {"type": "STRING", "description": "private, unlisted or public; default private."},
            "clip_paths": {"type": "ARRAY", "items": {"type": "STRING"}, "description": "Ordered AI-generated or user-approved video clip paths."},
            "narration_path": {"type": "STRING", "description": "Optional generated WAV narration path."},
            "music_path": {"type": "STRING", "description": "Optional generated music path."},
            "output_path": {"type": "STRING", "description": "Final assembled MP4 path."},
            "unit_id": {"type": "STRING", "description": "Optional scene/unit ID for checkpoint updates."},
            "unit_output": {"type": "STRING", "description": "Generated output path for a completed scene/unit."},
            "provider": {"type": "STRING", "description": "AI provider/model label used for the scene."},
            "error": {"type": "STRING", "description": "Provider error to checkpoint when a scene fails."},
        },
        "required": [],
    },
}

PLUGIN_SETTINGS = build_settings(_NS, "YouTube Automation", _SCOPES)


def _state_file() -> Path:
    try:
        from core.runtime_paths import PATHS
        return PATHS.memory_dir / "youtube_automation_state.json"
    except Exception:
        return Path(__file__).resolve().parent.parent / "memory" / "youtube_automation_state.json"


def _load() -> dict[str, Any]:
    try:
        data = json.loads(_state_file().read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {"projects": []}
    except Exception:
        return {"projects": []}


def _save(data: dict[str, Any]) -> None:
    path = _state_file()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(path)


def _new_id() -> str:
    return "yt_" + uuid.uuid4().hex[:8]


def _find(data: dict, project_id: str) -> dict | None:
    return next((p for p in data.get("projects", []) if p.get("id") == project_id), None)


def _clean_topic(topic: str) -> str:
    return " ".join(str(topic or "").split())[:500]


def _blocked(topic: str) -> list[str]:
    terms = {"kumar", "bahis", "casino", "faiz", "dolandırıcılık", "sahte yorum", "korsan", "porn", "uyuşturucu"}
    text = topic.casefold()
    return sorted(t for t in terms if re.search(rf"\b{re.escape(t)}\b", text))


def _package(project: dict) -> dict:
    topic = project["topic"]
    language = project.get("language") or "Türkçe"
    title = project.get("title") or f"{topic[:70]} | JARVIS Araştırması"
    script = (
        f"# {title}\n\n"
        f"## Açılış\n\nBugün {topic} konusunu açık, kaynaklı ve anlaşılır biçimde ele alıyoruz.\n\n"
        "## Ana bölüm\n\n"
        "Bu bölümde konuya dair doğrulanabilir bilgiler, pratik örnekler ve izleyicinin dikkat etmesi gereken noktalar anlatılır. "
        "Kaynak gösterilmeyen iddialar kesin gerçek gibi sunulmaz.\n\n"
        "## Kapanış\n\nİçerik faydalı olduysa görüşünü yazabilirsin. Bir sonraki videoda görüşmek üzere.\n\n"
        f"Dil: {language}\n"
        "Üretim notu: Bu metin taslaktır; yayınlamadan önce kullanıcı kontrolü gerekir."
    )
    description = (
        f"Bu videoda {topic} konusunu inceliyoruz.\n\n"
        "İçerik bilgilendirme amaçlıdır. Kaynaklar ve açıklamalar yayın öncesi kontrol edilmelidir.\n\n"
        "#JARVIS #bilgi #otomasyon"
    )
    return {"title": title[:100], "description": description[:5000], "tags": ["JARVIS", "bilgi", "otomasyon"], "script": script}


def _storyboard(project: dict) -> list[dict]:
    """Create repeatable prompts that a configured AI media provider can render."""
    topic = project["topic"]
    return [
        {"id": "shot01", "duration": 8, "purpose": "hook", "prompt": f"Cinematic opening for a Turkish YouTube explainer about {topic}; immediate visual movement, clear focal subject, premium documentary lighting, no logos, no readable text."},
        {"id": "shot02", "duration": 8, "purpose": "context", "prompt": f"Visual explanation of the real-world context behind {topic}; clean editorial composition, purposeful camera push-in, consistent palette, no unsupported claims shown as facts."},
        {"id": "shot03", "duration": 8, "purpose": "example", "prompt": f"Concrete everyday example illustrating {topic}; natural action, medium shot to close-up, realistic materials, coherent continuity with previous shot."},
        {"id": "shot04", "duration": 8, "purpose": "process", "prompt": f"Step-by-step visual process related to {topic}; elegant motion graphics mixed with grounded footage, readable empty space reserved for later Turkish captions."},
        {"id": "shot05", "duration": 8, "purpose": "warning", "prompt": f"Calm, serious visual showing common mistakes and ethical risks related to {topic}; no fearmongering, no illegal instructions, controlled camera movement."},
        {"id": "shot06", "duration": 8, "purpose": "close", "prompt": f"Hopeful closing image for a Turkish YouTube explainer about {topic}; visually resolves the story, warm light, clean composition, space for a short end card."},
    ]


def _show(player, project: dict) -> None:
    if player is None:
        return
    try:
        p = project.get("package") or {}
        player.show_content(
            "YouTube önizleme — " + project.get("id", ""),
            f"Başlık: {p.get('title', '')}\n\n{p.get('script', '')}\n\nDurum: {project.get('status', '')}",
        )
    except Exception:
        pass


def _upload(project: dict) -> str:
    path = Path(str(project.get("video_path") or ""))
    if not path.is_file():
        return "Video dosyası bulunamadı; yükleme yapılmadı."
    if path.suffix.lower() not in {".mp4", ".mov", ".mkv", ".webm"}:
        return "Desteklenmeyen video formatı; yükleme yapılmadı."
    try:
        from googleapiclient.http import MediaFileUpload
        service = get_service(_NS, "youtube", "v3", _SCOPES)
        package = project.get("package") or {}
        privacy = project.get("privacy") or "private"
        if privacy not in {"private", "unlisted", "public"}:
            privacy = "private"
        body = {"snippet": {"title": package.get("title", "JARVIS video")[:100], "description": package.get("description", "")[:5000], "tags": package.get("tags", [])}, "status": {"privacyStatus": privacy, "selfDeclaredMadeForKids": False}}
        result = service.videos().insert(part="snippet,status", body=body, media_body=MediaFileUpload(str(path), chunksize=8 * 1024 * 1024, resumable=True)).execute()
        project["status"] = "uploaded"
        project["youtube_id"] = result.get("id", "")
        project["uploaded_at"] = datetime.now().isoformat(timespec="seconds")
        data = _load()
        saved = _find(data, project["id"])
        if saved:
            saved.update(project)
            _save(data)
        return f"YouTube yüklemesi tamamlandı. Video ID: {project.get('youtube_id') or result.get('id', '')}"
    except Exception as exc:
        return explain(exc, _NS, _SCOPES, "YouTube")


def run(parameters: dict, player=None, session_memory=None) -> str:
    p = parameters or {}
    action = str(p.get("action") or "status").strip().lower()
    data = _load()

    if action == "authorize":
        from plugins._google_core import reconnect
        return "Google yetkilendirme başlatıldı; tarayıcıdaki kendi kanal hesabını seç." if reconnect(_NS, _SCOPES) else "Google yetkilendirme zaten çalışıyor."

    if action == "channel":
        try:
            service = get_service(_NS, "youtube", "v3", _SCOPES)
            row = service.channels().list(part="snippet,statistics", mine=True).execute().get("items", [])
            if not row:
                return "Bu Google hesabında YouTube kanalı bulunamadı."
            item = row[0]
            return f"Kanal: {item.get('snippet', {}).get('title', '')}; aboneler: {item.get('statistics', {}).get('subscriberCount', '?')}"
        except Exception as exc:
            return explain(exc, _NS, _SCOPES, "YouTube")

    if action == "create_project":
        topic = _clean_topic(p.get("topic", ""))
        if not topic:
            return "YouTube konusu gerekli."
        blocked = _blocked(topic)
        if blocked:
            return "Bu konu otomatik YouTube projesi olarak oluşturulmadı: " + ", ".join(blocked)
        project = {"id": _new_id(), "topic": topic, "language": str(p.get("language") or "Türkçe"), "title": str(p.get("title") or ""), "privacy": "private", "status": "project_created", "created_at": datetime.now().isoformat(timespec="seconds")}
        data.setdefault("projects", []).append(project)
        _save(data)
        return f"YouTube projesi oluşturuldu: {project['id']}. Şimdi generate_package ile senaryo ve metadata hazırlayabilirim."

    project = _find(data, str(p.get("project_id") or ""))
    if action in {"generate_package", "upload", "status", "media_started", "media_done", "media_error", "quota_status", "local_render", "render"} and not project:
        return "project_id gerekli; önce create_project ve list kullan."

    if action == "generate_package":
        project["package"] = _package(project)
        project["status"] = "awaiting_preview"
        if p.get("video_path"):
            project["video_path"] = str(p["video_path"])
        _save(data)
        _show(player, project)
        return f"Video senaryosu, başlık, açıklama ve etiketler hazırlandı. Önizleme gösterildi. Proje: {project['id']}. Yükleme henüz yapılmadı."

    if action == "storyboard":
        if not project.get("package"):
            project["package"] = _package(project)
        project["storyboard"] = _storyboard(project)
        from core.media_quota import ensure_units
        ensure_units(project, [shot["id"] for shot in project["storyboard"]])
        project["status"] = "awaiting_media"
        _save(data)
        return "Storyboard ve AI üretim promptları hazırlandı: " + ", ".join(
            f"{shot['id']}={shot['duration']}s" for shot in project["storyboard"]
        ) + ". Her klip aynı görsel kimlik ve renk diliyle üretilmeli."

    if action == "media_started":
        unit_id = str(p.get("unit_id") or "")
        if not unit_id:
            return "media_started için unit_id gerekli."
        from core.media_quota import mark_started
        mark_started(project, unit_id, str(p.get("provider") or ""))
        _save(data)
        return f"{unit_id} üretimi checkpoint edildi."

    if action == "media_done":
        unit_id = str(p.get("unit_id") or "")
        output = str(p.get("unit_output") or "")
        if not unit_id or not output:
            return "media_done için unit_id ve unit_output gerekli."
        from core.media_quota import mark_done
        mark_done(project, unit_id, output, str(p.get("provider") or ""))
        _save(data)
        return f"{unit_id} tamamlandı; kota nedeniyle tekrar üretilmeyecek."

    if action == "media_error":
        unit_id = str(p.get("unit_id") or "")
        if not unit_id:
            return "media_error için unit_id gerekli."
        from core.media_quota import mark_error
        unit = mark_error(project, unit_id, p.get("error") or "bilinmeyen medya üretim hatası")
        _save(data)
        if unit.get("status") == "waiting_quota":
            return f"{unit_id} kota nedeniyle beklemeye alındı; hazır sahneler korunuyor."
        return f"{unit_id} üretimi başarısız oldu; tamamlanan sahneler korunuyor."

    if action == "quota_status":
        from core.media_quota import can_retry, resumable_units
        remaining = resumable_units(project)
        waiting = project.get("status") == "waiting_quota"
        return f"Kota durumu: {'beklemede' if waiting else 'normal'}. Eksik medya birimi: {len(remaining)}. Yeniden deneme: {'mümkün' if can_retry(project) else 'bekleniyor'}. Kota sınırsız yapılmadı; hazır sahneler korunuyor."

    if action == "local_render":
        output_path = str(p.get("output_path") or "").strip()
        if not output_path:
            return "local_render için output_path ile .mp4 yolu gerekli."
        if not project.get("storyboard"):
            project["storyboard"] = _storyboard(project)
        try:
            from plugins._youtube_media import local_storyboard_video
            facts = local_storyboard_video(project["topic"], project["storyboard"], output_path)
        except Exception as exc:
            return f"Yerel video üretilemedi: {type(exc).__name__}: {exc}"
        project["video_path"] = facts["path"]
        project["production_mode"] = "local_no_quota"
        project["status"] = "awaiting_preview"
        project["media_facts"] = {"format": facts.get("format", {}), "streams": facts.get("streams", [])}
        _save(data)
        return f"Kota gerektirmeyen yerel MP4 oluşturuldu: {facts['path']}. Önizleme ve onaydan önce yükleme yapılmaz."

    if action == "render":
        clip_paths = p.get("clip_paths") or []
        if not isinstance(clip_paths, list) or not clip_paths:
            return "render için sıralı clip_paths listesi gerekli."
        output_path = str(p.get("output_path") or "").strip()
        if not output_path:
            return "render için output_path ile .mp4 yolu gerekli."
        try:
            from plugins._youtube_media import assemble_video
            facts = assemble_video(
                clip_paths,
                output_path,
                narration=str(p.get("narration_path") or ""),
                music=str(p.get("music_path") or ""),
            )
        except Exception as exc:
            return f"Video render edilemedi; yükleme hazırlanmadı: {type(exc).__name__}: {exc}"
        project["video_path"] = facts["path"]
        project["status"] = "awaiting_preview"
        project["media_facts"] = {"format": facts.get("format", {}), "streams": facts.get("streams", [])}
        _save(data)
        return f"Final MP4 oluşturuldu ve proje içine kaydedildi: {facts['path']}. Önizleme ve onaydan önce yükleme yapılmaz."

    if action == "status":
        storyboard_count = len(project.get("storyboard") or [])
        done_count = sum(1 for unit in project.get("media_units") or [] if unit.get("status") == "done")
        return f"YouTube projesi {project['id']}: durum={project.get('status')}, konu={project.get('topic')}, storyboard={storyboard_count} sahne, tamamlanan medya={done_count}, video={project.get('video_path') or 'henüz eklenmedi'}."

    if action == "list":
        return "\n".join(f"{x['id']} — {x.get('status')} — {x.get('topic')}" for x in data.get("projects", [])[-30:]) or "YouTube projesi yok."

    if action == "upload":
        if p.get("video_path"):
            project["video_path"] = str(p["video_path"])
        if not project.get("package"):
            return "Önce generate_package çalıştırıp videoyu ve metadata'yı gözden geçir."
        if not project.get("video_path"):
            return "Yüklenecek MP4 yolu gerekli. Video dosyasını hazırlayıp video_path ver."
        video_file = Path(str(project["video_path"]))
        if not video_file.is_file():
            return "Video dosyası bulunamadı; yükleme onayı istenmedi ve hiçbir işlem yapılmadı."
        from core import confirm
        detail = f"{project['package'].get('title', '')}\nDosya: {project['video_path']}\nGizlilik: {project.get('privacy', 'private')}"
        return confirm.request(key=f"youtube_upload:{project['id']}", title="YouTube videosunu yükle", detail=detail[:1000], run=lambda: _upload(project))

    return "Geçersiz işlem. authorize, channel, create_project, generate_package, storyboard, media_started, media_done, media_error, quota_status, render, list, status veya upload kullan."
