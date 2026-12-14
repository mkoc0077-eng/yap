"""JARVIS growth connectors: local integration configuration and redacted status."""
from __future__ import annotations

import copy
import json
import os
import shutil
import sys
from pathlib import Path
from typing import Any

DEFAULT_CONFIG: dict[str, Any] = {
    "shopify": {"api_version": "2026-07", "stores": []},
    "pinterest": {"access_token": ""},
    "instagram": {"api_version": "v26.0", "user_id": "", "access_token": "", "username": "", "account_type": "", "expires_at": "", "token_source": ""},
    "tiktok": {"client_key": "", "client_secret": "", "access_token": "", "open_id": ""},
    "meta_ads": {"api_version": "v26.0", "ad_account_id": "", "access_token": "", "currency": "TRY", "minor_unit_multiplier": 100},
    "tiktok_ads": {"access_token": "", "advertiser_id": ""},
    "google_trends": {"alpha_access_token": ""},
    "amazon_sp_api": {"refresh_token": "", "lwa_client_id": "", "lwa_client_secret": "", "aws_access_key_id": "", "aws_secret_access_key": "", "region": "eu-west-1", "seller_id": ""},
    "aliexpress": {"app_key": "", "app_secret": "", "access_token": ""},
    "heygen": {"api_key": "", "avatar_id": "", "voice_id": ""},
    "runway": {"api_key": ""},
    "minimax": {"api_key": ""},
    "gmail": {"client_id": "", "client_secret": "", "refresh_token": "", "account_email": "", "accounts": [], "active_account_email": ""},
}

_LABELS = {
    "shopify": "Shopify",
    "pinterest": "Pinterest Trends",
    "instagram": "Instagram",
    "tiktok": "TikTok",
    "meta_ads": "Meta Ads",
    "tiktok_ads": "TikTok Ads",
    "google_trends": "Google Trends API",
    "amazon_sp_api": "Amazon SP-API",
    "aliexpress": "AliExpress Open Platform",
    "heygen": "HeyGen video",
    "runway": "Runway video",
    "minimax": "MiniMax video",
    "gmail": "Gmail",
}

_LAST_CONFIG_ERROR = ""
_CONFIG_MIGRATION_FAILED = False


def _repo_root() -> Path:
    return Path(__file__).resolve().parents[2]


def _inside_repo(path: Path) -> bool:
    try:
        path.resolve().relative_to(_repo_root().resolve())
        return True
    except ValueError:
        return False


def _source_user_config_path() -> Path:
    if os.name == "nt":
        base = Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local")
    else:
        base = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
    candidate = base / "JARVIS" / "config" / "business_integrations.json"
    if _inside_repo(candidate):
        candidate = Path.home() / ".config" / "JARVIS" / "config" / "business_integrations.json"
    return candidate


def _legacy_source_config_path() -> Path:
    return Path(__file__).resolve().parents[1] / "config" / "business_integrations.json"


def _secure_source_config_directory(target: Path) -> None:
    if target.resolve() != _source_user_config_path().resolve():
        return
    app_dir = target.parent.parent
    app_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
    target.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    if os.name != "nt":
        app_dir.chmod(0o700)
        target.parent.chmod(0o700)


def _merge_current_over_legacy(current: dict[str, Any], legacy: dict[str, Any]) -> dict[str, Any]:
    merged = copy.deepcopy(legacy)
    for key, value in current.items():
        if isinstance(value, dict) and isinstance(merged.get(key), dict):
            merged[key] = _merge_current_over_legacy(value, merged[key])
        else:
            merged[key] = copy.deepcopy(value)
    return merged


def _write_json_atomically(path: Path, value: dict[str, Any]) -> None:
    temporary = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    try:
        with temporary.open("w", encoding="utf-8") as stream:
            json.dump(value, stream, ensure_ascii=False, indent=2)
            stream.write("\n")
        if os.name != "nt":
            temporary.chmod(0o600)
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def _scrub_legacy_source(source: Path) -> None:
    if _inside_repo(source):
        _write_json_atomically(source, DEFAULT_CONFIG)


