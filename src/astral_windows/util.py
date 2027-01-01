"""Пути и общие константы приложения."""

from __future__ import annotations

import os
import sys
from pathlib import Path

# --- прокси -----------------------------------------------------------------
DEFAULT_MIXED_PORT = 7890
DEFAULT_CONTROLLER_PORT = 9090
JOINER_SOCKS_PORT = 10808
JOINER_SOCKS_USER = "astral"
JOINER_SOCKS_PASS = "astral"
JOINER_WS_PORT = 18080
LOCAL_HOST = "127.0.0.1"
TEST_URL = "http://www.gstatic.com/generate_204"

# --- VK ---------------------------------------------------------------------
VK_BOT_PEER_ID = "-243555972"
VK_BOT_PEER_INT = -243555972
VK_APP_ID = "6287487"
VK_API_VERSION = "5.282"
VK_LAZAR_GROUP = "243555972"
VK_BOT_CHAT_URL = "https://vk.ru/im?sel=-243555972"
VK_LOGIN_URL = "https://vk.ru"

DEFAULT_EXCLUDE_PATTERNS = (
    "*.ru, 192.168.*.*, *netcraze.net, *netcraze.io, *ozon*, "
    "*keenetic.pro, *.local, *yandex*"
)


def _env_path(name: str) -> Path | None:
    value = os.environ.get(name)
    return Path(value).expanduser() if value else None


def _home() -> Path:
    if override := _env_path("ASTRAL_HOME"):
        return override
    if getattr(sys, "frozen", False):
        return Path(sys.executable).parent / "AstralData"
    return (
        (_env_path("LOCALAPPDATA") or Path.home() / "AppData" / "Local") / "Astral"
    )


def config_dir() -> Path:
    return _home() / "config"


def data_dir() -> Path:
    return _home() / "data"


def cache_dir() -> Path:
    return _home() / "cache"


def profiles_dir() -> Path:
    return config_dir() / "profiles"


def settings_path() -> Path:
    return config_dir() / "settings.json"


def runtime_dir() -> Path:
    path = data_dir() / "runtime"
    path.mkdir(parents=True, exist_ok=True)
    return path


def runtime_config_path() -> Path:
    return runtime_dir() / "config.yaml"


def mihomo_home() -> Path:
    path = data_dir() / "mihomo"
    path.mkdir(parents=True, exist_ok=True)
    return path


def logs_dir() -> Path:
    path = cache_dir() / "logs"
    path.mkdir(parents=True, exist_ok=True)
    return path


def app_root() -> Path:
    override = _env_path("ASTRAL_ROOT")
    if override:
        return override
    if getattr(sys, "frozen", False):
        return Path(sys._MEIPASS)
    return Path(__file__).resolve().parents[2]


def bin_dir() -> Path:
    override = _env_path("ASTRAL_BIN_DIR")
    if override:
        return override
    return app_root() / "bin"


def resource_dir() -> Path:
    override = _env_path("ASTRAL_RESOURCES")
    if override:
        return override
    root = app_root()
    for candidate in (root / "share", root / "resources"):
        if candidate.exists():
            return candidate
    return root / "share"


def mihomo_binary() -> Path:
    override = _env_path("ASTRAL_MIHOMO_BIN")
    return override if override else bin_dir() / "mihomo.exe"


def relay_binary() -> Path:
    override = _env_path("ASTRAL_RELAY_BIN")
    return override if override else bin_dir() / "astral-relay.exe"


def ensure_dirs() -> None:
    for path in (config_dir(), data_dir(), cache_dir(), profiles_dir(), mihomo_home(), logs_dir()):
        path.mkdir(parents=True, exist_ok=True)


def local_ip() -> str:
    """IP этого компьютера в локальной сети (для адреса прокси на других устройствах)."""
    import socket

    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.connect(("8.8.8.8", 80))
            return sock.getsockname()[0]
    except OSError:
        pass
    try:
        return socket.gethostbyname(socket.gethostname())
    except OSError:
        return LOCAL_HOST
