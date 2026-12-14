"""Local content planning and cost-confirmed Runway video generation."""
from __future__ import annotations

import json
import os
import re
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlparse
from urllib.request import Request, urlopen
from typing import Any

from actions.business_integrations import get_provider, config_path
from actions import growth_store
from actions.halal_policy import screen_business_text

# Official Runway Developer pricing: USD 0.01/credit; verified rates as of 2026-10-15.
_RUNWAY_CREDITS_PER_SECOND = {"gen4.5": 12, "gen4_turbo": 5}
_RUNWAY_API_VERSION = "2024-11-06"


def create_content_draft(*, platform: str, product: str, topic: str = "", audience: str = "", scheduled_at: str = "") -> dict[str, Any]:
    product = str(product or "").strip()
    if not product:
        raise ValueError("İçerik taslağı için ürün/hizmet adı gerekli.")
    topic = str(topic or "ürün faydası").strip()
    halal = screen_business_text(product=product, content=topic, strict=True)
    if halal["status"] == "blocked":
        return {
            "status": "blocked_by_halal_screen",
            "halal_screen": halal,
            "note": "İçerik taslağı kaydedilmedi ve yayınlanmadı.",
        }
    hook = f"{product} ile {topic} hakkında 15 saniyede bilmen gerekenler."
    script = (f"İlk 2 saniye: {product} ile ilgili dikkat çeken bir soru.\n"
              f"Orta bölüm: {topic} için doğrulanabilir bir faydayı ve kısa kullanım örneğini göster.\n"
              "Kapanış: İzleyiciyi ürün detayını incelemeye veya soru sormaya davet et.")
    caption = f"{product}: {topic}. Deneyimini paylaş veya detayları incele."
    hashtags = "#ürün #öneri #reels #tiktok"
    content_id = growth_store.save_content({"platform": platform, "title": f"{product} — {topic}", "product": product,
                                            "hook": hook, "caption": caption, "hashtags": hashtags,
                                            "script": script, "scheduled_at": scheduled_at, "status": "draft"})
    return {"content_id": content_id, "platform": platform, "hook": hook, "script": script,
            "caption": caption, "hashtags": hashtags, "audience": audience,
            "status": "local draft only", "note": "Otomatik yayınlanmadı. Instagram/TikTok yayınlama; hesap türü, onaylanmış uygulama scope'u ve ayrıca açık yayın onayı gerektirir."}


def estimate_runway_cost(model: str, duration_seconds: int) -> dict[str, Any]:
    model = str(model or "gen4.5").lower()
    duration_seconds = int(duration_seconds)
    if model not in _RUNWAY_CREDITS_PER_SECOND:
        raise ValueError("Bu build'de doğrulanmış fiyatı olan Runway modeli gen4.5 veya gen4_turbo olmalı.")
    if not 2 <= duration_seconds <= 10:
        raise ValueError("Runway video süresi 2–10 saniye arasında olmalı.")
    credits = _RUNWAY_CREDITS_PER_SECOND[model] * duration_seconds
    return {"model": model, "duration_seconds": duration_seconds, "credits": credits,
            "estimated_usd": round(credits * 0.01, 2), "tax_included": False,
            "note": "Runway Developer tarifesi $0.01/kredi üzerinden tahmindir; satış vergisi ve hesabın güncel tarifesi ayrıca kontrol edilmelidir."}


