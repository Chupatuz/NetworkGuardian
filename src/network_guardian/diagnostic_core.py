"""Network Guardian: read-only network diagnostics using the Python standard library."""
from __future__ import annotations

import argparse
import base64
import http.client
import ipaddress
import json
import re
import socket
import ssl
import statistics
import struct
import secrets
import subprocess
import time
from datetime import datetime, timezone
from typing import Any


DEFAULT_TARGET = "example.com"
EXTERNAL_TEST_IP = "1.1.1.1"
TIMEOUT_SECONDS = 3.0
STABILITY_SAMPLES = 5
NETWORK_SNAPSHOT_TIMEOUT_SECONDS = 20.0


def _timed_check(function):
    started = time.perf_counter()
    try:
        result = function()
        return result, round((time.perf_counter() - started) * 1000, 2)
    except Exception as exc:
        return {"status": "error", "error": str(exc)}, round(
            (time.perf_counter() - started) * 1000, 2
        )


def get_default_gateway() -> str | None:
    """Read the IPv4 default gateway from the Windows route table."""
    try:
        completed = subprocess.run(
            ["route", "print", "-4"],
            capture_output=True,
            text=True,
            encoding="mbcs",
            errors="replace",
            timeout=TIMEOUT_SECONDS,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return None

    for line in completed.stdout.splitlines():
        columns = line.split()
        if len(columns) >= 3 and columns[0] == "0.0.0.0" and columns[1] == "0.0.0.0":
            gateway = columns[2]
            try:
                socket.inet_aton(gateway)
                if gateway != "0.0.0.0":
                    return gateway
            except OSError:
                continue
    return None


def get_local_ip(destination: str = EXTERNAL_TEST_IP) -> str | None:
    """Determine the local IPv4 address selected for an outbound route."""
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        sock.connect((destination, 53))
        return sock.getsockname()[0]
    except OSError:
        return None
    finally:
        sock.close()


def check_gateway(gateway: str | None) -> dict[str, Any]:
    if not gateway:
        return {"status": "unknown", "message": "Шлюз по умолчанию не найден."}

    try:
        completed = subprocess.run(
            ["ping", "-n", "1", "-w", "1500", gateway],
            capture_output=True,
            text=True,
            encoding="mbcs",
            errors="replace",
            timeout=2.5,
            check=False,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        return {"status": "unknown", "message": f"Не удалось выполнить ping: {exc}"}

    if completed.returncode == 0:
        return {"status": "ok", "message": "Шлюз ответил на ICMP-запрос."}
    return {
        "status": "no_reply",
        "message": (
            "Шлюз не ответил на ping. Это не доказывает неисправность: "
            "ICMP может быть отключён или фильтроваться."
        ),
    }


def check_external_connection() -> dict[str, Any]:
    """Check outbound TCP connectivity without relying on DNS."""
    with socket.create_connection((EXTERNAL_TEST_IP, 443), timeout=TIMEOUT_SECONDS):
        return {
            "status": "ok",
            "message": f"TCP-соединение с {EXTERNAL_TEST_IP}:443 установлено.",
        }


def check_connection_stability(samples: int = STABILITY_SAMPLES) -> dict[str, Any]:
    """Measure repeated TCP connection attempts; this is not ICMP packet loss."""
    if not isinstance(samples, int) or isinstance(samples, bool) or samples < 1:
        return {
            "status": "error",
            "message": "Количество попыток должно быть целым числом не меньше 1.",
        }

    durations: list[float] = []
    failures = 0

    for _ in range(samples):
        started = time.perf_counter()
        try:
            connection = socket.create_connection(
                (EXTERNAL_TEST_IP, 443), timeout=2.0
            )
            connection.close()
            durations.append((time.perf_counter() - started) * 1000)
        except OSError:
            failures += 1

    successes = len(durations)
    if successes == 0:
        status = "error"
    elif failures:
        status = "partial"
    else:
        status = "ok"

    result: dict[str, Any] = {
        "status": status,
        "attempts": samples,
        "successful_attempts": successes,
        "failed_attempts": failures,
        "failed_attempt_percent": round(failures / samples * 100, 1),
        "measurement": "TCP connection setup time; not ICMP latency or packet loss",
    }
    if durations:
        result.update(
            {
                "min_ms": round(min(durations), 2),
                "average_ms": round(statistics.mean(durations), 2),
                "max_ms": round(max(durations), 2),
            }
        )
    return result


def check_route(hostname: str, max_hops: int = 8, address_family: int = 4) -> dict[str, Any]:
    """Run a short Windows IPv4 or IPv6 traceroute."""
    if address_family not in (4, 6):
        return {"status": "error", "message": "Семейство адресов должно быть IPv4 или IPv6."}
    if not isinstance(max_hops, int) or isinstance(max_hops, bool) or not 1 <= max_hops <= 30:
        return {
            "status": "error",
            "message": "Количество узлов маршрута должно быть от 1 до 30.",
        }

    try:
        completed = subprocess.run(
            ["tracert", "-d", f"-{address_family}", "-h", str(max_hops), "-w", "700", hostname],
            capture_output=True,
            text=True,
            encoding="cp866",
            errors="replace",
            timeout=max(10.0, max_hops * 1.2 + 2.0),
            check=False,
        )
    except subprocess.TimeoutExpired:
        return {
            "status": "timeout",
            "message": "Проверка маршрута превысила допустимое время.",
        }
    except (OSError, subprocess.SubprocessError) as exc:
        return {
            "status": "error",
            "message": f"Не удалось выполнить tracert: {exc}",
        }

    if completed.returncode != 0 and not completed.stdout.strip():
        return {
            "status": "error",
            "message": (
                "Windows tracert завершился с ошибкой и не вернул вывод. "
                "Проверьте параметры команды и доступность системной утилиты."
            ),
            "destination": hostname,
            "hops": [],
            "responding_hops": 0,
            "max_hops": max_hops,
            "return_code": completed.returncode,
        }

    hops: list[dict[str, Any]] = []
    for line in completed.stdout.splitlines():
        match = re.match(r"^\s*(\d+)\s+(.*)$", line)
        if not match:
            continue
        hop_number = int(match.group(1))
        details = match.group(2).strip()
        address_match = re.search(r"(?<!\d)(?:\d{1,3}\.){3}\d{1,3}(?!\d)", details)
        response_count = len(re.findall(r"(?:<\s*)?\d+\s*(?:ms|мс)", details, flags=re.IGNORECASE))
        hops.append(
            {
                "hop": hop_number,
                "responses": response_count,
                "address": address_match.group(0) if address_match else None,
                "raw": details,
            }
        )

    responding_hops = sum(1 for hop in hops if hop["responses"] > 0)
    if responding_hops:
        status = "ok"
        message = "Получены ответы как минимум от одного узла маршрута."
    else:
        status = "no_reply"
        message = (
            "Не получено распознаваемых ответов от узлов маршрута. "
            "Маршрутизаторы могут фильтровать traceroute; это не доказывает отсутствие связи."
        )

    return {
        "status": status,
        "message": message,
        "destination": hostname,
        "hops": hops,
        "responding_hops": responding_hops,
        "max_hops": max_hops,
        "return_code": completed.returncode,
    }


def get_configured_dns_servers() -> dict[str, Any]:
    """Read configured IPv4 DNS servers per Windows network interface."""
    command = (
        "$items = Get-DnsClientServerAddress -AddressFamily IPv4 | "
        "Where-Object { $_.ServerAddresses.Count -gt 0 } | "
        "Select-Object InterfaceAlias, ServerAddresses; "
        "ConvertTo-Json -InputObject @($items) -Compress"
    )
    try:
        completed = subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command", command],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=TIMEOUT_SECONDS,
            check=False,
        )
    except subprocess.TimeoutExpired:
        return {"status": "timeout", "servers": [], "message": "Получение DNS-настроек Windows превысило время ожидания."}
    except (OSError, subprocess.SubprocessError) as exc:
        return {"status": "error", "servers": [], "message": f"Не удалось получить DNS-настройки Windows: {exc}"}

    if completed.returncode != 0:
        detail = completed.stderr.strip()
        return {
            "status": "error",
            "servers": [],
            "message": detail or "Windows не смогла вернуть список DNS-серверов.",
        }
    try:
        payload = json.loads(completed.stdout or "[]")
    except json.JSONDecodeError:
        return {"status": "error", "servers": [], "message": "Не удалось разобрать ответ PowerShell с DNS-настройками."}

    if isinstance(payload, dict):
        payload = [payload]
    servers: list[dict[str, Any]] = []
    seen: set[str] = set()
    for item in payload if isinstance(payload, list) else []:
        if not isinstance(item, dict):
            continue
        addresses = item.get("ServerAddresses", [])
        if isinstance(addresses, str):
            addresses = [addresses]
        clean_addresses = []
        for address in addresses if isinstance(addresses, list) else []:
            try:
                parsed = str(address).strip()
                socket.inet_pton(socket.AF_INET, parsed)
            except (OSError, TypeError):
                continue
            if parsed not in seen:
                seen.add(parsed)
                clean_addresses.append(parsed)
        if clean_addresses:
            servers.append({
                "interface": str(item.get("InterfaceAlias", "unknown")),
                "addresses": clean_addresses,
            })
    return {
        "status": "ok" if servers else "not_configured",
        "servers": servers,
        "message": "Настроенные IPv4 DNS-серверы получены." if servers else "IPv4 DNS-серверы не найдены.",
    }



def _items(value: Any) -> list[Any]:
    return value if isinstance(value, list) else ([] if value is None else [value])


def _optional_int(value: Any) -> int | None:
    """Convert a present numeric value without treating null/empty as zero."""
    if value is None or value == "":
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


_IPV6_DAD_STATE_NAMES = {
    "0": "invalid",
    "1": "tentative",
    "2": "duplicate",
    "3": "deprecated",
    "4": "preferred",
}


def _normalize_ipv6_address_state(value: Any) -> str:
    """Normalize Windows NL_DAD_STATE enum values and their textual names."""
    if value is None:
        return "unknown"
    raw = str(value).strip().lower()
    return _IPV6_DAD_STATE_NAMES.get(raw, raw if raw in set(_IPV6_DAD_STATE_NAMES.values()) else "unknown")


def _interface_metric_values(value: Any) -> tuple[dict[int, int], set[int]]:
    """Return only unambiguous per-interface metrics and indexes with conflicts."""
    observed: dict[int, set[int]] = {}
    for item in _items(value):
        if not isinstance(item, dict):
            continue
        index = _optional_int(item.get("InterfaceIndex"))
        metric = _optional_int(item.get("InterfaceMetric"))
        if index is None or metric is None:
            continue
        observed.setdefault(index, set()).add(metric)
    conflicts = {index for index, values in observed.items() if len(values) > 1}
    unique = {index: next(iter(values)) for index, values in observed.items() if len(values) == 1}
    return unique, conflicts


def _parse_netsh_ipv4_interface_metrics(output: Any) -> dict[int, int]:
    """Parse numeric columns from 'netsh interface ipv4 show interfaces'."""
    observed: dict[int, set[int]] = {}
    if not isinstance(output, str):
        return {}
    for line in output.splitlines():
        match = re.match(r"^\s*(\d+)\s+(\d+)\s+\d+\s+\S+\s+.+$", line)
        if not match:
            continue
        index, metric = int(match.group(1)), int(match.group(2))
        observed.setdefault(index, set()).add(metric)
    return {
        index: next(iter(values))
        for index, values in observed.items()
        if len(values) == 1
    }


def _valid_addresses(value: Any, family: int) -> list[str]:
    result = []
    af = socket.AF_INET if family == 4 else socket.AF_INET6
    for item in _items(value):
        if isinstance(item, dict) and "ServerAddresses" in item:
            result.extend(_valid_addresses(item.get("ServerAddresses"), family))
            continue
        raw = item.get("IPAddress") if isinstance(item, dict) else item
        if not raw:
            continue
        address = str(raw).split("%", 1)[0].strip()
        try:
            socket.inet_pton(af, address)
        except (OSError, TypeError):
            continue
        if address not in result:
            result.append(address)
    return result



def _valid_any_ip_addresses(value: Any) -> list[str]:
    result = []
    for family in (4, 6):
        for address in _valid_addresses(value, family):
            if address not in result:
                result.append(address)
    return result


def _parse_network_snapshot_legacy(payload: Any) -> dict[str, Any]:
    """Normalize Windows adapter, IP configuration, route, and VPN data."""
    if not isinstance(payload, dict):
        raise ValueError("Ожидался JSON-объект со снимком сети Windows.")
    configs = {}
    for item in _items(payload.get("configurations")):
        if isinstance(item, dict):
            try:
                configs[int(item["InterfaceIndex"])] = item
            except (KeyError, TypeError, ValueError):
                pass
    addresses_by_interface: dict[int, dict[int, list[str]]] = {}
    for item in _items(payload.get("ip_addresses")):
        if not isinstance(item, dict):
            continue
        try:
            idx = int(item["InterfaceIndex"])
            family = 6 if str(item.get("AddressFamily", "")).lower() in {"ipv6", "23", "6"} else 4
        except (KeyError, TypeError, ValueError):
            continue
        addresses_by_interface.setdefault(idx, {4: [], 6: []})[family].extend(
            _valid_addresses(item.get("IPAddress"), family)
        )

    dns_by_interface: dict[int, list[str]] = {}
    for item in _items(payload.get("dns_servers")):
        if not isinstance(item, dict):
            continue
        try:
            idx = int(item["InterfaceIndex"])
        except (KeyError, TypeError, ValueError):
            continue
        family = 6 if str(item.get("AddressFamily", "")).lower() in {"ipv6", "23", "6"} else 4
        dns_by_interface.setdefault(idx, []).extend(_valid_addresses(item.get("ServerAddresses"), family))

    interface_metrics, conflicting_interface_metrics = _interface_metric_values(
        payload.get("interface_metrics")
    )
    interface_metric_sources = {
        _optional_int(item.get("InterfaceIndex")): str(item.get("MetricSource") or "Get-NetIPInterface")
        for item in _items(payload.get("interface_metrics"))
        if isinstance(item, dict)
        and _optional_int(item.get("InterfaceIndex")) is not None
        and _optional_int(item.get("InterfaceMetric")) is not None
        and _optional_int(item.get("InterfaceIndex")) not in conflicting_interface_metrics
    }
    routes = {}
    for item in _items(payload.get("default_routes")):
        if isinstance(item, dict):
            try:
                idx = int(item["InterfaceIndex"])
            except (KeyError, TypeError, ValueError):
                continue
            metric = _optional_int(item.get("RouteMetric"))

            raw_interface_metric = _optional_int(item.get("InterfaceMetric"))
            observed_interface_metric = interface_metrics.get(idx)
            if idx in conflicting_interface_metrics or (
                raw_interface_metric is not None
                and observed_interface_metric is not None
                and raw_interface_metric != observed_interface_metric
            ):
                raw_interface_metric = None
                metric_source = "conflicting_observations"
            elif raw_interface_metric is not None:
                metric_source = "Get-NetRoute"
            else:
                raw_interface_metric = observed_interface_metric
                metric_source = interface_metric_sources.get(idx) if raw_interface_metric is not None else None
            interface_metric = _optional_int(raw_interface_metric)

            effective_metric = (
                metric + interface_metric
                if metric is not None and interface_metric is not None
                else None
            )

            candidate = {
                "interface_index": idx,
                "gateway": str(item.get("NextHop") or ""),
                "metric": metric,
                "interface_metric": interface_metric,
                "interface_metric_source": metric_source,
                "effective_metric": effective_metric,
            }
            previous = routes.get(idx)
            candidate_key = (
                candidate["effective_metric"] is None,
                candidate["effective_metric"] if candidate["effective_metric"] is not None
                else candidate["metric"] if candidate["metric"] is not None else 2**63 - 1,
            )
            previous_key = (
                previous["effective_metric"] is None,
                previous["effective_metric"] if previous["effective_metric"] is not None
                else previous["metric"] if previous["metric"] is not None else 2**63 - 1,
            ) if previous else None
            if previous is None or candidate_key < previous_key:
                routes[idx] = candidate

    adapters, vpn_indexes = [], set()
    for item in _items(payload.get("adapters")):
        if not isinstance(item, dict):
            continue
        try:
            idx = int(item.get("ifIndex", item.get("InterfaceIndex")))
        except (TypeError, ValueError):
            continue
        config = configs.get(idx, {})
        name = str(item.get("Name") or config.get("InterfaceAlias") or f"Интерфейс {idx}")
        description = str(item.get("InterfaceDescription") or "")
        virtual = str(item.get("Virtual", "")).lower() in {"true", "1"} or (
            item.get("HardwareInterface") is not None
            and str(item.get("HardwareInterface")).lower() not in {"true", "1"}
        )
        markers = [m for m in (
            "wintun", "wireguard", "tap-windows", "openvpn", "tailscale",
            "zerotier", "sing-box", "clash", "nordlynx", "protonvpn",
            "mullvad", "windscribe", "surfshark", "expressvpn", "ivpn",
            "private internet access", "outline", "happ tunnel",
        ) if m in description.lower()]
        if re.search(r"\b(?:tun|tap)\b", description, flags=re.IGNORECASE):
            markers.append("TUN/TAP")
        # Radmin VPN/Famatech provides an overlay LAN. Its adapter being Up
        # does not by itself indicate an Internet-routing VPN tunnel.
        overlay_markers = [
            marker for marker in ("radmin vpn", "famatech")
            if marker in description.lower()
        ]
        likely = bool(markers) and (virtual or str(item.get("Status") or "").lower() == "up")
        if likely and str(item.get("Status") or "").lower() == "up":
            vpn_indexes.add(idx)
        route = routes.get(idx)
        gateways = []
        for field in ("IPv4DefaultGateway", "IPv6DefaultGateway"):
            for gateway in _items(config.get(field)):
                if isinstance(gateway, dict) and gateway.get("NextHop"):
                    gateways.append(str(gateway["NextHop"]))
        indexed_addresses = addresses_by_interface.get(idx, {4: [], 6: []})
        ipv4_addresses = _valid_addresses(config.get("IPv4Address"), 4)
        ipv6_addresses = _valid_addresses(config.get("IPv6Address"), 6)
        for address in indexed_addresses[4]:
            if address not in ipv4_addresses:
                ipv4_addresses.append(address)
        for address in indexed_addresses[6]:
            if address not in ipv6_addresses:
                ipv6_addresses.append(address)
        dns = _valid_any_ip_addresses(config.get("DNSServer")) + _valid_any_ip_addresses(config.get("DNSServerIPv6"))
        for address in dns_by_interface.get(idx, []):
            if address not in dns:
                dns.append(address)
        adapters.append({
            "name": name, "description": description, "interface_index": idx,
            "status": str(item.get("Status") or "Unknown"),
            "mac_address": item.get("MacAddress"), "link_speed": item.get("LinkSpeed"),
            "media_type": item.get("MediaType"), "physical_media_type": item.get("PhysicalMediaType"),
            "is_virtual": virtual,
            "ipv4_addresses": ipv4_addresses,
            "ipv6_addresses": ipv6_addresses,
            "gateways": gateways, "dns_servers": dns,
            "is_default_route": route is not None,
            "route_metric": route["metric"] if route else None,
            "route_interface_metric": route["interface_metric"] if route else None,
            "route_interface_metric_source": route.get("interface_metric_source") if route else None,
            "route_effective_metric": route["effective_metric"] if route else None,
            "route_gateway": route["gateway"] if route else None,
            "vpn_likely": likely,
            "vpn_indicators": [f"описание драйвера: {m}" for m in markers],
            "network_indicators": (
                ["Radmin VPN — виртуальная overlay-сеть; не считается интернет-VPN-туннелем"]
                if overlay_markers else []
            ),
        })

    active_vpn = []
    for item in _items(payload.get("vpn_connections")):
        if isinstance(item, dict) and str(item.get("ConnectionStatus", "")).lower() == "connected":
            active_vpn.append({
                "name": str(item.get("Name") or "VPN"),
                "server": item.get("ServerAddress"),
                "tunnel_type": item.get("TunnelType"),
                "connection_status": "Connected",
            })
    if active_vpn:
        vpn_status, confidence = "connected", "high"
        vpn_message = "Windows сообщает об активном VPN-подключении."
    elif any(a["vpn_likely"] and a["status"].lower() == "up" for a in adapters):
        vpn_status, confidence = "likely", "medium"
        vpn_message = "Обнаружен активный виртуальный адаптер с признаками VPN-туннеля."
    elif isinstance(payload.get("adapters"), list) and not payload.get("collection_error"):
        vpn_status, confidence = "not_detected", "limited"
        vpn_message = "Активное VPN-подключение по доступным системным признакам не обнаружено."
    else:
        vpn_status, confidence = "unknown", "none"
        vpn_message = "Недостаточно данных для определения состояния VPN."

    default_routes = sorted(
        routes.values(),
        key=lambda r: (r["effective_metric"] is None, r["effective_metric"] if r["effective_metric"] is not None else 0),
    )
    metrics_complete = bool(default_routes) and all(r["effective_metric"] is not None for r in default_routes)
    primary_default_route = (
        default_routes[0] if len(default_routes) == 1 or metrics_complete else None
    )
    for adapter in adapters:
        adapter["is_primary_default_route"] = bool(
            primary_default_route
            and adapter["interface_index"] == primary_default_route["interface_index"]
        )
    if primary_default_route and primary_default_route["interface_index"] in vpn_indexes:
        traffic = "yes"
    elif primary_default_route and vpn_indexes:
        traffic = "no"
    else:
        traffic = "unknown"
    traffic_message = {
        "yes": "Маршрут по умолчанию с наименьшей эффективной метрикой выбран через обнаруженный VPN-интерфейс.",
        "no": "Маршрут по умолчанию с наименьшей эффективной метрикой выбран не через обнаруженный VPN-интерфейс.",
        "unknown": "Не удалось определить, использует ли маршрут по умолчанию VPN.",
    }[traffic]
    collection_error = payload.get("collection_error")
    if collection_error and not adapters and not active_vpn:
        vpn_status, confidence = "unknown", "none"
        vpn_message = "Не удалось получить список адаптеров Windows; состояние VPN неизвестно."
    return {
        "status": "partial" if collection_error else "ok",
        "adapters": adapters, "default_routes": default_routes,
        "primary_default_route": primary_default_route,
        "collection_warning": str(collection_error) if collection_error else None,
        "vpn": {"status": vpn_status, "message": vpn_message, "confidence": confidence,
                "active_connections": active_vpn, "traffic_through_vpn": traffic,
                "traffic_message": traffic_message},
        "message": "Сведения о сетевых интерфейсах Windows получены.",
    }



def _route_metric(route: dict[str, Any]) -> int | None:
    """Return a comparable metric only when both real CIM metrics are present."""
    route_metric = _optional_int(route.get("RouteMetric"))
    interface_metric = _optional_int(route.get("InterfaceMetric"))
    if route_metric is None or interface_metric is None:
        return None
    return route_metric + interface_metric


def _analyze_destination_route(
    destination_ip: str | None, routes: list[dict[str, Any]]
) -> dict[str, Any]:
    """Apply IPv4 longest-prefix match, then comparable Windows route metrics."""
    if not destination_ip:
        return {
            "status": "unavailable", "destination_ip": None,
            "selected_interface_index": None, "message": "IPv4-адрес назначения не определён; анализ маршрута пропущен.",
            "candidates": [],
        }
    try:
        destination = ipaddress.IPv4Address(destination_ip)
    except ipaddress.AddressValueError:
        return {
            "status": "invalid_destination", "destination_ip": destination_ip,
            "selected_interface_index": None, "message": "Некорректный IPv4-адрес назначения.",
            "candidates": [],
        }

    matches = []
    for route in routes:
        try:
            network = ipaddress.IPv4Network(
                str(route.get("DestinationPrefix") or ""), strict=False
            )
        except (ipaddress.AddressValueError, ipaddress.NetmaskValueError, ValueError):
            continue
        if destination in network:
            matches.append((network.prefixlen, _route_metric(route),
                            _optional_int(route.get("InterfaceIndex")), route, str(network)))

    if not matches:
        return {
            "status": "not_found", "destination_ip": str(destination),
            "selected_interface_index": None,
            "message": "В собранной таблице нет маршрута, соответствующего адресу назначения.",
            "candidates": [],
        }

    longest_prefix = max(item[0] for item in matches)
    best = [item for item in matches if item[0] == longest_prefix]
    indexes = {item[2] for item in best}
    selected = None
    method = "longest_prefix_match"
    if len(indexes) == 1 and None not in indexes:
        selected = next(iter(indexes))
    elif all(item[1] is not None and item[2] is not None for item in best):
        minimum = min(item[1] for item in best)
        winners = [item for item in best if item[1] == minimum]
        winner_indexes = {item[2] for item in winners}
        if len(winner_indexes) == 1 and None not in winner_indexes:
            selected = next(iter(winner_indexes))
            method = "longest_prefix_then_metric"

    candidates = [
        {
            "destination_prefix": item[4],
            "interface_index": item[2],
            "route_metric": _optional_int(item[3].get("RouteMetric")),
            "interface_metric": _optional_int(item[3].get("InterfaceMetric")),
            "interface_metric_source": item[3].get("InterfaceMetricSource"),
            "effective_metric": item[1],
            "next_hop": item[3].get("NextHop"),
        }
        for item in best
    ]
    return {
        "status": "selected" if selected is not None else "unknown",
        "destination_ip": str(destination),
        "selected_interface_index": selected,
        "prefix_length": longest_prefix,
        "method": method,
        "message": (
            f"Для {destination} выбран наиболее специфичный маршрут /{longest_prefix}."
            if selected is not None else
            f"Для {destination} найден маршрут /{longest_prefix}, но интерфейс нельзя выбрать однозначно: метрики неполные или равны."
        ),
        "candidates": candidates,
    }


def parse_network_snapshot(payload: Any) -> dict[str, Any]:
    """Return independent VPN-state and Windows IPv4 route-selection results."""
    if not isinstance(payload, dict):
        raise ValueError("Ожидался JSON-объект со снимком сети Windows.")
    payload = dict(payload)
    powershell_metrics, conflicting_metric_indexes = _interface_metric_values(
        payload.get("interface_metrics")
    )
    netsh_metrics = _parse_netsh_ipv4_interface_metrics(payload.get("netsh_ipv4_interfaces"))
    normalized_metrics = [
        dict(item) for item in _items(payload.get("interface_metrics"))
        if isinstance(item, dict)
    ]
    for index, metric in netsh_metrics.items():
        if index in powershell_metrics:
            if powershell_metrics[index] != metric:
                # Preserve both observations so downstream normalization marks
                # the interface metric as conflicting instead of choosing one.
                normalized_metrics.append({
                    "InterfaceIndex": index,
                    "InterfaceMetric": metric,
                    "MetricSource": "netsh interface ipv4",
                })
        elif index not in conflicting_metric_indexes:
            normalized_metrics.append({
                "InterfaceIndex": index,
                "InterfaceMetric": metric,
                "MetricSource": "netsh interface ipv4",
            })
    payload["interface_metrics"] = normalized_metrics
    result = _parse_network_snapshot_legacy(payload)
    adapters = result.get("adapters", [])
    adapter_by_index = {a["interface_index"]: a for a in adapters}
    configs = {
        _optional_int(item.get("InterfaceIndex")): item
        for item in _items(payload.get("configurations"))
        if isinstance(item, dict) and _optional_int(item.get("InterfaceIndex")) is not None
    }
    active_profiles = [
        item for item in _items(payload.get("vpn_connections"))
        if isinstance(item, dict)
        and str(item.get("ConnectionStatus", "")).lower() == "connected"
    ]
    vpn_indexes: set[int] = {
        a["interface_index"] for a in adapters
        if a.get("vpn_likely") and str(a.get("status", "")).lower() == "up"
    }
    mapped_profiles = []
    for profile in active_profiles:
        profile_name = str(profile.get("Name") or "VPN")
        supplied_index = _optional_int(profile.get("InterfaceIndex"))
        profile_index = supplied_index if supplied_index in adapter_by_index else None
        mapping_method = "profile_interface_index" if profile_index is not None else None
        if profile_index is None:
            profile_key = profile_name.casefold()
            for index, adapter in adapter_by_index.items():
                alias = str(configs.get(index, {}).get("InterfaceAlias") or "")
                adapter_name = str(adapter.get("name", "")).casefold()
                if profile_key and profile_key in {adapter_name, alias.casefold()}:
                    profile_index = index
                    mapping_method = "exact_profile_name_or_alias"
                    break
        if profile_index is not None:
            vpn_indexes.add(profile_index)
        mapped_profiles.append({
            "name": profile_name,
            "interface_index": profile_index,
            "interface_match": profile_index is not None,
            "mapping_method": mapping_method,
        })
    has_unmapped_active_profiles = any(
        not profile["interface_match"] for profile in mapped_profiles
    )

    if active_profiles:
        vpn_status, source, confidence = "confirmed", "windows_vpn_profile", "high"
        vpn_message = "Windows сообщает об активном VPN-профиле."
    elif vpn_indexes:
        vpn_status, source, confidence = "likely_active", "virtual_adapter", "medium"
        vpn_message = "Обнаружен активный виртуальный адаптер с признаками VPN-туннеля."
    elif payload.get("vpn_collection_succeeded") is False or (payload.get("collection_error") and not adapters):
        vpn_status, source, confidence = "unknown", "insufficient_data", "none"
        vpn_message = "Не удалось получить список адаптеров Windows; состояние VPN неизвестно."
    else:
        vpn_status, source, confidence = "not_detected", "system_signals", "limited"
        vpn_message = "Подходящие признаки активного VPN не обнаружены."

    interface_metric_map, conflicting_metric_indexes = _interface_metric_values(
        payload.get("interface_metrics")
    )
    interface_metric_sources = {
        _optional_int(item.get("InterfaceIndex")): str(item.get("MetricSource") or "Get-NetIPInterface")
        for item in _items(payload.get("interface_metrics"))
        if isinstance(item, dict)
        and _optional_int(item.get("InterfaceIndex")) is not None
        and _optional_int(item.get("InterfaceMetric")) is not None
    }
    all_routes = [dict(r) for r in _items(payload.get("ipv4_routes")) if isinstance(r, dict)]
    if not all_routes:
        all_routes = [dict(r) for r in _items(payload.get("default_routes")) if isinstance(r, dict)]
    for route in all_routes:
        route["DestinationPrefix"] = str(route.get("DestinationPrefix") or "0.0.0.0/0")
        index = _optional_int(route.get("InterfaceIndex"))
        route_metric_observation = _optional_int(route.get("InterfaceMetric"))
        if index in conflicting_metric_indexes or (
            route_metric_observation is not None
            and index in interface_metric_map
            and route_metric_observation != interface_metric_map[index]
        ):
            route["InterfaceMetric"] = None
            route["InterfaceMetricSource"] = "conflicting_observations"
        elif route_metric_observation is not None:
            route["InterfaceMetricSource"] = "Get-NetRoute"
        elif index in interface_metric_map:
            route["InterfaceMetric"] = interface_metric_map[index]
            route["InterfaceMetricSource"] = interface_metric_sources.get(index)
    default_routes = [r for r in all_routes if r["DestinationPrefix"] == "0.0.0.0/0"]
    split_routes = {
        prefix: [r for r in all_routes if r["DestinationPrefix"] == prefix]
        for prefix in ("0.0.0.0/1", "128.0.0.0/1")
    }
    split_complete = bool(split_routes["0.0.0.0/1"] and split_routes["128.0.0.0/1"])
    split_indexes = {
        _optional_int(r.get("InterfaceIndex"))
        for prefix in split_routes for r in split_routes[prefix]
    }
    split_index = next(iter(split_indexes)) if split_complete and len(split_indexes) == 1 else None
    split_analysis = {
        "status": "selected" if split_index is not None else (
            "ambiguous" if split_complete else "not_detected"
        ),
        "detected": split_complete, "interface_index": split_index,
        "routes": [
            {"destination_prefix": r["DestinationPrefix"],
             "interface_index": _optional_int(r.get("InterfaceIndex")),
             "next_hop": r.get("NextHop")}
            for prefix in ("0.0.0.0/1", "128.0.0.0/1")
            for r in split_routes[prefix]
        ],
        "message": (
            "Обнаружена полная пара маршрутов /1; она специфичнее маршрута /0."
            if split_index is not None else
            "Пара /1 найдена, но интерфейс нельзя определить однозначно."
            if split_complete else
            "Полная пара split-tunnel маршрутов /1 не обнаружена."
        ),
    }

    if not default_routes:
        default_analysis = {
            "status": "not_found", "selected_interface_index": None,
            "method": "route_table", "message": "IPv4 default route not found.",
        }
    else:
        ranked = []
        comparable = True
        for route in default_routes:
            index, metric = _optional_int(route.get("InterfaceIndex")), _route_metric(route)
            if index is None or metric is None:
                comparable = False
            ranked.append((metric, index, route))
        candidate_indexes = {index for _, index, _ in ranked}
        if len(candidate_indexes) == 1 and None not in candidate_indexes:
            # Even with incomplete metrics, every candidate points to one
            # interface, so interface selection is unambiguous.
            if comparable:
                minimum = min(item[0] for item in ranked)
                selected = next(item for item in ranked if item[0] == minimum)
            else:
                selected = ranked[0]
        elif comparable:
            minimum = min(item[0] for item in ranked)
            winners = [item for item in ranked if item[0] == minimum]
            winner_indexes = {item[1] for item in winners}
            selected = winners[0] if len(winner_indexes) == 1 and None not in winner_indexes else None
        else:
            selected = None
        default_analysis = {
            "status": "selected" if selected else "unknown",
            "selected_interface_index": selected[1] if selected else None,
            "method": "route_metric",
            "message": (
                "Выбран единственный маршрут /0." if len(ranked) == 1 and selected else
                "Все кандидаты /0 относятся к одному интерфейсу; выбор интерфейса однозначен."
                if selected and len(candidate_indexes) == 1 else
                "Маршрут /0 выбран по минимальной сумме RouteMetric и InterfaceMetric."
                if selected else "Метрики отсутствуют или имеется ничья между интерфейсами; маршрут /0 не выбран."
            ),
            "candidates": [
                {"interface_index": index,
                 "route_metric": _optional_int(route.get("RouteMetric")),
                 "interface_metric": _optional_int(route.get("InterfaceMetric")),
                 "interface_metric_source": route.get("InterfaceMetricSource"),
                 "effective_metric": metric, "next_hop": route.get("NextHop")}
                for metric, index, route in ranked
            ],
        }

    # Combined IPv4 route choice honours longest-prefix match, while /0 remains separately visible.
    if split_complete:
        ipv4_selection = {
            "status": "selected" if split_index is not None else "unknown",
            "selected_interface_index": split_index,
            "method": "longest_prefix_match",
            "message": split_analysis["message"],
        }
    else:
        ipv4_selection = dict(default_analysis)

    raw_find = payload.get("find_net_route")
    if isinstance(raw_find, dict):
        find_index = _optional_int(raw_find.get("InterfaceIndex"))
        if find_index is None:
            find_index = _optional_int(raw_find.get("ifIndex"))
        find_route = {
            "status": "ok" if find_index is not None else "unknown",
            "destination": (
                str(payload.get("find_net_route_destination"))
                if payload.get("find_net_route_destination") is not None
                else ("1.1.1.1" if "find_net_route_destination" not in payload else None)
            ),
            "interface_index": find_index,
            "destination_prefix": raw_find.get("DestinationPrefix"),
            "next_hop": raw_find.get("NextHop"),
            "route_metric": _optional_int(raw_find.get("RouteMetric")),
            "interface_metric": _optional_int(raw_find.get("InterfaceMetric")),
            "message": "Windows Find-NetRoute выбрал этот маршрут для контрольного адреса."
                if find_index is not None else "Find-NetRoute не вернул объект маршрута.",
        }
    else:
        find_route = {
            "status": "unknown",
            "destination": (
                str(payload.get("find_net_route_destination"))
                if payload.get("find_net_route_destination") is not None
                else ("1.1.1.1" if "find_net_route_destination" not in payload else None)
            ),
            "interface_index": None, "message": "Результат Find-NetRoute недоступен.",
        }
    destination_ip = payload.get("find_net_route_destination")
    destination_analysis = _analyze_destination_route(destination_ip, all_routes)
    find_index = find_route.get("interface_index")
    if destination_analysis.get("status") == "selected" and find_index is not None:
        destination_analysis["windows_find_net_route_interface_index"] = find_index
        destination_analysis["agreement"] = (
            "match" if destination_analysis["selected_interface_index"] == find_index
            else "mismatch"
        )
        if destination_analysis["agreement"] == "mismatch":
            destination_analysis["message"] += (
                " Внимание: результат Find-NetRoute отличается от анализа собранной таблицы."
            )
    else:
        destination_analysis["windows_find_net_route_interface_index"] = find_index
        destination_analysis["agreement"] = "unverified"

    snapshot_consistent = payload.get("snapshot_consistent")
    snapshot_consistency = {
        "status": "stable" if snapshot_consistent is True else (
            "unstable" if snapshot_consistent is False else "unverified"
        ),
        "message": (
            "Состояние адаптеров и IPv4-маршрутов совпало при контрольном чтении в конце сбора."
            if snapshot_consistent is True else
            "Сеть изменилась во время сбора; результаты выбора VPN и маршрутов не считаются достоверными."
            if snapshot_consistent is False else
            "Согласованность снимка не проверена."
        ),
        "error": payload.get("snapshot_consistency_error"),
    }
    if snapshot_consistent is False:
        vpn_status, source, confidence = "unknown", "unstable_snapshot", "none"
        vpn_message = snapshot_consistency["message"]
        default_analysis = dict(default_analysis)
        default_analysis.update({
            "status": "unstable_snapshot",
            "selected_interface_index": None,
            "message": snapshot_consistency["message"],
        })
        split_analysis = dict(split_analysis)
        split_analysis.update({
            "status": "unstable_snapshot",
            "detected": None,
            "interface_index": None,
            "message": snapshot_consistency["message"],
        })
        ipv4_selection = {
            "status": "unstable_snapshot",
            "selected_interface_index": None,
            "method": "snapshot_consistency",
            "message": snapshot_consistency["message"],
        }
        find_route = dict(find_route)
        find_route.update({
            "status": "unstable_snapshot",
            "interface_index": None,
            "traffic_through_detected_vpn": "unknown",
            "message": snapshot_consistency["message"],
        })
        destination_analysis.update({
            "status": "unstable_snapshot",
            "selected_interface_index": None,
            "agreement": "unverified",
            "traffic_through_detected_vpn": "unknown",
            "message": snapshot_consistency["message"],
        })

    def classify_route_vpn_use(interface_index: int | None) -> str:
        if interface_index is None:
            return "unknown"
        if interface_index in vpn_indexes:
            return "yes"
        # An active Windows VPN profile without a verified adapter mapping may
        # be the route in use; do not turn a missing correlation into "no".
        if has_unmapped_active_profiles:
            return "unknown"
        if vpn_status == "not_detected":
            # No detected Internet-VPN interface is selected. This is not a
            # claim that no proxy or unrecognized tunnel exists.
            return "no"
        return "no" if vpn_indexes else "unknown"

    find_traffic = classify_route_vpn_use(find_route["interface_index"])
    find_route["traffic_through_detected_vpn"] = find_traffic
    destination_analysis["traffic_through_detected_vpn"] = (
        classify_route_vpn_use(destination_analysis.get("selected_interface_index"))
        if destination_analysis.get("status") == "selected" else "unknown"
    )
    table_traffic = (
        classify_route_vpn_use(ipv4_selection.get("selected_interface_index"))
        if ipv4_selection.get("status") == "selected"
        else "unknown"
    )
    table_traffic_message = {
        "yes": "Анализ таблицы маршрутов указывает на VPN-интерфейс.",
        "no": "Выбранный маршрут таблицы не использует обнаруженный VPN-интерфейс.",
        "unknown": "Таблица маршрутов не позволяет однозначно определить использование VPN.",
    }[table_traffic]
    if find_traffic == "yes":
        find_route["message"] += " Интерфейс совпадает с обнаруженным VPN-интерфейсом."
    elif find_traffic == "no":
        find_route["message"] += " Интерфейс не совпадает с обнаруженными VPN-интерфейсами."

    for adapter in adapters:
        adapter["is_primary_default_route"] = (
            default_analysis.get("status") == "selected"
            and default_analysis.get("selected_interface_index") == adapter["interface_index"]
        )
        adapter["is_find_net_route_interface"] = (
            find_route.get("interface_index") == adapter["interface_index"]
        )

    result["vpn"] = {
        "status": vpn_status, "source": source, "confidence": confidence,
        "message": vpn_message,
        "active_connections": result.get("vpn", {}).get("active_connections", []),
        "mapped_windows_profiles": mapped_profiles,
        "tunnel_interface_indexes": sorted(vpn_indexes),
        "traffic_through_vpn": table_traffic,
        "traffic_message": table_traffic_message,
    }
    result["default_routes"] = [
        {"interface_index": _optional_int(r.get("InterfaceIndex")),
         "destination_prefix": r["DestinationPrefix"],
         "gateway": str(r.get("NextHop") or ""),
         "metric": _optional_int(r.get("RouteMetric")),
         "interface_metric": _optional_int(r.get("InterfaceMetric")),
         "interface_metric_source": r.get("InterfaceMetricSource"),
         "effective_metric": _route_metric(r)}
        for r in default_routes
    ]
    result["primary_default_route"] = (
        next((r for r in result["default_routes"]
              if r["interface_index"] == default_analysis.get("selected_interface_index")), None)
        if default_analysis.get("status") == "selected" else None
    )
    result["ipv4_routing"] = {
        "default_route_analysis": default_analysis,
        "split_tunnel_analysis": split_analysis,
        "ipv4_route_selection": ipv4_selection,
        "find_net_route": find_route,
        "destination_route_analysis": destination_analysis,
    }
    result["snapshot_consistency"] = snapshot_consistency
    if snapshot_consistent is False:
        result["status"] = "partial"
        warning = snapshot_consistency["message"]
        if snapshot_consistency.get("error"):
            warning += " " + str(snapshot_consistency["error"])
        result["collection_warning"] = " ".join(
            part for part in (result.get("collection_warning"), warning) if part
        )
    return result


def get_network_interfaces(destination_ip: str | None = EXTERNAL_TEST_IP) -> dict[str, Any]:
    """Collect Windows network state and ask Windows for the route to one IPv4 destination."""
    if destination_ip is not None:
        try:
            destination_ip = str(ipaddress.IPv4Address(destination_ip))
        except ipaddress.AddressValueError:
            return {"status": "error", "adapters": [],
                    "vpn": {"status": "unknown", "traffic_through_vpn": "unknown"},
                    "message": "Для анализа маршрута требуется корректный IPv4-адрес назначения."}
    route_target_ps = "'" + destination_ip + "'" if destination_ip else "$null"
    command = r"""
$ErrorActionPreference = 'Stop'
$routeTarget = __ROUTE_TARGET__
$adapters = @(); $configurations = @(); $routes = @(); $ipv4Routes = @(); $findNetRoute = $null; $interfaceMetrics = @(); $netshIPv4Interfaces = ''; $vpnConnections = @(); $ipAddresses = @(); $dnsServers = @()
$userVpnQuerySucceeded = $false; $allUserVpnQuerySucceeded = $false; $vpnCollectionSucceeded = $false
$snapshotConsistent = $null; $snapshotConsistencyError = $null
$errors = @()
try { $adapters = @(Get-NetAdapter -IncludeHidden | Select-Object Name,InterfaceDescription,ifIndex,Status,MacAddress,LinkSpeed,MediaType,PhysicalMediaType,Virtual,HardwareInterface) } catch { $errors += $_.Exception.Message }
try { $configurations = @(Get-NetIPConfiguration -All | Select-Object InterfaceIndex,InterfaceAlias,IPv4Address,IPv6Address,IPv4DefaultGateway,IPv6DefaultGateway,DNSServer) } catch { $errors += $_.Exception.Message }
try { $routes = @(Get-NetRoute -AddressFamily IPv4 -DestinationPrefix '0.0.0.0/0' | Select-Object InterfaceIndex,DestinationPrefix,NextHop,RouteMetric,InterfaceMetric) } catch { $errors += $_.Exception.Message }
try { $ipv4Routes = @(Get-NetRoute -AddressFamily IPv4 | Select-Object InterfaceIndex,DestinationPrefix,NextHop,RouteMetric,InterfaceMetric) } catch { $errors += $_.Exception.Message }
if ($null -ne $routeTarget) { try { $found = @(Find-NetRoute -RemoteIPAddress $routeTarget -ErrorAction Stop); $findNetRoute = @($found | Where-Object { $_.CimClass.CimClassName -eq 'MSFT_NetRoute' } | Select-Object -First 1 InterfaceIndex,ifIndex,DestinationPrefix,NextHop,RouteMetric,InterfaceMetric) | Select-Object -First 1 } catch { $findNetRoute = $null } }
try { $interfaceMetrics = @(Get-NetIPInterface -AddressFamily IPv4 | Select-Object InterfaceIndex,InterfaceMetric) } catch { $errors += $_.Exception.Message }
try { $netshIPv4Interfaces = (& netsh.exe interface ipv4 show interfaces 2>$null | Out-String) } catch { $netshIPv4Interfaces = '' }
try { $ipAddresses = @(Get-NetIPAddress -ErrorAction Stop | Where-Object { $_.AddressState -eq 'Preferred' -and $_.IPAddress -notlike '169.254*' } | Select-Object InterfaceIndex,IPAddress,AddressFamily) } catch { $errors += $_.Exception.Message }
try { $dnsServers = @(Get-DnsClientServerAddress -ErrorAction Stop | Where-Object { $_.ServerAddresses.Count -gt 0 } | Select-Object InterfaceIndex,AddressFamily,ServerAddresses) } catch { $errors += $_.Exception.Message }
$collectionError = ($errors -join '; ')
try { $vpnConnections = @(Get-VpnConnection -ErrorAction Stop | Select-Object Name,ServerAddress,ConnectionStatus,TunnelType,InterfaceIndex); $userVpnQuerySucceeded = $true } catch {}
try { $vpnConnections += @(Get-VpnConnection -AllUserConnection -ErrorAction Stop | Select-Object Name,ServerAddress,ConnectionStatus,TunnelType,InterfaceIndex); $allUserVpnQuerySucceeded = $true } catch {}
$vpnCollectionSucceeded = $userVpnQuerySucceeded -and $allUserVpnQuerySucceeded
try {
    $finalAdapters = @(Get-NetAdapter -IncludeHidden | Select-Object Name,InterfaceDescription,ifIndex,Status)
    $finalIPv4Routes = @(Get-NetRoute -AddressFamily IPv4 | Select-Object InterfaceIndex,DestinationPrefix,NextHop,RouteMetric,InterfaceMetric)
    $initialAdapterState = ConvertTo-Json -InputObject @($adapters | Select-Object Name,InterfaceDescription,ifIndex,Status | Sort-Object ifIndex) -Compress
    $finalAdapterState = ConvertTo-Json -InputObject @($finalAdapters | Sort-Object ifIndex) -Compress
    $initialRouteState = ConvertTo-Json -InputObject @($ipv4Routes | Sort-Object InterfaceIndex,DestinationPrefix,NextHop) -Compress
    $finalRouteState = ConvertTo-Json -InputObject @($finalIPv4Routes | Sort-Object InterfaceIndex,DestinationPrefix,NextHop) -Compress
    $snapshotConsistent = ($initialAdapterState -ceq $finalAdapterState -and $initialRouteState -ceq $finalRouteState)
} catch {
    $snapshotConsistencyError = $_.Exception.Message
    $snapshotConsistent = $null
}
[PSCustomObject]@{ adapters=$adapters; configurations=$configurations; ip_addresses=$ipAddresses; dns_servers=$dnsServers; default_routes=$routes; ipv4_routes=$ipv4Routes; find_net_route=$findNetRoute; find_net_route_destination=$routeTarget; interface_metrics=$interfaceMetrics; netsh_ipv4_interfaces=$netshIPv4Interfaces; vpn_connections=$vpnConnections; vpn_collection_succeeded=$vpnCollectionSucceeded; snapshot_consistent=$snapshotConsistent; snapshot_consistency_error=$snapshotConsistencyError; collection_error=$collectionError } | ConvertTo-Json -Depth 7 -Compress
"""
    command = command.replace("__ROUTE_TARGET__", route_target_ps)
    try:
        utf8_command = "[Console]::OutputEncoding = New-Object System.Text.UTF8Encoding($false); " + command
        completed = subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command", utf8_command],
            capture_output=True, text=True, encoding="utf-8", errors="replace",
            timeout=NETWORK_SNAPSHOT_TIMEOUT_SECONDS, check=False,
        )
    except subprocess.TimeoutExpired:
        return {"status": "timeout", "adapters": [], "vpn": {"status": "unknown", "traffic_through_vpn": "unknown"},
                "message": "Получение сведений о сетевых интерфейсах превысило время ожидания."}
    except (OSError, subprocess.SubprocessError) as exc:
        return {"status": "error", "adapters": [], "vpn": {"status": "unknown", "traffic_through_vpn": "unknown"},
                "message": f"Не удалось запросить сетевые интерфейсы Windows: {exc}"}
    if completed.returncode != 0:
        return {"status": "error", "adapters": [], "vpn": {"status": "unknown", "traffic_through_vpn": "unknown"},
                "message": completed.stderr.strip() or "Windows не смогла вернуть сведения о сетевых интерфейсах."}
    try:
        payload = json.loads(completed.stdout or "{}")
        result = parse_network_snapshot(payload)
        if payload.get("collection_error"):
            result["collection_warning"] = str(payload["collection_error"])
        return result
    except (json.JSONDecodeError, ValueError, TypeError) as exc:
        return {"status": "error", "adapters": [], "vpn": {"status": "unknown", "traffic_through_vpn": "unknown"},
                "message": f"Не удалось разобрать сведения о сетевых интерфейсах: {exc}"}


