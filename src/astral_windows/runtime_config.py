"""Сборка рабочего конфига mihomo из профиля и настроек.

Гарантии прокси-сервера:
  * mixed-port (SOCKS5 + HTTP) по умолчанию слушает только 127.0.0.1
    (allow-lan: false, bind-address: 127.0.0.1);
  * при включённой настройке allow_lan — allow-lan: true, bind-address: *
    (прокси доступен другим устройствам в локальной сети);
  * остальные входящие порты (port/socks-port/http-port/redir/tproxy) убираются;
  * external-controller всегда только на 127.0.0.1 и с секретом.
"""

from __future__ import annotations

import shutil
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

from . import converter, rules, util

GROUP_NAME = "ASTRAL"
VK_PROXY_NAME = "WLB"

_PRIVATE_RULES = [
    "IP-CIDR,10.0.0.0/8,DIRECT,no-resolve",
    "IP-CIDR,172.16.0.0/12,DIRECT,no-resolve",
    "IP-CIDR,192.168.0.0/16,DIRECT,no-resolve",
    "IP-CIDR,127.0.0.0/8,DIRECT,no-resolve",
    "IP-CIDR,100.64.0.0/10,DIRECT,no-resolve",
]

_REMOVED_PORTS = (
    "port",
    "socks-port",
    "http-port",
    "redir-port",
    "tproxy-port",
    "mixed-port",
)

_GROUP_TYPES = {"select", "url-test", "fallback", "load-balance", "relay", "direct"}


@dataclass
class RuntimeInfo:
    main_group: str | None = None
    vpn_request: dict | None = field(default=None, repr=False)
    groups: list[dict[str, Any]] = field(default_factory=list)
    proxies: list[dict[str, Any]] = field(default_factory=list)

    def proxy_names(self) -> list[str]:
        """Имена прокси из основной группы (без вложенных групп и DIRECT)."""
        group = next((g for g in self.groups if g.get("name") == self.main_group), None)
        if not group:
            return [str(p.get("name", "")) for p in self.proxies if p.get("name")]
        names = []
        member_groups = {g.get("name") for g in self.groups}
        for name in group.get("proxies", []) or []:
            name = str(name)
            if name in member_groups or name in ("DIRECT", "REJECT", "PASS"):
                continue
            names.append(name)
        return names


# --------------------------------------------------------------------------- #
# VK-профиль (порт buildWlbYaml из AstralActivity.kt)
# --------------------------------------------------------------------------- #


def build_vk_profile(settings, link: str) -> str:
    exclusion = rules.build(settings.get("exclude_patterns", rules.DEFAULT_PATTERNS))
    rule_lines = list(exclusion)
    rule_lines.extend(_PRIVATE_RULES)
    if settings.get("geoip_enabled", True):
        rule_lines.append("GEOIP,RU,DIRECT")
    rule_lines.append(f"MATCH,{GROUP_NAME}")

    config: dict[str, Any] = {
        "mixed-port": util.DEFAULT_MIXED_PORT,
        "allow-lan": False,
        "mode": "rule",
        "log-level": "info",
        "external-controller": f"127.0.0.1:{util.DEFAULT_CONTROLLER_PORT}",
        "dns": {
            "enable": True,
            "enhanced-mode": "fake-ip",
            "fake-ip-range": "198.18.0.1/16",
            "nameserver": ["77.88.8.8", "1.1.1.1"],
            "fallback": ["https://1.1.1.1/dns-query"],
        },
        "proxies": [
            {
                "name": VK_PROXY_NAME,
                "type": "socks5",
                "server": util.LOCAL_HOST,
                "port": util.JOINER_SOCKS_PORT,
                "username": util.JOINER_SOCKS_USER,
                "password": util.JOINER_SOCKS_PASS,
                "udp": True,
            }
        ],
        "proxy-groups": [
            {
                "name": GROUP_NAME,
                "type": "select",
                "proxies": [VK_PROXY_NAME, "DIRECT"],
            }
        ],
        "rules": rule_lines,
    }
    header = "# Astral / VK-туннель\n# call: {}\n".format(link or "")
    return header + yaml.safe_dump(
        config, allow_unicode=True, sort_keys=False, default_flow_style=False
    )


# --------------------------------------------------------------------------- #
# Обычный профиль
# --------------------------------------------------------------------------- #


def _find_main_group(data: dict[str, Any]) -> str | None:
    groups = data.get("proxy-groups")
    group_list = [g for g in groups if isinstance(g, dict)] if isinstance(groups, list) else []
    group_names = {str(g.get("name", "")) for g in group_list}

    for rule in data.get("rules") or []:
        if not isinstance(rule, str):
            continue
        parts = [p.strip() for p in rule.split(",")]
        if parts and parts[0].upper() == "MATCH" and len(parts) > 1:
            target = parts[1]
            if target in group_names:
                return target
            return None
    for group in group_list:
        if str(group.get("type", "")).lower() == "select":
            name = str(group.get("name", ""))
            if name:
                return name
    if group_list:
        return str(group_list[0].get("name", "")) or None
    return None


def _apply_ru_rules(data: dict[str, Any], settings) -> None:
    raw_rules = data.get("rules")
    rule_list: list[str] = []
    if isinstance(raw_rules, list):
        for rule in raw_rules:
            if isinstance(rule, str):
                rule_list.append(rule)
    rule_list = [r for r in rule_list if not r.strip().startswith("GEOIP,RU")]

    extra: list[str] = [
        r
        for r in rules.build(settings.get("exclude_patterns", rules.DEFAULT_PATTERNS))
        if r not in rule_list
    ]
    if settings.get("geoip_enabled", True):
        extra.append("GEOIP,RU,DIRECT")

    match_index = next(
        (i for i, r in enumerate(rule_list) if r.strip().startswith("MATCH")), len(rule_list)
    )
    rule_list[match_index:match_index] = extra

    if not rule_list:
        main = _find_main_group(data)
        rule_list = list(_PRIVATE_RULES) + extra + [f"MATCH,{main or 'DIRECT'}"]
    data["rules"] = rule_list