def prepare_runway_video(*, prompt: str, model: str = "gen4.5", duration_seconds: int = 5, ratio: str = "720:1280") -> dict[str, Any]:
    prompt = str(prompt or "").strip()
    if not prompt:
        raise ValueError("Video promptu boş olamaz.")
    if len(prompt) > 1000:
        raise ValueError("Runway promptu en fazla 1000 karakter olabilir.")
    if ratio not in {"1280:720", "720:1280"}:
        raise ValueError("Video oranı 1280:720 (yatay) veya 720:1280 (dikey) olmalı.")
    estimate = estimate_runway_cost(model, duration_seconds)
    payload = {"prompt": prompt, "model": estimate["model"], "duration_seconds": estimate["duration_seconds"], "ratio": ratio}
    preview = (f"Runway {estimate['model']} ile {duration_seconds} saniyelik {ratio} video üret. "
               f"Tahmini maliyet: {estimate['credits']} kredi / ${estimate['estimated_usd']:.2f} USD, vergi hariç. "
               "Hesapta yeterli kredi gerekir.")
    proposal_id = growth_store.create_proposal("runway_video", payload, preview, ttl_minutes=15)
    return {"proposal_id": proposal_id, "preview": preview, "estimate": estimate,
            "next_step": "Jarvis bu model, süre, oran ve tahmini ücreti kullanıcıya aynen söylemeli; yalnızca kullanıcı açıkça 'ONAYLIYORUM' dedikten sonra confirm_video çağrılmalı."}


def confirm_runway_video(proposal_id: str, confirmation_phrase: str) -> dict[str, Any]:
    phrase = str(confirmation_phrase or "").strip().casefold().replace("i", "ı")
    if phrase != "onaylıyorum":
        return {"error": "Video üretilmedi. Kullanıcı tam ve ayrı 'ONAYLIYORUM' demeli."}
    proposal = growth_store.get_proposal(proposal_id)
    if not proposal or proposal.get("action_type") != "runway_video" or proposal.get("status") != "pending":
        return {"error": "Teklif bulunamadı, süresi dolmuş veya kullanılmış. Önce yeni bir maliyet teklifi oluştur."}
    api_key = str(get_provider("runway").get("api_key", "") or "").strip()
    if not api_key:
        return {"error": f"Runway API anahtarı bağlı değil; ücretli üretim yapılmadı. Yerel ayar: {config_path()}"}
    payload = proposal["payload"]
    growth_store.mark_proposal(proposal_id, "executing")
    body = json.dumps({"model": payload["model"], "promptText": payload["prompt"],
                       "ratio": "720:1280" if payload["ratio"] == "720:1280" else "1280:720",
                       "duration": payload["duration_seconds"]}).encode("utf-8")
    # Gen-4.5 text-to-video mode uses image_to_video with promptImage omitted.
    request = Request("https://api.dev.runwayml.com/v1/image_to_video", data=body, method="POST", headers={
        "Authorization": f"Bearer {api_key}", "X-Runway-Version": _RUNWAY_API_VERSION,
        "Content-Type": "application/json", "Accept": "application/json",
    })
    try:
        with urlopen(request, timeout=30) as response:
            result = json.loads(response.read().decode("utf-8"))
        task_id = str(result.get("id", ""))
        if not task_id:
            raise RuntimeError("Runway yanıtında görev kimliği yok.")
        growth_store.mark_proposal(proposal_id, "completed", f"Runway task {task_id}")
        return {"task_id": task_id, "status": result.get("status", "PENDING"),
                "estimate": estimate_runway_cost(payload["model"], payload["duration_seconds"]),
                "message": "Runway video görevi başlatıldı; sonuç için task_id ile status sorgula."}
    except HTTPError as exc:
        growth_store.mark_proposal(proposal_id, "failed", f"HTTP {exc.code}")
        return {"error": f"Runway API HTTP {exc.code}; video görevi başlatılamadı."}
    except (URLError, TimeoutError, json.JSONDecodeError, RuntimeError) as exc:
        growth_store.mark_proposal(proposal_id, "failed", type(exc).__name__)
        return {"error": f"Runway API görevi başarısız ({type(exc).__name__})."}