def _skip_dns_name(packet: bytes, offset: int) -> int:
    """Advance over a DNS name, including a compressed-name pointer."""
    while offset < len(packet):
        length = packet[offset]
        if length & 0xC0 == 0xC0:
            if offset + 1 >= len(packet):
                raise ValueError("Оборванный указатель DNS-имени.")
            return offset + 2
        if length & 0xC0:
            raise ValueError("Некорректная метка DNS-имени.")
        offset += 1
        if length == 0:
            return offset
        offset += length
    raise ValueError("DNS-имя выходит за границы ответа.")


def _build_dns_a_query(hostname: str, transaction_id: int) -> bytes:
    name = hostname.rstrip(".")
    if not name or len(name) > 253:
        raise ValueError("Некорректное доменное имя.")
    labels = name.split(".")
    encoded = bytearray()
    for label in labels:
        raw = label.encode("idna")
        if not raw or len(raw) > 63:
            raise ValueError("Некорректная метка доменного имени.")
        encoded.append(len(raw))
        encoded.extend(raw)
    encoded.append(0)
    return (
        struct.pack("!HHHHHH", transaction_id, 0x0100, 1, 0, 0, 0)
        + bytes(encoded)
        + struct.pack("!HH", 1, 1)
    )


def check_dns_over_udp(
    hostname: str, server: str = "1.1.1.1", timeout: float = TIMEOUT_SECONDS
) -> dict[str, Any]:
    """Query an independent DNS resolver directly over UDP (A/IN record)."""
    transaction_id = secrets.randbelow(65536)
    try:
        query = _build_dns_a_query(hostname, transaction_id)
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.settimeout(timeout)
            sock.sendto(query, (server, 53))
            packet, _ = sock.recvfrom(4096)
    except socket.timeout:
        return {"status": "timeout", "server": server, "addresses": [], "message": "DNS-сервер не ответил до истечения времени ожидания."}
    except (OSError, ValueError, UnicodeError) as exc:
        status = "connection_error" if isinstance(exc, OSError) else "error"
        return {"status": status, "server": server, "addresses": [], "message": f"Не удалось выполнить независимый DNS-запрос: {exc}"}

    try:
        if len(packet) < 12:
            raise ValueError("Слишком короткий DNS-ответ.")
        response_id, flags, questions, answers, _, _ = struct.unpack("!HHHHHH", packet[:12])
        if response_id != transaction_id or not (flags & 0x8000):
            raise ValueError("DNS-ответ не соответствует отправленному запросу.")
        rcode = flags & 0x000F
        if rcode == 3:
            return {"status": "nxdomain", "server": server, "addresses": [], "message": "DNS-сервер сообщил, что доменное имя не существует (NXDOMAIN)."}
        if rcode != 0:
            labels = {2: "SERVFAIL", 5: "REFUSED"}
            return {
                "status": "error",
                "server": server,
                "rcode": rcode,
                "message": f"DNS-сервер вернул код {labels.get(rcode, str(rcode))}.",
                "addresses": [],
            }
        offset = 12
        for _ in range(questions):
            offset = _skip_dns_name(packet, offset)
            if offset + 4 > len(packet):
                raise ValueError("Оборванная секция вопросов DNS.")
            offset += 4
        addresses: set[str] = set()
        for _ in range(answers):
            offset = _skip_dns_name(packet, offset)
            if offset + 10 > len(packet):
                raise ValueError("Оборванная запись DNS.")
            record_type, record_class, _, data_length = struct.unpack("!HHIH", packet[offset:offset + 10])
            offset += 10
            if offset + data_length > len(packet):
                raise ValueError("Данные DNS-записи выходят за границы ответа.")
            data = packet[offset:offset + data_length]
            offset += data_length
            if record_type == 1 and record_class == 1 and data_length == 4:
                addresses.add(socket.inet_ntop(socket.AF_INET, data))
        result_addresses = sorted(addresses)
        return {
            "status": "ok" if result_addresses else "no_records",
            "server": server,
            "addresses": result_addresses,
            "message": "Независимый DNS-сервер вернул IPv4-адреса." if result_addresses else "Ответ получен, но IPv4 A-записи отсутствуют.",
        }
    except (ValueError, struct.error, OSError) as exc:
        return {"status": "error", "server": server, "addresses": [], "message": f"Некорректный DNS-ответ: {exc}"}