def _groups_info(data: dict[str, Any]) -> list[dict[str, Any]]:
    groups = data.get("proxy-groups")
    result: list[dict[str, Any]] = []
    if isinstance(groups, list):
        for group in groups:
            if not isinstance(group, dict):
                continue
            result.append(
                {
                    "name": str(group.get("name", "")),
                    "type": str(group.get("type", "")),
                    "proxies": list(group.get("proxies", []) or []),
                }
            )
    return result


VPN_TYPES = frozenset("ss ssr vmess vless trojan hysteria hysteria2 tuic wireguard socks5 http anytls snell".split())
VPN_GROUP = "ASTRAL-VPN"


def vpn_nodes(profile_yaml: str) -> list[dict]:
    data = yaml.safe_load(profile_yaml)
    nodes = data.get("proxies") if isinstance(data, dict) else None
    if not isinstance(nodes, list):
        return []
    return [p for p in nodes if isinstance(p, dict) and isinstance(p.get("name"), str)
            and p["name"].upper() not in ("", "DIRECT", "GLOBAL", "PASS", "REJECT", "REJECT-DROP",
                                          "COMPATIBLE", VPN_GROUP)
            and str(p.get("type")) in VPN_TYPES]


def vpn_info(profile_yaml: str, kind: str, settings) -> RuntimeInfo:
    try:
        nodes = vpn_nodes(profile_yaml)
    except yaml.YAMLError as exc:
        raise ValueError("Повреждён профиль VPN") from exc
    if not nodes:
        raise ValueError("VPN требует профиль с поддерживаемыми серверами в разделе proxies")
    selected = settings.get("vpn_servers", {}).get(settings.get("active_profile"))
    nodes.sort(key=lambda p: p["name"] != selected)
    names = [p["name"] for p in nodes]
    if len(set(names)) != len(names):
        raise ValueError("Имена серверов VPN должны быть уникальными")
    return RuntimeInfo(
        main_group=VPN_GROUP,
        groups=[{"name": VPN_GROUP, "type": "select", "proxies": names}],
        vpn_request={"proxies": nodes, "vk": kind == "vk"},
    )


def build_runtime_config(
    profile_yaml: str, kind: str, settings
) -> tuple[dict[str, Any], RuntimeInfo]:
    if kind == "vk":
        data: dict[str, Any] = yaml.safe_load(profile_yaml) or {}
        if not isinstance(data, dict):
            raise ValueError("Повреждён VK-профиль")
    else:
        try:
            data = yaml.safe_load(profile_yaml)
        except yaml.YAMLError as exc:
            raise ValueError(f"Некорректный YAML профиля: {exc}") from exc
        if not isinstance(data, dict):
            raise ValueError("Профиль не является Clash/Mihomo YAML")
        if not isinstance(data.get("proxies"), list) and not data.get("proxy-providers"):
            raise ValueError("В профиле нет секции proxies")

        _apply_ru_rules(data, settings)

    # Входящие соединения и управление задаёт приложение, а не подписка.
    for key in _REMOVED_PORTS + (
        "listeners", "tun", "tunnels", "external-controller-tls",
        "external-controller-unix", "external-controller-pipe", "external-ui",
        "external-ui-url", "external-doh-server", "external-controller-cors",
    ):
        data.pop(key, None)
    if isinstance(data.get("dns"), dict):
        data["dns"].pop("listen", None)

    port = int(settings.get("mixed_port", util.DEFAULT_MIXED_PORT))
    controller_port = int(settings.get("controller_port", util.DEFAULT_CONTROLLER_PORT))
    allow_lan = bool(settings.get("allow_lan", False))
    data["mixed-port"] = port
    data["allow-lan"] = allow_lan
    data["bind-address"] = "*" if allow_lan else util.LOCAL_HOST
    data["mode"] = settings.get("mode", "rule") or "rule"
    data["log-level"] = settings.get("log_level", "info") or "info"
    data["external-controller"] = f"{util.LOCAL_HOST}:{controller_port}"
    data["secret"] = str(settings.get("controller_secret", ""))

    main_group = _find_main_group(data)
    info = RuntimeInfo(
        main_group=main_group,
        groups=_groups_info(data),
        proxies=[
            {
                "name": str(p.get("name", "")),
                "type": str(p.get("type", "")),
                "server": str(p.get("server", "")),
                "port": p.get("port"),
            }
            for p in (data.get("proxies") or [])
            if isinstance(p, dict)
        ],
    )
    return data, info


def write_runtime_config(profile_path: Path, kind: str, settings) -> RuntimeInfo:
    text = Path(profile_path).read_text(encoding="utf-8", errors="replace")
    if settings.get("vpn"):
        return vpn_info(text, kind, settings)
    data, info = build_runtime_config(text, kind, settings)
    runtime = util.runtime_config_path()
    body = yaml.safe_dump(
        data, allow_unicode=True, sort_keys=False, default_flow_style=False
    )
    runtime.write_text(body, encoding="utf-8")
    try:
        runtime.chmod(0o600)
    except OSError:
        pass
    return info


def install_bundled_geodata() -> None:
    """Копирует geoip.metadb из комплекта в домашний каталог mihomo."""
    target = util.mihomo_home() / "geoip.metadb"
    if target.exists() and target.stat().st_size > 0:
        return
    source = util.resource_dir() / "geoip.metadb"
    if source.exists():
        shutil.copyfile(source, target)