def runway_task_status(task_id: str) -> dict[str, Any]:
    api_key = str(get_provider("runway").get("api_key", "") or "").strip()
    if not api_key:
        return {"error": f"Runway API anahtarı bağlı değil. Yerel ayar: {config_path()}"}
    if not re.fullmatch(r"[A-Za-z0-9-]{8,100}", str(task_id or "")):
        raise ValueError("Runway task ID geçersiz.")
    request = Request(f"https://api.dev.runwayml.com/v1/tasks/{task_id}", headers={
        "Authorization": f"Bearer {api_key}", "X-Runway-Version": _RUNWAY_API_VERSION,
        "Accept": "application/json",
    })
    try:
        with urlopen(request, timeout=20) as response:
            result = json.loads(response.read().decode("utf-8"))
        return {"task_id": task_id, "status": result.get("status"), "output": result.get("output"), "failure": result.get("failure")}
    except HTTPError as exc:
        return {"error": f"Runway task sorgusu HTTP {exc.code}."}
    except (URLError, TimeoutError, json.JSONDecodeError) as exc:
        return {"error": f"Runway task sorgusu başarısız ({type(exc).__name__})."}


_MINIMAX_RATES = {
    ("MiniMax-H3", "768P"): 0.08,
    ("MiniMax-H3", "2K"): 0.13,
    ("MiniMax-H3-Max", "480P"): 0.05,
    ("MiniMax-H3-Max", "768P"): 0.08,
}
_MINIMAX_RATIOS = {"21:9", "16:9", "4:3", "1:1", "3:4", "9:16"}
_MINIMAX_TASK_ID = re.compile(r"[A-Za-z0-9_-]{4,100}")
_MINIMAX_MAX_VIDEO_BYTES = 300 * 1024 * 1024


def estimate_minimax_cost(model: str = "MiniMax-H3-Max", duration_seconds: int = 5,
                          resolution: str = "480P") -> dict[str, Any]:
    model = str(model or "MiniMax-H3-Max").strip()
    resolution = str(resolution or "480P").upper()
    try:
        duration_seconds = int(duration_seconds)
    except (TypeError, ValueError):
        raise ValueError("MiniMax video süresi tam sayı olmalı.") from None
    rate = _MINIMAX_RATES.get((model, resolution))
    if rate is None:
        raise ValueError("MiniMax modeli/çözünürlüğü desteklenmiyor: H3 768P/2K veya H3-Max 480P/768P.")
    minimum = 4 if model == "MiniMax-H3" else 5
    if not minimum <= duration_seconds <= 15:
        raise ValueError(f"{model} için süre {minimum}–15 saniye arasında olmalı.")
    return {
        "provider": "MiniMax", "model": model, "resolution": resolution,
        "duration_seconds": duration_seconds, "rate_usd_per_second": rate,
        "estimated_usd": round(rate * duration_seconds, 2), "tax_included": False,
        "note": "MiniMax pay-as-you-go liste fiyatına dayalı tahmindir; vergi ve hesabın güncel fiyatı hariçtir. Üretimden önce sağlayıcı hesabının bakiyesini kontrol edin.",
    }


def prepare_minimax_video(*, prompt: str, model: str = "MiniMax-H3-Max", duration_seconds: int = 5,
                          resolution: str = "480P", ratio: str = "9:16") -> dict[str, Any]:
    prompt = str(prompt or "").strip()
    if not prompt:
        raise ValueError("MiniMax video promptu boş olamaz.")
    if len(prompt) > 7000:
        raise ValueError("MiniMax promptu en fazla 7000 karakter olabilir.")
    if ratio not in _MINIMAX_RATIOS:
        raise ValueError("MiniMax video oranı 21:9, 16:9, 4:3, 1:1, 3:4 veya 9:16 olmalı.")
    estimate = estimate_minimax_cost(model, duration_seconds, resolution)
    payload = {"prompt": prompt, "model": estimate["model"], "duration_seconds": estimate["duration_seconds"],
               "resolution": estimate["resolution"], "ratio": ratio}
    preview = (f"MiniMax {estimate['model']} ile {estimate['duration_seconds']} saniye, "
               f"{estimate['resolution']} çözünürlükte, {ratio} video üret. Tahmini ücret: "
               f"${estimate['estimated_usd']:.2f} USD (vergi hariç; MiniMax hesabından tahsil edilir). "
               "Üretim başlatılmadı; API çağrısı yalnızca bu teklif için açık ONAYLIYORUM sonrasında yapılır.")
    proposal_id = growth_store.create_proposal("minimax_video", payload, preview, ttl_minutes=15)
    return {"proposal_id": proposal_id, "preview": preview, "estimate": estimate,
            "required_confirmation": "Jarvis bu model, süre, çözünürlük, oran ve tahmini ücreti aynen gösterir; yalnızca kullanıcı bu teklife açıkça ONAYLIYORUM dedikten sonra confirm_minimax_video çağrılabilir."}