def compare_dns_results(system_result: dict[str, Any], independent_result: dict[str, Any]) -> dict[str, Any]:
    """Compare DNS answers without treating CDN address differences as a fault."""
    if system_result.get("status") == "ok" and independent_result.get("status") == "ok":
        system_addresses = sorted(set(system_result.get("addresses", [])))
        independent_addresses = sorted(set(independent_result.get("addresses", [])))
        same = system_addresses == independent_addresses
        return {
            "status": "same" if same else "different",
            "same_addresses": same,
            "message": (
                "Оба DNS-резолвера вернули одинаковые IPv4-адреса."
                if same
                else "DNS-резолверы вернули разные адреса. Это может быть нормальным из-за CDN и географической маршрутизации."
            ),
        }
    return {
        "status": "incomplete",
        "same_addresses": None,
        "message": "Сравнение неполное: один или оба DNS-запроса не завершились успешно.",
    }


def check_dns(hostname: str) -> dict[str, Any]:
    """Resolve A/AAAA through Windows DNS Client, avoiding Winsock family limitations."""
    encoded_name = base64.b64encode(hostname.encode("utf-8")).decode("ascii")
    command = r"""
$name = [Text.Encoding]::UTF8.GetString([Convert]::FromBase64String('__HOST__'))
function Get-DnsAddressResult([string]$recordType) {
    try {
        $records = @(Resolve-DnsName -Name $name -Type $recordType -DnsOnly -ErrorAction Stop |
            Where-Object { $_.Type -eq $recordType -and $_.IPAddress })
        return [pscustomobject]@{
            addresses = @($records | ForEach-Object { [string]$_.IPAddress })
            errorCode = $null
        }
    } catch {
        $code = [int]($_.Exception.HResult -band 65535)
        return [pscustomobject]@{ addresses = @(); errorCode = $code }
    }
}
$a = Get-DnsAddressResult 'A'
$aaaa = Get-DnsAddressResult 'AAAA'
[pscustomobject]@{ ipv4 = $a; ipv6 = $aaaa } | ConvertTo-Json -Compress -Depth 5
""".replace("__HOST__", encoded_name)

    try:
        completed = subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command", command],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=TIMEOUT_SECONDS * 2,
            check=False,
        )
    except subprocess.TimeoutExpired:
        return {
            "status": "timeout", "addresses": [], "ipv6_addresses": [],
            "message": "Системный DNS Windows не ответил до истечения времени ожидания.",
        }
    except (OSError, subprocess.SubprocessError) as exc:
        return {
            "status": "error", "addresses": [], "ipv6_addresses": [],
            "message": f"Не удалось выполнить системный DNS-запрос Windows: {exc}",
        }

    if completed.returncode != 0:
        return {
            "status": "error", "addresses": [], "ipv6_addresses": [],
            "message": completed.stderr.strip()
                or "Windows DNS Client завершился с ошибкой.",
        }

    try:
        payload = json.loads(completed.stdout or "{}")
        ipv4_result = payload.get("ipv4", {})
        ipv6_result = payload.get("ipv6", {})
        if not isinstance(ipv4_result, dict) or not isinstance(ipv6_result, dict):
            raise ValueError("Некорректная структура ответа Windows DNS Client.")

        def clean_addresses(result: dict[str, Any], version: int) -> list[str]:
            raw = result.get("addresses", [])
            if isinstance(raw, str):
                raw = [raw]
            addresses = set()
            for value in raw if isinstance(raw, list) else []:
                try:
                    parsed = ipaddress.ip_address(str(value).split("%", 1)[0])
                except ValueError:
                    continue
                if parsed.version == version:
                    addresses.add(str(parsed))
            return sorted(addresses)

        addresses = clean_addresses(ipv4_result, 4)
        ipv6 = clean_addresses(ipv6_result, 6)
        error_codes = {
            _optional_int(ipv4_result.get("errorCode")),
            _optional_int(ipv6_result.get("errorCode")),
        }
        if addresses or ipv6:
            if not addresses:
                return {
                    "status": "no_ipv4_records",
                    "addresses": [],
                    "ipv6_addresses": ipv6,
                    "message": "IPv4-адресов нет, но Windows DNS Client вернул IPv6-адреса.",
                }
            return {
                "status": "ok",
                "addresses": addresses,
                "ipv6_addresses": ipv6,
                "message": "Windows DNS Client вернул IPv4-адреса."
                    + (" Также найдены IPv6-адреса." if ipv6 else ""),
            }
        if 9003 in error_codes:
            return {
                "status": "nxdomain", "addresses": [], "ipv6_addresses": [],
                "message": "Windows DNS Client сообщил, что доменное имя не существует (NXDOMAIN).",
            }
        if error_codes.intersection({1460, 1461}):
            return {
                "status": "timeout", "addresses": [], "ipv6_addresses": [],
                "message": "Системный DNS Windows временно не ответил.",
            }
        return {
            "status": "no_records", "addresses": [], "ipv6_addresses": [],
            "message": "Windows DNS Client не вернул адресов IPv4 или IPv6.",
        }
    except (json.JSONDecodeError, TypeError, ValueError) as exc:
        return {
            "status": "error", "addresses": [], "ipv6_addresses": [],
            "message": f"Не удалось разобрать ответ Windows DNS Client: {exc}",
        }


