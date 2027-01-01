"""Проверка GitHub Releases и замена однофайловой сборки Windows."""

from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from urllib.error import HTTPError

from . import __version__

REPO = "Babloved/astral-windows"
LATEST = f"https://api.github.com/repos/{REPO}/releases/latest"
ASSET = "Astral-Windows-x64.exe"
MAX_SIZE = 200 * 1024 * 1024


@dataclass(frozen=True)
class Release:
    version: str
    url: str
    size: int
    sha256: str


def parse_release(data: dict, installed: str = __version__) -> Release | None:
    tag = data.get("tag_name", "")
    if data.get("draft") or data.get("prerelease") or not re.fullmatch(r"v[0-9]+\.[0-9]+\.[0-9]+", tag):
        return None
    version = tag[1:]
    if tuple(map(int, version.split("."))) <= tuple(map(int, installed.split("."))):
        return None
    url = f"https://github.com/{REPO}/releases/download/{tag}/{ASSET}"
    for item in data.get("assets", []):
        if item.get("name") != ASSET or item.get("browser_download_url") != url:
            continue
        digest = item.get("digest") or ""
        size = item.get("size", 0)
        if re.fullmatch(r"sha256:[a-f0-9]{64}", digest) and 0 < size <= MAX_SIZE:
            return Release(version, url, size, digest[7:])
    raise ValueError("Нет проверяемой сборки Windows x64 в последнем релизе.")


def _open(url: str):
    request = urllib.request.Request(url, headers={"User-Agent": f"Astral-Windows/{__version__}"})
    response = urllib.request.urlopen(request, timeout=25)
    if not response.url.startswith("https://"):
        response.close()
        raise ValueError("Небезопасный адрес обновления.")
    return response


def check() -> Release | None:
    try:
        with _open(LATEST) as response:
            return parse_release(json.loads(response.read(2 * 1024 * 1024)))
    except HTTPError as exc:
        if exc.code == 404:
            return None
        raise


def download(release: Release, directory: Path) -> Path:
    digest = hashlib.sha256()
    size = 0
    with tempfile.NamedTemporaryFile(dir=directory, prefix=".astral-", suffix=".tmp", delete=False) as out:
        path = Path(out.name)
    try:
        with _open(release.url) as response, path.open("wb") as out:
            while chunk := response.read(256 * 1024):
                size += len(chunk)
                if size > release.size:
                    raise ValueError("Размер обновления превышает ожидаемый.")
                digest.update(chunk)
                out.write(chunk)
        if size != release.size or digest.hexdigest() != release.sha256:
            raise ValueError("Не совпадает размер или SHA-256 обновления.")
        return path
    except Exception:
        path.unlink(missing_ok=True)
        raise


def restart(current: Path, staged: Path, release: Release) -> None:
    """Windows позволяет переименовать работающий EXE на том же диске."""
    backup = current.with_suffix(".previous.exe")
    try:
        if hashlib.sha256(staged.read_bytes()).hexdigest() != release.sha256:
            raise ValueError("Файл изменился после загрузки.")
        current.replace(backup)
        try:
            staged.replace(current)
            env = dict(os.environ, PYINSTALLER_RESET_ENVIRONMENT="1")
            subprocess.Popen([str(current), "--updated"], env=env, cwd=current.parent)
        except Exception:
            backup.replace(current)
            raise
    finally:
        staged.unlink(missing_ok=True)
