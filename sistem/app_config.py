from __future__ import annotations

import json
import os
from pathlib import Path


from app_paths import data_path

# Kullanici anahtarlarini yazar → veri koku (exe'de paketin ici degil)
CONFIG_PATH = data_path("config", "api_keys.json")
CONFIG_DIR = CONFIG_PATH.parent
BASE_DIR = CONFIG_DIR.parent


DEFAULT_CONFIG = {
    "gemini_api_key": "",
    "voice": "Charon",
    "youtube_api_key": "",
    "youtube_channel_handle": "",
    # Windows takvim/animsatici arka ucu:
    #   "auto"    → Outlook zaten aciksa onu, degilse JARVIS yerel takvimini kullan
    #   "outlook" → Outlook'u zorla (gerekirse baslatir)
    #   "local"   → her zaman JARVIS yerel takvimi
    "calendar_backend": "auto",
    # Telefondan INTERNET uzerinden erisim (cloudflared tuneli).
    # VARSAYILAN ACIK. Sebep: kapaliyken telefon yalnizca ayni Wi-Fi'dan
    # baglanabiliyor ve kendinden imzali sertifika yuzunden tarayici
    # "bu baglanti ozel degil" uyarisi veriyor; ayrica IP degisince adres
    # gecersiz oluyor. Tunel ile gercek sertifikali, her yerden calisan bir
    # adres uretiliyor. Sunucu YALNIZCA kullanici "JARVIS TELEFON"u
    # baslattiginda calisir; adres token ile korunur.
    # Kapatmak icin: false yap → yalnizca ayni Wi-Fi agindan erisilir.
    "web_remote_access": True,
    # Hava durumu konumu. Bos birakilirsa bulundugun sehir otomatik bulunur.
    "weather_location": "",
}


def load_app_config() -> dict:
    config = dict(DEFAULT_CONFIG)
    try:
        raw = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return config
    except (OSError, UnicodeDecodeError, json.JSONDecodeError, TypeError):
        # Bozuk/erişilemeyen ayar dosyası uygulamayı başlatmamalı; güvenli
        # varsayılanlarla devam et ve API anahtarı ekranını göster.
        return config
    if isinstance(raw, dict):
        config.update(raw)
    for key_name in ("gemini_api_key", "youtube_api_key"):
        value = config.get(key_name, "")
        config[key_name] = value.strip() if isinstance(value, str) else ""
    return config


def save_app_config(updates: dict) -> dict:
    config = load_app_config()
    for key, value in (updates or {}).items():
        if value is None:
            continue
        config[key] = value
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    temp_path = CONFIG_PATH.with_name(CONFIG_PATH.name + ".tmp")
    try:
        temp_path.write_text(
            json.dumps(config, indent=4, ensure_ascii=False),
            encoding="utf-8",
        )
        temp_path.replace(CONFIG_PATH)
        # API anahtarlarını Unix/macOS üzerinde yalnızca kullanıcı okuyabilsin.
        # Windows'ta chmod etkisiz olsa da kayıt akışı aynı kalır.
        try:
            CONFIG_PATH.chmod(0o600)
        except OSError:
            pass
    except Exception:
        try:
            temp_path.unlink(missing_ok=True)
        except OSError:
            pass
        raise
    return config


def get_app_config_value(key: str, default=None):
    return load_app_config().get(key, default)


def has_gemini_api_key() -> bool:
    values = (get_app_config_value("gemini_api_key", ""), os.environ.get("GEMINI_API_KEY"))
    for value in values:
        if not isinstance(value, str):
            continue
        value = value.strip()
        if value and value.casefold() not in {
            "none", "null", "undefined", "your_api_key", "your-api-key", "changeme"
        }:
            return True
    return False