def _connect_ipv6(hostname: str, port: int, addresses: list[str]) -> tuple[socket.socket, str]:
    """Connect to a validated IPv6 literal, bypassing broken Winsock name resolution."""
    errors: list[OSError] = []
    for value in addresses:
        try:
            address = ipaddress.ip_address(str(value).split("%", 1)[0])
            if address.version != 6:
                continue
            raw = socket.socket(socket.AF_INET6, socket.SOCK_STREAM)
            raw.settimeout(TIMEOUT_SECONDS)
            try:
                raw.connect((str(address), port, 0, 0))
                return raw, str(address)
            except OSError:
                raw.close()
                raise
        except ValueError:
            continue
        except OSError as exc:
            errors.append(exc)
    detail = "; ".join(str(error) for error in errors) if errors else "Нет корректных IPv6-адресов."
    wrapped = OSError(f"Не удалось подключиться по IPv6 к {hostname}:{port}: {detail}")
    if errors:
        # Keep the original Winsock error available to the status classifier.
        raise wrapped from errors[-1]
    raise wrapped


def _ipv6_connection_failure(exc: OSError) -> dict[str, Any] | None:
    """Classify missing IPv6 routing even when a higher layer wraps the socket error."""
    pending = [exc]
    seen: set[int] = set()
    while pending:
        current = pending.pop()
        if id(current) in seen:
            continue
        seen.add(id(current))
        code = getattr(current, "winerror", None) or getattr(current, "errno", None)
        if code == 10051 or re.search(r"\\bWinError\\s+10051\\b|\\[Errno\\s+10051\\]", str(current), re.IGNORECASE):
            return {
                "status": "no_route",
                "message": "Windows сообщает, что IPv6-сеть недоступна: нет применимого маршрута или интерфейса.",
                "error": str(exc),
            }
        cause = getattr(current, "__cause__", None)
        context = getattr(current, "__context__", None)
        if isinstance(cause, OSError):
            pending.append(cause)
        if isinstance(context, OSError):
            pending.append(context)
    return None