def _minimax_json_request(path: str, api_key: str, *, method: str = "GET",
                          body: dict[str, Any] | None = None) -> dict[str, Any]:
    data = json.dumps(body, ensure_ascii=False).encode("utf-8") if body is not None else None
    request = Request("https://api.minimax.io" + path, data=data, method=method, headers={
        "Authorization": f"Bearer {api_key}", "Accept": "application/json",
        **({"Content-Type": "application/json"} if data is not None else {}),
    })
    try:
        with urlopen(request, timeout=30) as response:
            result = json.loads(response.read().decode("utf-8"))
    except HTTPError as exc:
        raise RuntimeError(f"MiniMax API HTTP {exc.code}.") from None
    except (URLError, TimeoutError) as exc:
        raise RuntimeError(f"MiniMax bağlantı yanıtı belirsiz ({type(exc).__name__}).") from None
    except json.JSONDecodeError:
        raise RuntimeError("MiniMax API yanıtı okunamadı; görev oluşturulmuş olabilir.") from None
    if not isinstance(result, dict):
        raise RuntimeError("MiniMax API beklenmeyen yanıt biçimi döndürdü.")
    base = result.get("base_resp")
    if isinstance(base, dict) and base.get("status_code") not in (None, 0, "0"):
        raise RuntimeError(f"MiniMax isteği reddetti (kod {base.get('status_code')}).")
    return result


def confirm_minimax_video(proposal_id: str, confirmation_phrase: str) -> dict[str, Any]:
    phrase = str(confirmation_phrase or "").strip().casefold().replace("i", "ı")
    if phrase != "onaylıyorum":
        return {"error": "Video üretilmedi. Kullanıcı bu tam maliyet teklifi için ONAYLIYORUM demeli."}
    proposal = growth_store.get_proposal(proposal_id)
    if not proposal or proposal.get("action_type") != "minimax_video" or proposal.get("status") != "pending":
        return {"error": "MiniMax teklifi bulunamadı, süresi dolmuş veya kullanılmış. Önce yeni maliyet teklifi oluştur."}
    api_key = str(get_provider("minimax").get("api_key", "") or "").strip()
    if not api_key:
        return {"error": f"MiniMax API anahtarı bağlı değil; ücretli üretim başlatılmadı. Yerel ayar: {config_path()}"}
    payload = proposal["payload"]
    body = {"model": payload["model"], "content": [{"type": "text", "text": payload["prompt"]}],
            "duration": payload["duration_seconds"], "resolution": payload["resolution"], "ratio": payload["ratio"]}
    growth_store.mark_proposal(proposal_id, "executing")
    try:
        result = _minimax_json_request("/v2/video_generation", api_key, method="POST", body=body)
        task_id = str(result.get("task_id", ""))
        if not _MINIMAX_TASK_ID.fullmatch(task_id):
            growth_store.mark_proposal(proposal_id, "failed", "MiniMax task ID yanıtı eksik; sonuç belirsiz, otomatik tekrar yok.")
            return {"status": "uncertain", "error": "MiniMax görevi başlatmış olabilir ancak görev kimliği dönmedi. Çift ücret riskine karşı yeniden gönderim yapılmadı; MiniMax görev/bakiye geçmişini kontrol edin."}
        growth_store.mark_proposal(proposal_id, "completed", f"MiniMax task {task_id}")
        return {"provider": "MiniMax", "task_id": task_id, "status": "queued",
                "estimate": estimate_minimax_cost(payload["model"], payload["duration_seconds"], payload["resolution"]),
                "message": "MiniMax üretim görevi başlatıldı. Durumu sorgula; tamamlanınca video yerel kullanıcı klasörüne indirilir."}
    except RuntimeError as exc:
        message = str(exc)
        uncertain = "belirsiz" in message or "görev oluşturulmuş olabilir" in message
        growth_store.mark_proposal(proposal_id, "failed", "Sonuç belirsiz; otomatik tekrar yok." if uncertain else message)
        if uncertain:
            return {"status": "uncertain", "error": "Bağlantı yanıtı belirsiz; üretim başlamış olabilir. Çift ücret riskine karşı otomatik tekrar yapılmadı. MiniMax görev/bakiye geçmişini kontrol edin."}
        return {"error": message}