def _migrate_legacy_config(source: Path, target: Path) -> None:
    """Move legacy settings to private storage and scrub any source-tree credential copy."""
    global _CONFIG_MIGRATION_FAILED, _LAST_CONFIG_ERROR
    _CONFIG_MIGRATION_FAILED = False
    _LAST_CONFIG_ERROR = ""
    source_in_repo = source.is_file() and _inside_repo(source)
    legacy_data: dict[str, Any] | None = None
    try:
        if source_in_repo:
            parsed = json.loads(source.read_text(encoding="utf-8"))
            if not isinstance(parsed, dict):
                raise ValueError("Legacy integration settings must be a JSON object.")
            legacy_data = parsed

        if target.exists():
            _secure_source_config_directory(target)
            if os.name != "nt":
                target.chmod(0o600)
            if source_in_repo and legacy_data is not None:
                current = json.loads(target.read_text(encoding="utf-8"))
                if not isinstance(current, dict):
                    raise ValueError("Private integration settings must be a JSON object.")
                merged = _merge_current_over_legacy(current, legacy_data)
                if merged != current:
                    _write_json_atomically(target, merged)
                _scrub_legacy_source(source)
        elif source.is_file():
            temporary = target.with_name(f".{target.name}.{os.getpid()}.migration")
            try:
                _secure_source_config_directory(target)
                shutil.copyfile(source, temporary)
                if os.name != "nt":
                    temporary.chmod(0o600)
                try:
                    os.link(temporary, target)
                except FileExistsError:
                    pass
                except OSError:
                    created = False
                    try:
                        fd = os.open(str(target), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
                        created = True
                        with os.fdopen(fd, "wb") as destination, temporary.open("rb") as original:
                            shutil.copyfileobj(original, destination)
                    except FileExistsError:
                        pass
                    except OSError:
                        if created:
                            target.unlink(missing_ok=True)
                        raise
                if target.exists():
                    if os.name != "nt":
                        target.chmod(0o600)
                    if source_in_repo and legacy_data is not None:
                        current = json.loads(target.read_text(encoding="utf-8"))
                        if not isinstance(current, dict):
                            raise ValueError("Private integration settings must be a JSON object.")
                        merged = _merge_current_over_legacy(current, legacy_data)
                        if merged != current:
                            _write_json_atomically(target, merged)
                        _scrub_legacy_source(source)
            finally:
                temporary.unlink(missing_ok=True)
    except (OSError, ValueError, TypeError) as exc:
        _CONFIG_MIGRATION_FAILED = True
        _LAST_CONFIG_ERROR = "Eski entegrasyon ayarları güvenli kullanıcı klasörüne taşınamadı; kaynak dosya korunuyor."
        return


def config_path() -> Path:
    global _CONFIG_MIGRATION_FAILED
    legacy: Path | None = None
    override = os.environ.get("JARVIS_BUSINESS_CONFIG")
    if override:
        candidate = Path(override).expanduser()
        if not _inside_repo(candidate):
            _CONFIG_MIGRATION_FAILED = False
            return candidate
        legacy = candidate
    try:
        from app_paths import data_path
        if bool(getattr(sys, "frozen", False)):
            candidate = data_path("config", "business_integrations.json")
            if not _inside_repo(candidate):
                _CONFIG_MIGRATION_FAILED = False
                return candidate
            legacy = candidate
    except Exception:
        if bool(getattr(sys, "frozen", False)):
            candidate = Path(sys.executable).resolve().parent / "config" / "business_integrations.json"
            if not _inside_repo(candidate):
                _CONFIG_MIGRATION_FAILED = False
                return candidate
            legacy = candidate
    target = _source_user_config_path()
    if legacy is None:
        legacy = _legacy_source_config_path()
    _migrate_legacy_config(legacy, target)
    return target


def _merge(default: dict[str, Any], current: dict[str, Any]) -> dict[str, Any]:
    result = copy.deepcopy(default)
    for key, value in current.items():
        if key in result and isinstance(result[key], dict) and isinstance(value, dict):
            result[key] = _merge(result[key], value)
        else:
            result[key] = value
    return result


def save_integrations(config: dict[str, Any], path: Path | None = None) -> Path:
    """Atomically save local credentials with owner-only POSIX permissions."""
    target = path or config_path()
    if path is None and _CONFIG_MIGRATION_FAILED:
        raise OSError("Integration settings were not saved because legacy data could not be migrated safely.")
    target.parent.mkdir(parents=True, exist_ok=True)
    _secure_source_config_directory(target)
    temp = target.with_name(target.name + f".{os.getpid()}.tmp")
    raw = json.dumps(config, indent=2, ensure_ascii=False)
    fd = os.open(str(temp), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(raw)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temp, target)
        try:
            target.chmod(0o600)
        except OSError:
            pass
        return target
    except Exception:
        try:
            temp.unlink(missing_ok=True)
        except OSError:
            pass
        raise


def load_integrations(path: Path | None = None, create: bool = True) -> dict[str, Any]:
    """Load the user's private config; optionally create an empty template once."""
    global _LAST_CONFIG_ERROR
    _LAST_CONFIG_ERROR = ""
    target = path or config_path()
    try:
        current = json.loads(target.read_text(encoding="utf-8"))
        if not isinstance(current, dict):
            current = {}
    except FileNotFoundError:
        current = {}
        if create and not _CONFIG_MIGRATION_FAILED:
            try:
                save_integrations(DEFAULT_CONFIG, target)
            except OSError:
                pass
    except json.JSONDecodeError as exc:
        _LAST_CONFIG_ERROR = f"JSON biçim hatası: satır {exc.lineno}, sütun {exc.colno}. Dosyadaki fazladan tırnak/virgülü düzeltin."
        current = {}
    except OSError as exc:
        _LAST_CONFIG_ERROR = f"Ayar dosyası okunamadı: {type(exc).__name__}."
        current = {}
    return _merge(DEFAULT_CONFIG, current)


def get_provider(name: str) -> dict[str, Any]:
    cfg = load_integrations()
    value = cfg.get(name, {})
    return copy.deepcopy(value) if isinstance(value, dict) else {}


def save_gmail_account(*, client_id: str, client_secret: str, email: str, refresh_token: str,
                       path: Path | None = None) -> str:
    """Add or replace one locally authorized Gmail account without logging tokens."""
    client_id = str(client_id or "").strip()
    client_secret = str(client_secret or "").strip()
    email = str(email or "").strip().lower()
    refresh_token = str(refresh_token or "").strip()
    if not client_id or not client_secret or not refresh_token or "@" not in email:
        raise ValueError("Gmail OAuth hesabı için geçerli client bilgileri, hesap e-postası ve refresh token gerekir.")
    cfg = load_integrations(path)
    gmail = cfg.setdefault("gmail", {})
    accounts = gmail.get("accounts", [])
    accounts = [dict(item) for item in accounts if isinstance(item, dict)] if isinstance(accounts, list) else []
    updated = False
    for item in accounts:
        if str(item.get("email", "")).strip().lower() == email:
            item["refresh_token"] = refresh_token
            updated = True
            break
    if not updated:
        accounts.append({"email": email, "refresh_token": refresh_token})
    gmail.update({
        "client_id": client_id,
        "client_secret": client_secret,
        "accounts": accounts,
        "active_account_email": email,
    })
    save_integrations(cfg, path)
    return email


def list_gmail_accounts() -> list[str]:
    """Return authorized mailbox addresses only; never expose OAuth credentials."""
    gmail = get_provider("gmail")
    accounts = gmail.get("accounts", [])
    found = [str(item.get("email", "")).strip() for item in accounts
             if isinstance(item, dict) and str(item.get("email", "")).strip()] if isinstance(accounts, list) else []
    if found:
        return found
    if all(str(gmail.get(key, "") or "").strip() for key in ("client_id", "client_secret", "refresh_token")):
        return [str(gmail.get("account_email") or "legacy Gmail account")]
    return []


def get_shopify_store(selector: str, cfg: dict[str, Any] | None = None) -> dict[str, Any] | None:
    data = cfg or load_integrations()
    stores = data.get("shopify", {}).get("stores", [])
    if not isinstance(stores, list):
        return None
    needle = str(selector or "").strip().lower()
    for store in stores:
        if not isinstance(store, dict):
            continue
        name = str(store.get("name", "")).strip().lower()
        domain = str(store.get("domain", "")).strip().lower()
        if needle and needle in {name, domain}:
            return copy.deepcopy(store)
    if not needle and len(stores) == 1 and isinstance(stores[0], dict):
        return copy.deepcopy(stores[0])
    return None


def _has(provider: dict[str, Any], *keys: str) -> bool:
    return all(str(provider.get(key, "") or "").strip() for key in keys)


def _shopify_ready(store: dict[str, Any]) -> bool:
    return _has(store, "domain", "admin_access_token") or _has(store, "domain", "client_id", "client_secret")


def integration_status() -> str:
    """Return readiness only; never reveal token, key, or secret values."""
    cfg = load_integrations()
    lines = [
        "JARVIS iş entegrasyonları (anahtar değerleri gösterilmez):",
        f"OKUNAN AYAR DOSYASI: {config_path()}",
    ]
    if _LAST_CONFIG_ERROR:
        lines.append(f"AYAR DOSYASI HATASI: {_LAST_CONFIG_ERROR}")
    shop = cfg.get("shopify", {})
    stores = shop.get("stores", []) if isinstance(shop, dict) else []
    ready_stores = [s for s in stores if isinstance(s, dict) and _shopify_ready(s)]
    lines.append(f"• Shopify: {len(ready_stores)} bağlantı hazır / {len(stores) if isinstance(stores, list) else 0} mağaza tanımlı (ürünler taslak açılır).")
    checks = {
        "pinterest": (("access_token",), "Pinterest trendlerini okumak için OAuth erişimi gerekir."),
        "instagram": (("access_token", "user_id"), "Instagram profesyonel hesabı + izinli access token gerekir."),
        "tiktok": (("access_token", "open_id"), "TikTok kullanıcı OAuth'ı ve onaylanmış scope'lar gerekir."),
        "meta_ads": (("access_token", "ad_account_id"), "Meta ads_read/ads_management yetkisi ve reklam hesabı gerekir."),
        "tiktok_ads": (("access_token", "advertiser_id"), "TikTok Business uygulaması ve advertiser yetkisi gerekir."),
        "google_trends": (("alpha_access_token",), "Google Trends API halen sınırlı alpha erişimindedir."),
        "amazon_sp_api": (("refresh_token", "lwa_client_id", "lwa_client_secret", "aws_access_key_id", "aws_secret_access_key"), "Amazon SP-API yetkilendirmesi gerekir."),
        "aliexpress": (("app_key", "app_secret", "access_token"), "AliExpress geliştirici uygulaması ve API erişimi gerekir."),
        "heygen": (("api_key",), "HeyGen API erişimi ücretli kredi tüketebilir."),
        "runway": (("api_key",), "Runway API kullanımı ücretlidir; video öncesi maliyet onayı gerekir."),
        "minimax": (("api_key",), "MiniMax H3/H3 Max API kullanımı ücretlidir; her video öncesi tahmini maliyet gösterilir ve onay gerekir."),
    }
    for name, (keys, note) in checks.items():
        provider = cfg.get(name, {})
        ready = isinstance(provider, dict) and _has(provider, *keys)
        if name == "instagram" and ready and isinstance(provider, dict) and provider.get("username"):
            lines.append(f"• Instagram: bağlı (@{str(provider['username'])[:64]}) — yalnız yetkilendirilmiş profesyonel hesap.")
        else:
            lines.append(f"• {_LABELS[name]}: {'bağlı' if ready else 'bağlı değil'} — {note}")
    gmail = cfg.get("gmail", {})
    gmail_accounts = gmail.get("accounts", []) if isinstance(gmail, dict) else []
    account_count = sum(1 for item in gmail_accounts if isinstance(item, dict) and item.get("email") and item.get("refresh_token")) if isinstance(gmail_accounts, list) else 0
    if not account_count and isinstance(gmail, dict) and _has(gmail, "client_id", "client_secret", "refresh_token"):
        account_count = 1
    lines.append(f"• Gmail: {account_count} hesap bağlı — Gmail arama/taslak için ayrı Google OAuth izni gerekir.")
    lines.append("Gizli anahtarları sohbet mesajına yazmayın; yalnızca yerel dosyada saklayın ve GitHub'a yüklemeyin.")
    return "\n".join(lines)