def check_https_ipv6(hostname: str, addresses: list[str]) -> dict[str, Any]:
    """Check TCP + certificate-validated TLS over an explicitly resolved IPv6 address."""
    if not addresses:
        return {"status": "not_available", "message": "Для узла не получено IPv6 AAAA-записей."}
    try:
        raw, address = _connect_ipv6(hostname, 443, addresses)
    except OSError as exc:
        classified = _ipv6_connection_failure(exc)
        if classified:
            return classified
        raise
    context = ssl.create_default_context()
    try:
        with context.wrap_socket(raw, server_hostname=hostname) as secure:
            return {
                "status": "ok",
                "address_family": "IPv6",
                "remote_address": address,
                "tls_version": secure.version(),
                "message": "TCP и TLS успешно установлены по IPv6; сертификат проверен.",
            }
    finally:
        if not raw._closed:
            raw.close()


def check_http_ipv6(hostname: str, addresses: list[str]) -> dict[str, Any]:
    """Fetch the root page over IPv6 while retaining hostname-based TLS SNI/cert checks."""
    if not addresses:
        return {"status": "not_available", "message": "Для узла не получено IPv6 AAAA-записей."}

    class IPv6HTTPSConnection(http.client.HTTPSConnection):
        def connect(self):
            raw, address = _connect_ipv6(self.host, self.port, addresses)
            self._nghttp_ipv6_address = address
            try:
                self.sock = self._context.wrap_socket(raw, server_hostname=self.host)
            except Exception:
                raw.close()
                raise

    connection = IPv6HTTPSConnection(
        hostname, 443, timeout=TIMEOUT_SECONDS, context=ssl.create_default_context()
    )
    try:
        try:
            connection.request("GET", "/", headers={"User-Agent": "NetworkGuardian/0.1"})
        except OSError as exc:
            classified = _ipv6_connection_failure(exc)
            if classified:
                return classified
            raise
        response = connection.getresponse()
        response.read(1024)
        return {
            "status": "ok",
            "address_family": "IPv6",
            "remote_address": getattr(connection, "_nghttp_ipv6_address", None),
            "http_status": response.status,
            "reason": response.reason,
            "message": (
                "Сайт вернул HTTP-ответ по IPv6."
                if response.status < 500
                else "IPv6-соединение установлено, но сайт вернул серверную ошибку HTTP."
            ),
        }
    finally:
        connection.close()


