"""Deterministic, API-free local brain for JARVIS essentials.

The local brain is intentionally predictable: it can answer and persist basic
local requests without a cloud account. It never claims that an external action
or a general AI task was completed when it was not.
"""

from __future__ import annotations

import ast
import json
import math
import operator
import os
import re
import shutil
import socket
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path


@dataclass(frozen=True)
class LocalReply:
    text: str
    handled: bool = True


def _clean(text: str) -> str:
    return " ".join(str(text or "").casefold().split())


def _data_dir() -> Path:
    configured = os.environ.get("JARVIS_LOCAL_BRAIN_DIR")
    if configured:
        return Path(configured).expanduser()
    try:
        from core.paths import memory_dir

        return memory_dir() / "local_brain"
    except Exception:
        return Path.home() / ".jarvis" / "local_brain"


def _records(name: str) -> Path:
    path = _data_dir() / name
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


def _append_record(name: str, value: str) -> None:
    with _records(name).open("a", encoding="utf-8") as handle:
        handle.write(json.dumps({"at": datetime.now().isoformat(timespec="seconds"), "text": value}, ensure_ascii=False) + "\n")


def _recent_records(name: str, limit: int = 8) -> list[str]:
    path = _records(name)
    if not path.exists():
        return []
    rows: list[str] = []
    for line in path.read_text(encoding="utf-8").splitlines()[-limit:]:
        try:
            rows.append(str(json.loads(line).get("text", "")))
        except json.JSONDecodeError:
            continue
    return [row for row in rows if row]


def _search_records(name: str, query: str, limit: int = 8) -> list[str]:
    """Search local JSONL records without a model or network."""
    needle = _clean(query)
    if not needle:
        return _recent_records(name, limit)
    path = _records(name)
    if not path.exists():
        return []
    matches: list[str] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        try:
            value = str(json.loads(line).get("text", ""))
        except json.JSONDecodeError:
            continue
        if needle in _clean(value):
            matches.append(value)
    return matches[-limit:]


def _workspace_files(pattern: str, limit: int = 20) -> list[Path]:
    """Return a bounded, read-only search in the configured project folder."""
    root = Path(os.environ.get("JARVIS_WORKSPACE", Path.cwd())).expanduser()
    if not root.exists() or not root.is_dir():
        return []
    wanted = _clean(pattern).replace(" ", "*")
    results: list[Path] = []
    try:
        for path in root.rglob("*"):
            if len(results) >= limit:
                break
            if path.is_file() and (wanted in _clean(path.name) or path.match(pattern)):
                results.append(path)
    except OSError:
        return results
    return results


def _reminder_text(raw: str) -> tuple[str, str] | None:
    """Parse simple local reminders such as 'yarın 09:00 toplantı'."""
    match = re.match(r"^(?:hatırlat|hatırlatıcı)\s+(?:(yarın)\s+)?(\d{1,2})(?::(\d{2}))?\s+(.+)$", raw, re.I)
    if not match:
        return None
    tomorrow, hour, minute, message = match.groups()
    when = datetime.now().replace(hour=int(hour), minute=int(minute or 0), second=0, microsecond=0)
    if tomorrow or when <= datetime.now():
        when += timedelta(days=1)
    return when.isoformat(timespec="minutes"), message.strip()


def _status() -> str:
    try:
        host = socket.gethostname()
        total, used, free = shutil.disk_usage(Path.home())
        disk_gb = free / (1024**3)
        local_servers = [name for name in ("ollama", "llama-server", "lmstudio") if shutil.which(name)]
        model = ", ".join(local_servers) if local_servers else "yerel model sunucusu bulunamadı"
        return (
            f"API'siz yerel mod aktif. Bilgisayar: {host}. "
            f"Saat: {datetime.now().strftime('%d.%m.%Y %H:%M')}. "
            f"Boş disk: {disk_gb:.1f} GB. Yerel seçenek: {model}."
        )
    except Exception:
        return "API'siz yerel mod aktif; sistem durumu sınırlı okunabildi."