def _minimax_output_dir() -> Path:
    if os.name == "nt":
        base = Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local")
    else:
        base = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share")
    return base / "JARVIS" / "generated_videos"


def _save_minimax_video(task_id: str, video_url: str) -> str:
    parsed = urlparse(str(video_url or ""))
    host = (parsed.hostname or "").lower()
    allowed_hosts = ("minimax.io", "minimax.chat", "hailuoai.com")
    if parsed.scheme != "https" or not host or not any(host == domain or host.endswith("." + domain) for domain in allowed_hosts):
        raise RuntimeError("MiniMax çıktı bağlantısı güvenli indirme alanında değil.")
    safe_task_id = re.sub(r"[^A-Za-z0-9_-]", "_", task_id)
    directory = _minimax_output_dir()
    directory.mkdir(parents=True, exist_ok=True)
    if os.name != "nt":
        try:
            directory.chmod(0o700)
        except OSError:
            pass
    target = directory / f"minimax_{safe_task_id}.mp4"
    if target.is_file():
        return str(target)
    temp = target.with_suffix(".mp4.part")
    request = Request(video_url, headers={"Accept": "video/mp4"})
    total = 0
    try:
        with urlopen(request, timeout=90) as response, temp.open("wb") as output:
            length = response.headers.get("Content-Length") if hasattr(response, "headers") else None
            if length and int(length) > _MINIMAX_MAX_VIDEO_BYTES:
                raise RuntimeError("Video dosyası izin verilen yerel indirme sınırını aşıyor.")
            while True:
                chunk = response.read(1024 * 1024)
                if not chunk:
                    break
                total += len(chunk)
                if total > _MINIMAX_MAX_VIDEO_BYTES:
                    raise RuntimeError("Video dosyası izin verilen yerel indirme sınırını aşıyor.")
                output.write(chunk)
        if total == 0:
            raise RuntimeError("MiniMax video dosyası boş geldi.")
        os.replace(temp, target)
        return str(target)
    except (HTTPError, URLError, TimeoutError, OSError, ValueError) as exc:
        temp.unlink(missing_ok=True)
        if isinstance(exc, HTTPError):
            raise RuntimeError(f"MiniMax video indirme HTTP {exc.code}.") from None
        if isinstance(exc, (URLError, TimeoutError)):
            raise RuntimeError("MiniMax video bağlantısı başarısız; geçici çıktı bağlantısı süresi dolmuş olabilir.") from None
        raise RuntimeError("MiniMax video güvenli biçimde kaydedilemedi.") from None
    except RuntimeError:
        temp.unlink(missing_ok=True)
        raise