def check_https(hostname: str) -> dict[str, Any]:
    """Check TCP + TLS to a host using the system's normal address selection."""
    context = ssl.create_default_context()
    with socket.create_connection((hostname, 443), timeout=TIMEOUT_SECONDS) as raw:
        with context.wrap_socket(raw, server_hostname=hostname) as secure:
            return {
                "status": "ok",
                "message": "TCP и TLS успешно установлены.",
                "tls_version": secure.version(),
            }


def check_http(hostname: str) -> dict[str, Any]:
    """Request the site's root page using the system's normal address selection."""
    connection = http.client.HTTPSConnection(
        hostname, 443, timeout=TIMEOUT_SECONDS, context=ssl.create_default_context()
    )
    try:
        connection.request("GET", "/", headers={"User-Agent": "NetworkGuardian/0.1"})
        response = connection.getresponse()
        response.read(1024)
        return {
            "status": "ok",
            "http_status": response.status,
            "reason": response.reason,
            "message": (
                "Сайт вернул HTTP-ответ."
                if response.status < 500
                else "Сайт доступен, но вернул серверную ошибку HTTP."
            ),
        }
    finally:
        connection.close()


def check_ipv6_route(destination: str) -> dict[str, Any]:
    """Ask Windows Find-NetRoute which interface it selects for an IPv6 destination."""
    try:
        parsed = ipaddress.ip_address(destination)
        if parsed.version != 6:
            raise ValueError("Ожидался IPv6-адрес.")
    except ValueError as exc:
        return {"status": "error", "message": f"Некорректный IPv6-адрес назначения: {exc}"}

    encoded = base64.b64encode(str(parsed).encode("ascii")).decode("ascii")
    command = r"""
$destination = [Text.Encoding]::ASCII.GetString([Convert]::FromBase64String('__DEST__'))
try {
    $route = Find-NetRoute -RemoteIPAddress $destination -ErrorAction Stop |
        Where-Object { $_.PSObject.Properties.Name -contains 'InterfaceIndex' -and $_.PSObject.Properties.Name -contains 'DestinationPrefix' } |
        Select-Object -First 1
    if ($null -eq $route) {
        @{ status = 'unknown'; message = 'Find-NetRoute не вернул маршрут IPv6.' } |
            ConvertTo-Json -Compress
    } else {
        $adapter = Get-NetAdapter -InterfaceIndex $route.InterfaceIndex -ErrorAction SilentlyContinue |
            Select-Object -First 1
        $alias = $null
        if ($adapter) { $alias = [string]$adapter.Name }
        @{
            status = 'selected'
            destination = $destination
            interface_index = [int]$route.InterfaceIndex
            interface_alias = $alias
            destination_prefix = [string]$route.DestinationPrefix
            next_hop = [string]$route.NextHop
            route_metric = $route.RouteMetric
        } | ConvertTo-Json -Compress
    }
} catch {
    @{ status = 'error'; message = $_.Exception.Message } | ConvertTo-Json -Compress
}
""".replace("__DEST__", encoded)
    try:
        completed = subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command", command],
            capture_output=True, text=True, encoding="utf-8", errors="replace",
            timeout=TIMEOUT_SECONDS * 2, check=False,
        )
    except subprocess.TimeoutExpired:
        return {"status": "timeout", "destination": str(parsed), "message": "Find-NetRoute IPv6 превысил время ожидания."}
    except (OSError, subprocess.SubprocessError) as exc:
        return {"status": "error", "destination": str(parsed), "message": f"Не удалось выполнить Find-NetRoute IPv6: {exc}"}
    if completed.returncode != 0:
        return {"status": "error", "destination": str(parsed), "message": completed.stderr.strip() or "PowerShell не смог получить IPv6-маршрут."}
    try:
        result = json.loads(completed.stdout or "{}")
        if not isinstance(result, dict):
            raise ValueError("Ожидался JSON-объект.")
        result.setdefault("destination", str(parsed))
        result.setdefault("interface_index", None)
        result.setdefault("interface_alias", None)
        return result
    except (json.JSONDecodeError, ValueError) as exc:
        return {"status": "error", "destination": str(parsed), "message": f"Некорректный ответ Find-NetRoute IPv6: {exc}"}



def _analyze_ipv6_configuration(payload: dict[str, Any], default_route_analysis: dict[str, Any], destination_route_analysis: dict[str, Any]) -> dict[str, Any]:
    """Explain IPv6 blockers while exposing assigned addresses and their DAD states."""
    if payload.get("snapshot_consistent") is not True:
        return {"status": "unknown", "reason": "snapshot_unverified", "message": "Снимок IPv6-конфигурации нестабилен или не подтверждён; причина не определяется.", "confidence": "none"}
    adapters = [x for x in _items(payload.get("adapters")) if isinstance(x, dict)]
    up_indexes = {_optional_int(x.get("ifIndex", x.get("InterfaceIndex"))) for x in adapters if str(x.get("Status", "")).lower() == "up"}
    up_indexes.discard(None)
    bindings: dict[int, set[bool]] = {}
    for item in _items(payload.get("ipv6_bindings")):
        if isinstance(item, dict):
            idx, enabled_value = _optional_int(item.get("InterfaceIndex")), item.get("Enabled")
            if idx is not None and isinstance(enabled_value, bool):
                bindings.setdefault(idx, set()).add(enabled_value)
    disabled = {i for i, values in bindings.items() if values == {False}}
    enabled = {i for i, values in bindings.items() if values == {True}}
    conflicts = {i for i, values in bindings.items() if len(values) > 1}
    connected = set()
    for item in _items(payload.get("ip_interfaces")):
        if isinstance(item, dict) and str(item.get("ConnectionState", "")).lower() == "connected":
            idx = _optional_int(item.get("InterfaceIndex"))
            if idx is not None:
                connected.add(idx)
    if not connected:
        connected = set(up_indexes)
    active_indexes = connected or up_indexes

    address_inventory: list[dict[str, Any]] = []
    address_state_counts: dict[str, int] = {}
    preferred_unicast: list[dict[str, Any]] = []
    link_local: list[dict[str, Any]] = []
    assigned_unicast: list[dict[str, Any]] = []
    for item in _items(payload.get("ip_addresses")):
        if not isinstance(item, dict):
            continue
        raw = str(item.get("IPAddress") or "").split("%", 1)[0]
        try:
            address = ipaddress.IPv6Address(raw)
        except ipaddress.AddressValueError:
            continue
        index = _optional_int(item.get("InterfaceIndex"))
        raw_state = item.get("AddressState")
        state = _normalize_ipv6_address_state(raw_state)
        address_state_counts[state] = address_state_counts.get(state, 0) + 1
        if address.is_link_local:
            address_type = "link_local"
        elif address in ipaddress.IPv6Network("fc00::/7"):
            address_type = "unique_local"
        elif address.is_unspecified or address.is_loopback or address.is_multicast:
            address_type = "special"
        else:
            address_type = "global_or_other_unicast"
        record = {
            "interface_index": index,
            "address": raw,
            "address_type": address_type,
            "address_state": state,
            "address_state_raw": str(raw_state) if raw_state is not None else None,
            "prefix_length": _optional_int(item.get("PrefixLength")),
            "prefix_origin": str(item.get("PrefixOrigin") or "unknown"),
            "active_interface": not active_indexes or index in active_indexes,
            "preferred": state == "preferred",
        }
        address_inventory.append(record)
        if record["active_interface"] and address_type == "link_local":
            link_local.append(record)
        if record["active_interface"] and address_type in {"unique_local", "global_or_other_unicast"}:
            assigned_unicast.append(record)
            if state == "preferred":
                preferred_unicast.append(record)

    active_usable = preferred_unicast
    active_binding_unknown = active_indexes - enabled - disabled - conflicts
    all_disabled = bool(up_indexes) and up_indexes.issubset(disabled) and not (up_indexes & enabled)
    default_selected = default_route_analysis.get("status") == "selected"
    probes = [x for x in _items(payload.get("gateway_probe")) if isinstance(x, dict)]
    selected_idx = default_route_analysis.get("selected_interface_index")
    probe = next((x for x in probes if _optional_int(x.get("InterfaceIndex")) == selected_idx), None)
    if probe is None and len(probes) == 1:
        probe = probes[0]
    if destination_route_analysis.get("status") == "selected" and destination_route_analysis.get("prefix_length") != 0:
        probe = None

    if all_disabled:
        reason, message, confidence = "ipv6_disabled", "Привязка IPv6 отключена на всех обнаруженных активных сетевых адаптерах.", "high"
    elif active_usable and default_route_analysis.get("status") == "not_found" and destination_route_analysis.get("status") == "not_found":
        reason, message, confidence = "no_default_route", "На интерфейсах есть предпочтительные IPv6 unicast-адреса, но маршрут IPv6 по умолчанию (::/0) не выбран. Проверьте таблицу маршрутов и настройки шлюза.", "high"
    elif not active_usable and (connected or up_indexes) and (enabled or not bindings):
        if assigned_unicast:
            message = "На активных интерфейсах обнаружены IPv6 unicast-адреса, но ни один не имеет состояние Preferred. Проверьте AddressState (например, Tentative, Deprecated или Duplicate)."
        elif link_local:
            message = "Обнаружены только link-local IPv6-адреса fe80::; они обеспечивают связь в локальном сегменте и сами по себе не дают доступ в Интернет."
        else:
            message = "На активных интерфейсах не обнаружены IPv6 unicast-адреса."
        reason, confidence = "no_usable_address", "medium" if bindings else "limited"
    elif default_selected and probe and str(probe.get("Status", "")).lower() == "no_reply":
        reason, message, confidence = "gateway_no_reply", "IPv6 default route существует, но шлюз не ответил на один ICMPv6 ping. Это не доказывает недоступность шлюза: ICMPv6 может фильтроваться.", "low"
    elif default_selected and probe and str(probe.get("Status", "")).lower() == "reply":
        reason, message, confidence = "gateway_reply", "IPv6 default route выбран, и шлюз ответил на ICMPv6 ping.", "medium"
    elif destination_route_analysis.get("status") == "selected":
        reason, message, confidence = "route_present", "Для адреса назначения найден IPv6-маршрут, хотя отдельный маршрут по умолчанию не выбран.", "medium"
    elif default_selected:
        reason, message, confidence = "route_present", "IPv6 default route выбран; доступность шлюза не удалось подтвердить отдельной проверкой.", "medium"
    else:
        reason, message, confidence = "unknown", "Недостаточно согласованных данных, чтобы установить причину отсутствия IPv6-маршрута.", "none"

    return {
        "status": reason, "reason": reason, "message": message, "confidence": confidence,
        "active_interface_indexes": sorted(active_indexes),
        "ipv6_binding_disabled_indexes": sorted(disabled),
        "ipv6_binding_enabled_indexes": sorted(enabled),
        "ipv6_binding_conflicts": sorted(conflicts),
        "ipv6_binding_unknown_active_indexes": sorted(active_binding_unknown),
        "usable_unicast_address_count": len(active_usable),
        "assigned_unicast_address_count": len(assigned_unicast),
        "link_local_address_count": len(link_local),
        "address_state_counts": address_state_counts,
        "address_inventory": address_inventory,
        "gateway_probe": probe,
    }


