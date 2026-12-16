"""Deterministic, API-free local brain for JARVIS essentials.

The local brain is intentionally predictable: it can answer and persist basic
local requests without a cloud account. It never claims that an external action
or a general AI task was completed when it was not.
"""

from __future__ import annotations

import ast
import json
import operator
import os
import re
import shutil
import socket
from dataclasses import dataclass
from datetime import datetime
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
            "not al/hatırla, notlarımı göster, görev ekle ve görevlerimi göster. "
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
    if any(x in q for x in ("notlarımı göster", "notlarım", "hafızanı göster", "hafızam")):
        notes = _recent_records("notes.jsonl")
        return LocalReply("Yerel notların:\n" + ("\n".join(f"- {item}" for item in notes) if notes else "Henüz kayıtlı not yok."))
    if q.startswith(("görev ekle ", "görev oluştur ", "yapılacak ekle ")):
        task = re.sub(r"^(görev ekle|görev oluştur|yapılacak ekle)\s*:?\s*", "", raw, flags=re.I).strip()
        if not task:
            return LocalReply("Eklemem için görev metnini de yazmalısın.")
        _append_record("tasks.jsonl", task)
        return LocalReply(f"Görevi yerel görev listesine kaydettim: {task}")
    if any(x in q for x in ("görevlerimi göster", "görev listesi", "yapılacaklar")):
        tasks = _recent_records("tasks.jsonl")
        return LocalReply("Yerel görevlerin:\n" + ("\n".join(f"- {item}" for item in tasks) if tasks else "Henüz kayıtlı görev yok."))
    if any(x in q for x in ("hafızanı", "hatırlıyor musun", "konuşmaları")):
        return LocalReply("Konuşma ve yerel not/görev kayıtları cihazdaki hafıza klasöründe tutulur.")

    return LocalReply(
        "Bu istek genel bir model veya harici bağlantı gerektiriyor; yerel kurallarla güvenilir biçimde tamamlayamıyorum. Yerel beyin temel komutları API’siz çalıştırır ve dış servise bağlanmadan başarı uydurmaz.",
        handled=False,
    )