_BINOPS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.FloorDiv: operator.floordiv,
    ast.Mod: operator.mod,
    ast.Pow: operator.pow,
}


def _calculate(expression: str) -> float | int:
    def visit(node: ast.AST) -> float | int:
        if isinstance(node, ast.Expression):
            return visit(node.body)
        if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
            return node.value
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.UAdd, ast.USub)):
            value = visit(node.operand)
            return value if isinstance(node.op, ast.UAdd) else -value
        if isinstance(node, ast.BinOp) and type(node.op) in _BINOPS:
            left, right = visit(node.left), visit(node.right)
            if abs(right) > 10**12 or abs(left) > 10**12:
                raise ValueError("sayı sınırı")
            return _BINOPS[type(node.op)](left, right)
        raise ValueError("desteklenmeyen ifade")

    result = visit(ast.parse(expression.replace(",", "."), mode="eval"))
    if isinstance(result, float) and result.is_integer():
        return int(result)
    return result


def respond(text: str) -> LocalReply:
    """Answer safe, deterministic Turkish commands locally and persist notes/tasks."""
    raw = str(text or "").strip()
    q = _clean(raw)
    if not q:
        return LocalReply("API'siz yerel beyin hazır. Bir komut yazabilirsin.")

    if any(x in q for x in ("durum", "sistem durumu", "status", "nasılsın", "hazır mısın")):
        return LocalReply(_status())
    if any(x in q for x in ("ne yapabiliyorsun", "yardım", "help", "komutlar")):
        return LocalReply(
            "Temel yerel JARVIS komutları: durum, tarih-saat, hesapla, plan yap, "
            "not al/hatırla, not ara, görev ekle/tamamla, görevlerimi göster, "
            "hatırlatıcı kur, dosya ara, YouTube planı/fikri kaydı ve YouTube RPM gelir tahmini. "
            "Bunlar API anahtarı olmadan çalışır. İnternet, Gmail, canlı ses veya "
            "genel sohbet gibi dış bağlantılar ise ayrıca izin ya da yerel model ister."
        )
    if any(x in q for x in ("saat kaç", "tarih ne", "bugün hangi gün", "tarih saat")):
        return LocalReply(datetime.now().strftime("Yerel saat ve tarih: %d.%m.%Y %H:%M"))
    if q.startswith(("hesapla ", "hesap ", "kaç eder ")):
        expression = re.sub(r"^(hesapla|hesap|kaç eder)\s*", "", raw, flags=re.I).strip()
        try:
            return LocalReply(f"Sonuç: {_calculate(expression)}")
        except Exception:
            return LocalReply("Bu hesabı güvenli yerel hesaplayıcıyla çözemiyorum; ifadeyi sadeleştir.")
    if any(x in q for x in ("api gerekiyor", "api gerekli mi", "api olmadan", "apiyi sil", "api'yi sil")):
        return LocalReply("Temel yerel komutlar API gerektirmez. Bu modda API anahtarı kullanılmıyor; bulut ve dış hesap özellikleri ayrı bağlantı ister.")
    if q.startswith(("youtube fikir ekle ", "kanal fikri ekle ")):
        idea = re.sub(
            r"^(youtube fikir ekle|kanal fikri ekle)\s*:?[ ]*", "", raw, flags=re.I
        ).strip()
        if not idea:
            return LocalReply("Kaydetmem için YouTube video fikrini de yaz.")
        _append_record("youtube_ideas.jsonl", idea[:600])
        return LocalReply(f"YouTube video fikri yerel olarak kaydedildi: {idea[:600]}")
    if any(
        x in q
        for x in ("youtube fikirlerim", "youtube fikir listesi", "kanal fikirlerim")
    ):
        ideas = _recent_records("youtube_ideas.jsonl", 20)
        return LocalReply(
            "Yerel YouTube fikirlerin:\n"
            + (
                "\n".join(f"- {item}" for item in ideas)
                if ideas
                else "Henüz kayıtlı fikir yok."
            )
        )
    if q.startswith(("youtube gelir hesapla ", "youtube gelir tahmini ")):
        parts = raw.split()
        if len(parts) < 6:
            return LocalReply(
                "Kullanım: youtube gelir hesapla <görüntülenme> <düşük RPM> <yüksek RPM> <para birimi>. Örnek: youtube gelir hesapla 100000 20 50 TRY"
            )
        try:
            views, low, high = (
                float(parts[-4].replace(",", ".")),
                float(parts[-3].replace(",", ".")),
                float(parts[-2].replace(",", ".")),
            )
            if (
                not all(math.isfinite(value) for value in (views, low, high))
                or not views.is_integer()
                or min(views, low, high) < 0
                or high < low
            ):
                raise ValueError
            currency = parts[-1].upper()
            estimate_low, estimate_high = views / 1000 * low, views / 1000 * high
            return LocalReply(
                f"Varsayıma dayalı tahmin: {views:,.0f} görüntülenme ve {low:g}–{high:g} {currency} RPM ile "
                f"yaklaşık {estimate_low:,.2f}–{estimate_high:,.2f} {currency}. Bu garanti veya YouTube Analytics verisi değildir; gerçek gelir değişebilir."
            )
        except (ValueError, OverflowError):
            return LocalReply(
                "Görüntülenme sayısını tam sayı; RPM değerlerini sonlu, sıfır veya pozitif sayılar olarak gir. Yüksek RPM düşük olandan küçük olmasın."
            )
    if q.startswith(
        (
            "youtube plan ",
            "youtube planı ",
            "youtube kanal planı ",
            "youtube otomasyon planı ",
        )
    ):
        topic = (
            re.sub(
                r"^youtube\s+(planı?|kanal planı|otomasyon planı)\s*:?[ ]*",
                "",
                raw,
                flags=re.I,
            ).strip()
            or "hedef kitlen"
        )
        return LocalReply(
            f"API'siz yerel YouTube çalışma planı — {topic}:\n"
            "1) Hedef izleyiciyi ve tek bir sorunu tanımla. 2) Üç özgün içerik sütunu seç. "
            "3) Haftalık ritim belirle: sürdürülebilir bir ana video ve ondan türetilmiş kısa klip taslakları. "
            "4) Her fikir için başlık seçenekleri, ilk 15 saniyelik kanca, bölüm taslağı, açıklama, altyazı ve küçük resim konsepti hazırla. "
            "5) Yayın tarihini saat dilimiyle kaydet; telif, sponsorluk/affiliate beyanı, çocuklara yönelik içerik ve topluluk kurallarını kontrol et. "
            "6) YouTube Studio'da son kontrolü yap, yayımla ve gerçek görüntülenme/izlenme süresi/gelir verisini haftalık kaydet. "
            "Bu yerel mod YouTube'a yükleme yapmaz veya sonuç/gelir garantisi vermez."
        )
    if any(x in q for x in ("plan yap", "planla", "adımlara ayır")):
        goal = re.sub(r"\b(plan yap|planla|adımlara ayır)\b", "", raw, flags=re.I).strip(" :") or "verilen hedef"
        return LocalReply(
            f"Yerel plan taslağı — {goal}: 1) hedefi netleştir, 2) güvenli alt görevleri ayır, "
            "3) dosya ve bağımlılıkları kontrol et, 4) her adımı test et, 5) sonucu kaydet. "
            "Gmail gibi dış hesap adımlarında OAuth/izin gerekir."
        )
    if q.startswith(("not al ", "hatırla ", "şunu hatırla ")):
        note = re.sub(r"^(not al|hatırla|şunu hatırla)\s*:?\s*", "", raw, flags=re.I).strip()
        if not note:
            return LocalReply("Kaydetmem için not metnini de yazmalısın.")
        _append_record("notes.jsonl", note)
        return LocalReply(f"Notu yerel hafızaya kaydettim: {note}")
    reminder = _reminder_text(raw)
    if reminder:
        when, message = reminder
        _append_record("reminders.jsonl", f"{when} | {message}")
        return LocalReply(f"Hatırlatıcıyı yerel olarak kaydettim: {when} — {message}")
    if q.startswith(("not ara ", "hafızada ara ", "geçmişte ara ")):
        query = re.sub(r"^(not ara|hafızada ara|geçmişte ara)\s*:?[ ]*", "", raw, flags=re.I).strip()
        matches = _search_records("notes.jsonl", query)
        return LocalReply("Eşleşen yerel notlar:\n" + ("\n".join(f"- {item}" for item in matches) if matches else "Eşleşme bulunamadı."))
    if any(x in q for x in ("notlarımı göster", "notlarım", "hafızanı göster", "hafızam")):
        notes = _recent_records("notes.jsonl")
        return LocalReply("Yerel notların:\n" + ("\n".join(f"- {item}" for item in notes) if notes else "Henüz kayıtlı not yok."))
    if q.startswith(("görev ekle ", "görev oluştur ", "yapılacak ekle ")):
        task = re.sub(r"^(görev ekle|görev oluştur|yapılacak ekle)\s*:?\s*", "", raw, flags=re.I).strip()
        if not task:
            return LocalReply("Eklemem için görev metnini de yazmalısın.")
        _append_record("tasks.jsonl", task)
        return LocalReply(f"Görevi yerel görev listesine kaydettim: {task}")
    if q.startswith(("görevi tamamla ", "görev tamamlandı ")):
        task = re.sub(r"^(görevi tamamla|görev tamamlandı)\s*:?[ ]*", "", raw, flags=re.I).strip()
        if not task:
            return LocalReply("Tamamlanan görevin adını da yazmalısın.")
        _append_record("completed_tasks.jsonl", task)
        return LocalReply(f"Görevi tamamlandı olarak yerel kayda aldım: {task}")
    if any(x in q for x in ("görevlerimi göster", "görev listesi", "yapılacaklar")):
        tasks = _recent_records("tasks.jsonl")
        return LocalReply("Yerel görevlerin:\n" + ("\n".join(f"- {item}" for item in tasks) if tasks else "Henüz kayıtlı görev yok."))
    if q.startswith(("hatırlatıcılar", "hatırlatmalar", "hatırlatıcı listesi")):
        reminders = _recent_records("reminders.jsonl", 20)
        return LocalReply("Yerel hatırlatıcılar:\n" + ("\n".join(f"- {item}" for item in reminders) if reminders else "Henüz hatırlatıcı yok."))
    if q.startswith(("dosya ara ", "dosyayı bul ", "klasörde ara ")):
        pattern = re.sub(r"^(dosya ara|dosyayı bul|klasörde ara)\s*:?[ ]*", "", raw, flags=re.I).strip()
        if not pattern:
            return LocalReply("Aramam için dosya adını veya uzantısını yazmalısın.")
        found = _workspace_files(pattern)
        return LocalReply("Bulunan dosyalar:\n" + ("\n".join(f"- {item}" for item in found) if found else "Eşleşen dosya bulunamadı."))
    if any(x in q for x in ("hafızanı", "hatırlıyor musun", "konuşmaları")):
        return LocalReply("Konuşma ve yerel not/görev kayıtları cihazdaki hafıza klasöründe tutulur.")

    return LocalReply(
        "Bu istek genel bir model veya harici bağlantı gerektiriyor; yerel kurallarla güvenilir biçimde tamamlayamıyorum. Yerel beyin temel komutları API’siz çalıştırır ve dış servise bağlanmadan başarı uydurmaz.",
        handled=False,
    )