def _analyze_ipv6_route_table(
    destination: str, payload: dict[str, Any], vpn_indexes: set[int] | None = None
) -> dict[str, Any]:
    """Analyze IPv6 routes using longest-prefix match and Windows metric rules."""
    vpn_indexes = vpn_indexes or set()
    try:
        target = ipaddress.IPv6Address(destination)
    except ipaddress.AddressValueError:
        return {"status": "error", "message": "Некорректный IPv6-адрес назначения."}

    if payload.get("snapshot_consistent") is False:
        consistency = {
            "status": "unstable",
            "message": "Таблица IPv6-маршрутов или адаптеры изменились во время сбора; выводы подавлены.",
        }
        return {
            "status": "unstable_snapshot", "destination": str(target),
            "interface_index": None, "interface_alias": None,
            "destination_route_analysis": {"status": "unstable_snapshot", "selected_interface_index": None},
            "default_route_analysis": {"status": "unstable_snapshot", "selected_interface_index": None},
            "split_tunnel_analysis": {"status": "unstable_snapshot"},
            "find_net_route": {"status": "unstable_snapshot", "interface_index": None},
            "snapshot_consistency": consistency,
            "traffic_through_detected_vpn": "unknown",
            "message": consistency["message"],
        }
    if payload.get("collection_error"):
        return {
            "status": "error", "destination": str(target),
            "interface_index": None, "interface_alias": None,
            "message": str(payload["collection_error"]),
            "snapshot_consistency": {"status": "unverified", "message": "IPv6-снимок не удалось проверить."},
        }

    metrics_by_index: dict[int, set[int]] = {}
    for item in _items(payload.get("interface_metrics")):
        if not isinstance(item, dict):
            continue
        idx = _optional_int(item.get("InterfaceIndex"))
        metric = _optional_int(item.get("InterfaceMetric"))
        if idx is not None and metric is not None:
            metrics_by_index.setdefault(idx, set()).add(metric)
    netsh_metrics = _parse_netsh_ipv4_interface_metrics(payload.get("netsh_interfaces"))
    routes = []
    for raw in _items(payload.get("routes")):
        if not isinstance(raw, dict):
            continue
        try:
            network = ipaddress.IPv6Network(str(raw.get("DestinationPrefix") or ""), strict=False)
        except (ValueError, TypeError):
            continue
        idx = _optional_int(raw.get("InterfaceIndex"))
        route_metric = _optional_int(raw.get("RouteMetric"))
        route_interface_metric = _optional_int(raw.get("InterfaceMetric"))
        observed = metrics_by_index.get(idx, set()) if idx is not None else set()
        if len(observed) > 1 or (route_interface_metric is not None and observed and route_interface_metric not in observed):
            interface_metric = None
            metric_source = "conflicting_observations"
        elif route_interface_metric is not None:
            interface_metric = route_interface_metric
            metric_source = "Get-NetRoute"
        elif len(observed) == 1:
            interface_metric = next(iter(observed))
            metric_source = "Get-NetIPInterface"
        elif idx is not None and idx in netsh_metrics:
            interface_metric = netsh_metrics[idx]
            metric_source = "netsh interface ipv6"
        else:
            interface_metric = None
            metric_source = None
        effective = (
            route_metric + interface_metric
            if route_metric is not None and interface_metric is not None else None
        )
        routes.append({
            "network": network, "interface_index": idx,
            "destination_prefix": str(network),
            "route_metric": route_metric,
            "interface_metric": interface_metric,
            "interface_metric_source": metric_source,
            "effective_metric": effective,
            "next_hop": str(raw.get("NextHop") or ""),
        })

    def select(candidates: list[dict[str, Any]], destination_value: ipaddress.IPv6Address | None):
        matching = [
            item for item in candidates
            if destination_value is None or destination_value in item["network"]
        ]
        if not matching:
            return {
                "status": "not_found", "selected_interface_index": None,
                "candidates": [], "message": "В таблице IPv6 нет подходящего маршрута.",
            }
        prefix = max(item["network"].prefixlen for item in matching)
        best = [item for item in matching if item["network"].prefixlen == prefix]
        indexes = {item["interface_index"] for item in best}
        selected = None
        method = "longest_prefix_match"
        if len(indexes) == 1 and None not in indexes:
            selected = next(iter(indexes))
        elif all(item["effective_metric"] is not None and item["interface_index"] is not None for item in best):
            minimum = min(item["effective_metric"] for item in best)
            winners = [item for item in best if item["effective_metric"] == minimum]
            winner_indexes = {item["interface_index"] for item in winners}
            if len(winner_indexes) == 1 and None not in winner_indexes:
                selected = next(iter(winner_indexes))
                method = "longest_prefix_then_metric"
        output = [
            {key: value for key, value in item.items() if key != "network"}
            for item in best
        ]
        return {
            "status": "selected" if selected is not None else "unknown",
            "selected_interface_index": selected,
            "prefix_length": prefix, "method": method,
            "candidates": output,
            "message": (
                f"Для {target} выбран наиболее специфичный IPv6-маршрут /{prefix}."
                if selected is not None else
                f"Для {target} найден маршрут /{prefix}, но интерфейс нельзя выбрать однозначно: метрики неполные или равны."
            ),
        }

    destination_analysis = select(routes, target)
    default_analysis = select(
        [item for item in routes if item["network"].prefixlen == 0],
        None,
    )
    split_v6 = [
        item for item in routes
        if item["destination_prefix"] in {"::/1", "8000::/1"}
    ]
    split_prefixes = {item["destination_prefix"] for item in split_v6}
    split_indexes = {item["interface_index"] for item in split_v6}
    split_complete = {"::/1", "8000::/1"}.issubset(split_prefixes)
    split_index = next(iter(split_indexes)) if split_complete and len(split_indexes) == 1 else None
    split_analysis = {
        "status": "selected" if split_index is not None else ("ambiguous" if split_complete else "not_detected"),
        "detected": split_complete,
        "interface_index": split_index,
        "routes": [
            {key: value for key, value in item.items() if key != "network"}
            for item in split_v6
        ],
        "message": (
            "Обнаружена пара IPv6 split-tunnel маршрутов /1."
            if split_index is not None else
            "Пара IPv6 маршрутов /1 найдена, но интерфейс нельзя определить однозначно."
            if split_complete else
            "Полная пара IPv6 split-tunnel маршрутов /1 не обнаружена."
        ),
    }
    raw_find = payload.get("find_route")
    find = dict(raw_find) if isinstance(raw_find, dict) else {"status": "unknown", "interface_index": None}
    find_index = _optional_int(find.get("interface_index", find.get("InterfaceIndex")))
    find["interface_index"] = find_index
    if destination_analysis["status"] == "selected" and find_index is not None:
        agreement = "match" if destination_analysis["selected_interface_index"] == find_index else "mismatch"
    else:
        agreement = "unverified"
    selected_index = destination_analysis.get("selected_interface_index")
    traffic = (
        "yes" if selected_index in vpn_indexes else
        "no" if selected_index is not None and vpn_indexes else
        "unknown"
    )
    ipv6_configuration = _analyze_ipv6_configuration(payload, default_analysis, destination_analysis)
    consistency = {
        "status": "stable" if payload.get("snapshot_consistent") is True else "unverified",
        "message": (
            "IPv6-маршруты и список адаптеров совпали при контрольном чтении."
            if payload.get("snapshot_consistent") is True else
            "Согласованность IPv6-снимка не подтверждена."
        ),
    }
    alias = find.get("interface_alias")
    return {
        "status": destination_analysis["status"],
        "destination": str(target),
        "interface_index": selected_index if selected_index is not None else find_index,
        "interface_alias": alias,
        "destination_route_analysis": {
            **destination_analysis,
            "agreement": agreement,
            "windows_find_net_route_interface_index": find_index,
            "traffic_through_detected_vpn": traffic,
        },
        "default_route_analysis": default_analysis,
        "ipv6_configuration_diagnosis": ipv6_configuration,
        "split_tunnel_analysis": split_analysis,
        "find_net_route": find,
        "snapshot_consistency": consistency,
        "traffic_through_detected_vpn": traffic,
        "message": (
            destination_analysis["message"]
            + (" Сверка с Find-NetRoute: совпадение." if agreement == "match" else
               " Внимание: таблица и Find-NetRoute расходятся." if agreement == "mismatch" else
               " Сверка с Find-NetRoute не выполнена.")
        ),
    }


