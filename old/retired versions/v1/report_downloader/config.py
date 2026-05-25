"""Persistent config — URL, username, DPAPI-encrypted password, last output folder."""
from __future__ import annotations

import base64
import json
import os
from dataclasses import dataclass
from pathlib import Path

import win32crypt  # type: ignore[import-not-found]


@dataclass
class Config:
    url: str = ""
    username: str = ""
    password: str = ""
    last_output_folder: str = ""
    remember: bool = False


def default_config_path() -> Path:
    base = os.environ.get("LOCALAPPDATA", str(Path.home()))
    return Path(base) / "ReportDownloader" / "config.json"


def _encrypt(plaintext: str) -> str:
    if not plaintext:
        return ""
    blob = win32crypt.CryptProtectData(plaintext.encode("utf-8"), None, None, None, None, 0)
    return base64.b64encode(blob).decode("ascii")


def _decrypt(ciphertext_b64: str) -> str:
    if not ciphertext_b64:
        return ""
    blob = base64.b64decode(ciphertext_b64.encode("ascii"))
    _, plaintext = win32crypt.CryptUnprotectData(blob, None, None, None, 0)
    return plaintext.decode("utf-8")


def save(cfg: Config, path: Path | None = None) -> None:
    path = path or default_config_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    if cfg.remember:
        payload = {
            "url": cfg.url,
            "username": cfg.username,
            "password_encrypted": _encrypt(cfg.password),
            "last_output_folder": cfg.last_output_folder,
            "remember": True,
        }
    else:
        payload = {
            "url": cfg.url,
            "username": "",
            "password_encrypted": "",
            "last_output_folder": cfg.last_output_folder,
            "remember": False,
        }
    path.write_text(json.dumps(payload, indent=2), encoding="utf-8")


def load(path: Path | None = None) -> Config:
    path = path or default_config_path()
    if not path.exists():
        return Config()
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return Config()
    try:
        password = _decrypt(raw.get("password_encrypted", ""))
    except Exception:
        password = ""
    return Config(
        url=raw.get("url", ""),
        username=raw.get("username", ""),
        password=password,
        last_output_folder=raw.get("last_output_folder", ""),
        remember=bool(raw.get("remember", False)),
    )