def minimax_task_status(task_id: str) -> dict[str, Any]:
    task_id = str(task_id or "").strip()
    if not _MINIMAX_TASK_ID.fullmatch(task_id):
        raise ValueError("MiniMax görev kimliği geçersiz.")
    api_key = str(get_provider("minimax").get("api_key", "") or "").strip()
    if not api_key:
        return {"error": f"MiniMax API anahtarı bağlı değil. Yerel ayar: {config_path()}"}
    try:
        result = _minimax_json_request(f"/v2/query/video_generation/{task_id}", api_key)
        task = result.get("task", {})
        if not isinstance(task, dict):
            raise RuntimeError("MiniMax görev durumu beklenmeyen yanıt biçimi döndürdü.")
        status = str(task.get("status", "unknown"))
        response: dict[str, Any] = {"provider": "MiniMax", "task_id": task_id, "status": status}
        if status == "succeeded":
            content = task.get("content", {})
            video_url = str(content.get("url", "")) if isinstance(content, dict) else ""
            if not video_url:
                return {**response, "error": "Görev tamamlandı ancak çıktı bağlantısı bulunamadı."}
            response["local_video_path"] = _save_minimax_video(task_id, video_url)
            response["note"] = "Çıktı URL'si süreli olduğundan video yerel kullanıcı klasörüne kaydedildi. Dosya güncelleme paketine eklenmez."
        elif status in {"failed", "cancelled"}:
            response["message"] = "Üretim tamamlanmadı; sağlayıcı hata ayrıntıları paylaşılmadı. Bakiye/sağlayıcı panelini kontrol edin."
        else:
            response["message"] = "Video hâlâ sırada veya üretiliyor. Daha sonra yeniden durum sorgulayabilirsiniz."
        return response
    except RuntimeError as exc:
        return {"error": str(exc)}


def run_content_creator(args: dict[str, Any]) -> str:
    action = str(args.get("action", "draft") or "draft").lower()
    if action in {"draft", "plan", "schedule"}:
        result = create_content_draft(platform=str(args.get("platform", "Instagram/TikTok")),
                                      product=str(args.get("product", "")), topic=str(args.get("topic", "")),
                                      audience=str(args.get("audience", "")), scheduled_at=str(args.get("scheduled_at", "")))
        return json.dumps(result, ensure_ascii=False, indent=2)
    if action == "list":
        return json.dumps(growth_store.list_content(args.get("limit", 20)), ensure_ascii=False, indent=2)
    if action == "prepare_video":
        return json.dumps(prepare_runway_video(prompt=str(args.get("prompt", "")), model=str(args.get("model", "gen4.5")),
                                               duration_seconds=int(args.get("duration_seconds", 5)), ratio=str(args.get("ratio", "720:1280"))), ensure_ascii=False, indent=2)
    if action == "confirm_video":
        return json.dumps(confirm_runway_video(str(args.get("proposal_id", "")), str(args.get("confirmation_phrase", ""))), ensure_ascii=False, indent=2)
    if action == "video_status":
        return json.dumps(runway_task_status(str(args.get("task_id", ""))), ensure_ascii=False, indent=2)
    if action == "prepare_minimax_video":
        return json.dumps(prepare_minimax_video(prompt=str(args.get("prompt", "")),
            model=str(args.get("minimax_model", "MiniMax-H3-Max")),
            duration_seconds=int(args.get("duration_seconds", 5)),
            resolution=str(args.get("resolution", "480P")), ratio=str(args.get("ratio", "9:16"))), ensure_ascii=False, indent=2)
    if action == "confirm_minimax_video":
        return json.dumps(confirm_minimax_video(str(args.get("proposal_id", "")),
            str(args.get("confirmation_phrase", ""))), ensure_ascii=False, indent=2)
    if action == "minimax_video_status":
        return json.dumps(minimax_task_status(str(args.get("task_id", ""))), ensure_ascii=False, indent=2)
    return "Content action draft/plan/schedule/list/prepare_video/confirm_video/video_status/prepare_minimax_video/confirm_minimax_video/minimax_video_status olmalı. Video üretimi ücretlidir; kullanıcı onayı olmadan başlatılmaz. Schedule yerel plandır; otomatik yayınlamaz."