def check_ipv6_route_table(
    destination: str, vpn_indexes: set[int] | None = None
) -> dict[str, Any]:
    """Collect and analyze IPv6 routes and compare the result with Windows Find-NetRoute."""
    try:
        parsed = ipaddress.IPv6Address(destination)
    except (ipaddress.AddressValueError, TypeError):
        return {"status": "error", "message": "Некорректный IPv6-адрес назначения."}
    encoded = base64.b64encode(str(parsed).encode("ascii")).decode("ascii")
    command = r"""
$destination = [Text.Encoding]::ASCII.GetString([Convert]::FromBase64String('__DEST__'))
$errors = @()
$routes = @(); $metrics = @(); $netsh = ''; $find = $null
$adapters = @(); $finalAdapters = @(); $finalRoutes = @()
$ipInterfaces = @(); $ipAddresses = @(); $bindings = @(); $gatewayProbe = @()
$finalIpInterfaces = @(); $finalIpAddresses = @(); $finalBindings = @()
try { $adapters = @(Get-NetAdapter -IncludeHidden | Select-Object Name,InterfaceDescription,ifIndex,Status) } catch { $errors += $_.Exception.Message }
try { $routes = @(Get-NetRoute -AddressFamily IPv6 -ErrorAction Stop | Select-Object InterfaceIndex,DestinationPrefix,NextHop,RouteMetric,InterfaceMetric) } catch { $errors += $_.Exception.Message }
try { $metrics = @(Get-NetIPInterface -AddressFamily IPv6 -ErrorAction Stop | Select-Object InterfaceIndex,InterfaceMetric) } catch {}
try { $ipInterfaces = @(Get-NetIPInterface -AddressFamily IPv6 -ErrorAction Stop | Select-Object InterfaceIndex,InterfaceAlias,ConnectionState,InterfaceMetric) } catch { $errors += $_.Exception.Message }
try { $ipAddresses = @(Get-NetIPAddress -AddressFamily IPv6 -ErrorAction Stop | Select-Object InterfaceIndex,IPAddress,PrefixLength,AddressState,PrefixOrigin) } catch { $errors += $_.Exception.Message }
foreach ($adapter in $adapters) { try { $binding = Get-NetAdapterBinding -Name $adapter.Name -ComponentID ms_tcpip6 -ErrorAction Stop | Select-Object -First 1; if ($null -ne $binding) { $bindings += [PSCustomObject]@{ InterfaceIndex=[int]$adapter.ifIndex; Enabled=[bool]$binding.Enabled } } } catch {} }
try { $netsh = (& netsh.exe interface ipv6 show interfaces 2>$null | Out-String) } catch {}
try {
    $found = @(Find-NetRoute -RemoteIPAddress $destination -ErrorAction Stop)
    $route = $found | Where-Object { $_.CimClass.CimClassName -eq 'MSFT_NetRoute' } | Select-Object -First 1
    if ($route) {
        $adapter = Get-NetAdapter -InterfaceIndex $route.InterfaceIndex -ErrorAction SilentlyContinue | Select-Object -First 1
        $alias = $null
        if ($adapter) { $alias = [string]$adapter.Name }
        $find = @{
            status = 'selected'; destination = $destination
            interface_index = [int]$route.InterfaceIndex
            interface_alias = $alias
            destination_prefix = [string]$route.DestinationPrefix
            next_hop = [string]$route.NextHop
            route_metric = $route.RouteMetric
        }
    } else { $find = @{ status = 'not_found'; interface_index = $null; message = 'Find-NetRoute не вернул маршрут IPv6.' } }
} catch {
    $find = @{ status = 'not_found'; interface_index = $null; message = $_.Exception.Message }
}
foreach ($route in @($routes | Where-Object { $_.DestinationPrefix -eq '::/0' -and $_.NextHop -and $_.NextHop -ne '::' })) {
    $probeTarget = [string]$route.NextHop
    if ($probeTarget -like 'fe80:*' -and $route.InterfaceIndex) { $probeTarget = $probeTarget + '%' + [string]$route.InterfaceIndex }
    & ping.exe -6 -n 1 -w 1200 $probeTarget *> $null
    $gatewayProbe += [PSCustomObject]@{ InterfaceIndex=[int]$route.InterfaceIndex; NextHop=[string]$route.NextHop; Status=$(if ($LASTEXITCODE -eq 0) { 'reply' } else { 'no_reply' }) }
}
try {
    $finalAdapters = @(Get-NetAdapter -IncludeHidden | Select-Object Name,InterfaceDescription,ifIndex,Status)
    $finalRoutes = @(Get-NetRoute -AddressFamily IPv6 -ErrorAction Stop | Select-Object InterfaceIndex,DestinationPrefix,NextHop,RouteMetric,InterfaceMetric)
    $finalIpInterfaces = @(Get-NetIPInterface -AddressFamily IPv6 -ErrorAction Stop | Select-Object InterfaceIndex,InterfaceAlias,ConnectionState,InterfaceMetric)
    $finalIpAddresses = @(Get-NetIPAddress -AddressFamily IPv6 -ErrorAction Stop | Select-Object InterfaceIndex,IPAddress,PrefixLength,AddressState,PrefixOrigin)
    foreach ($adapter in $finalAdapters) { try { $binding = Get-NetAdapterBinding -Name $adapter.Name -ComponentID ms_tcpip6 -ErrorAction Stop | Select-Object -First 1; if ($null -ne $binding) { $finalBindings += [PSCustomObject]@{ InterfaceIndex=[int]$adapter.ifIndex; Enabled=[bool]$binding.Enabled } } } catch {} }
    $a = ConvertTo-Json -InputObject @($adapters | Sort-Object ifIndex) -Compress -Depth 4
    $b = ConvertTo-Json -InputObject @($finalAdapters | Sort-Object ifIndex) -Compress -Depth 4
    $r1 = ConvertTo-Json -InputObject @($routes | Sort-Object InterfaceIndex,DestinationPrefix,NextHop) -Compress -Depth 4
    $r2 = ConvertTo-Json -InputObject @($finalRoutes | Sort-Object InterfaceIndex,DestinationPrefix,NextHop) -Compress -Depth 4
    $i1 = ConvertTo-Json -InputObject @($ipInterfaces | Sort-Object InterfaceIndex) -Compress -Depth 4
    $i2 = ConvertTo-Json -InputObject @($finalIpInterfaces | Sort-Object InterfaceIndex) -Compress -Depth 4
    $p1 = ConvertTo-Json -InputObject @($ipAddresses | Sort-Object InterfaceIndex,IPAddress) -Compress -Depth 4
    $p2 = ConvertTo-Json -InputObject @($finalIpAddresses | Sort-Object InterfaceIndex,IPAddress) -Compress -Depth 4
    $b1 = ConvertTo-Json -InputObject @($bindings | Sort-Object InterfaceIndex) -Compress -Depth 4
    $b2 = ConvertTo-Json -InputObject @($finalBindings | Sort-Object InterfaceIndex) -Compress -Depth 4
    $stable = ($a -ceq $b -and $r1 -ceq $r2 -and $i1 -ceq $i2 -and $p1 -ceq $p2 -and $b1 -ceq $b2)
} catch { $stable = $null; $errors += $_.Exception.Message }
[PSCustomObject]@{
    adapters=$adapters; routes=$routes; interface_metrics=$metrics; netsh_interfaces=$netsh
    ip_interfaces=$ipInterfaces; ip_addresses=$ipAddresses; ipv6_bindings=$bindings; gateway_probe=$gatewayProbe
    find_route=$find; snapshot_consistent=$stable
    collection_error=if ($errors.Count -gt 0 -and $routes.Count -eq 0) { $errors -join '; ' } else { $null }
} | ConvertTo-Json -Depth 7 -Compress
""".replace("__DEST__", encoded)
    try:
        completed = subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command",
             "[Console]::OutputEncoding = New-Object System.Text.UTF8Encoding($false); " + command],
            capture_output=True, text=True, encoding="utf-8", errors="replace",
            timeout=NETWORK_SNAPSHOT_TIMEOUT_SECONDS, check=False,
        )
    except subprocess.TimeoutExpired:
        return {"status": "timeout", "destination": str(parsed), "message": "Сбор IPv6-маршрутов превысил время ожидания."}
    except (OSError, subprocess.SubprocessError) as exc:
        return {"status": "error", "destination": str(parsed), "message": f"Не удалось собрать IPv6-маршруты: {exc}"}
    if completed.returncode != 0:
        return {"status": "error", "destination": str(parsed), "message": completed.stderr.strip() or "PowerShell не смог собрать IPv6-маршруты."}
    try:
        payload = json.loads(completed.stdout or "{}")
        if not isinstance(payload, dict):
            raise ValueError("Ожидался JSON-объект.")
        return _analyze_ipv6_route_table(str(parsed), payload, vpn_indexes or set())
    except (json.JSONDecodeError, TypeError, ValueError) as exc:
        return {"status": "error", "destination": str(parsed), "message": f"Некорректный ответ IPv6-сборщика: {exc}"}

def run_diagnostics(target: str = DEFAULT_TARGET) -> dict[str, Any]:
    gateway = get_default_gateway()
    local_ip = get_local_ip(gateway or EXTERNAL_TEST_IP)

    checks: dict[str, Any] = {}
    checks["gateway"] = check_gateway(gateway)
    dns, dns_elapsed = _timed_check(lambda: check_dns(target))
    dns["duration_ms"] = dns_elapsed
    destination_ip = next(iter(dns.get("addresses", [])), None) if dns.get("status") == "ok" else None
    interfaces, interfaces_elapsed = _timed_check(
        lambda: get_network_interfaces(destination_ip=destination_ip)
    )
    interfaces["duration_ms"] = interfaces_elapsed

    external, elapsed = _timed_check(check_external_connection)
    external["duration_ms"] = elapsed
    checks["external_tcp"] = external

    stability, elapsed = _timed_check(check_connection_stability)
    stability["duration_ms"] = elapsed
    checks["connection_stability"] = stability

    configured_dns, configured_elapsed = _timed_check(get_configured_dns_servers)
    configured_dns["duration_ms"] = configured_elapsed
    independent_dns, independent_elapsed = _timed_check(lambda: check_dns_over_udp(target))
    independent_dns["duration_ms"] = independent_elapsed
    dns["configured_servers"] = configured_dns
    dns["independent_resolver"] = independent_dns
    dns["comparison"] = compare_dns_results(dns, independent_dns)
    checks["dns"] = dns

    if dns.get("addresses"):
        https, elapsed = _timed_check(lambda: check_https(target))
        http, http_elapsed = _timed_check(lambda: check_http(target))
    else:
        reason = dns.get("status", "unknown")
        unavailable = {
            "status": "not_available",
            "reason": reason,
            "message": "IPv4-проверка пропущена: Windows DNS Client не вернул IPv4 A-записей.",
        }
        https, elapsed = dict(unavailable), 0.0
        http, http_elapsed = dict(unavailable), 0.0
    https["duration_ms"] = elapsed
    checks["https"] = https

    http["duration_ms"] = http_elapsed
    checks["http"] = http

    ipv6_addresses = dns.get("ipv6_addresses", [])
    https_ipv6, elapsed = _timed_check(lambda: check_https_ipv6(target, ipv6_addresses))
    https_ipv6["duration_ms"] = elapsed
    checks["https_ipv6"] = https_ipv6

    http_ipv6, elapsed = _timed_check(lambda: check_http_ipv6(target, ipv6_addresses))
    http_ipv6["duration_ms"] = elapsed
    checks["http_ipv6"] = http_ipv6

    vpn_indexes = set(
        interfaces.get("vpn", {}).get("tunnel_interface_indexes", [])
    )
    ipv6_route, elapsed = _timed_check(
        lambda: check_ipv6_route_table(ipv6_addresses[0], vpn_indexes) if ipv6_addresses else {
            "status": "not_available",
            "message": "IPv6-маршрут не проверялся: AAAA-записи отсутствуют.",
        }
    )
    ipv6_route["duration_ms"] = elapsed
    checks["ipv6_route"] = ipv6_route

    route, elapsed = _timed_check(
        lambda: check_route(target, address_family=6 if not dns.get("addresses") and ipv6_addresses else 4)
    )
    route["duration_ms"] = elapsed
    checks["route"] = route

    return {
        "application": "Network Guardian",
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "target": target,
        "local_network": {
            "local_ipv4": local_ip,
            "default_gateway": gateway,
            "status": "detected" if local_ip or gateway else "unknown",
        },
        "network_interfaces": interfaces,
        "checks": checks,
        "note": (
            "Отсутствие ответа на отдельную проверку не всегда означает блокировку "
            "или неисправность. TCP-измерения не являются измерением ICMP-потерь. "
            "Результаты показывают только то, что проверено."
        ),
    }


def print_report(report: dict[str, Any], as_json: bool = False) -> None:
    if as_json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return

    network = report["local_network"]
    print("\n=== NETWORK GUARDIAN — диагностика ===")
    print(f"Целевой сайт:       {report['target']}")
    print(f"Локальный IPv4:     {network['local_ipv4'] or 'не определён'}")
    print(f"Шлюз по умолчанию:  {network['default_gateway'] or 'не найден'}")
    print("\nПроверки:")
    for name, result in report["checks"].items():
        print(f"  {name}: {result.get('status', 'unknown')}")
        if "message" in result:
            print(f"    {result['message']}")
        if "addresses" in result:
            print(f"    IP: {', '.join(result['addresses'])}")
        if "tls_version" in result:
            print(f"    TLS: {result['tls_version']}")
        if "http_status" in result:
            print(f"    HTTP: {result['http_status']} {result['reason']}")
        if name == "route" and "hops" in result:
            print(f"    Узлов с ответами: {result['responding_hops']}/{len(result['hops'])}")
            for hop in result["hops"]:
                address = hop["address"] or "адрес не определён"
                print(f"    {hop['hop']}: {address}; ответов: {hop['responses']}")
        if "duration_ms" in result:
            print(f"    Время проверки: {result['duration_ms']} мс")
        if "average_ms" in result:
            print(
                "    TCP-подключения: "
                f"{result['successful_attempts']}/{result['attempts']}, "
                f"среднее {result['average_ms']} мс, "
                f"неудачные попытки {result['failed_attempt_percent']}%"
            )
        if "error" in result:
            print(f"    Ошибка: {result['error']}")
    interfaces = report.get("network_interfaces", {})
    vpn = interfaces.get("vpn", {})
    if interfaces:
        print("\nСетевые интерфейсы:")
        print(f"  VPN: {vpn.get('status', 'unknown')} — {vpn.get('message', '')}")
        print(f"  Маршрут по умолчанию через VPN: {vpn.get('traffic_through_vpn', 'unknown')}")
        for adapter in interfaces.get("adapters", []):
            addresses = ", ".join(adapter.get("ipv4_addresses", [])) or "IPv4 не назначен"
            print(f"  {adapter.get('name', 'Интерфейс')} [{adapter.get('status', 'Unknown')}]: {addresses}")
            print(f"    DNS: {', '.join(adapter.get('dns_servers', [])) or 'не настроен'}")
            if adapter.get("is_primary_default_route"):
                print("    Выбранный IPv4 маршрут по умолчанию")
        if interfaces.get("message"):
            print(f"  {interfaces['message']}")
    print(f"\nПримечание: {report['note']}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Network Guardian network diagnostics")
    parser.add_argument(
        "target",
        nargs="?",
        default=DEFAULT_TARGET,
        help=f"Домен для проверки (по умолчанию: {DEFAULT_TARGET})",
    )
    parser.add_argument("--json", action="store_true", help="Вывести отчёт в JSON")
    args = parser.parse_args()

    print_report(run_diagnostics(args.target), as_json=args.json)


if __name__ == "__main__":
    main()
