"""Network Guardian: first standard-library diagnostic core.

This module performs read-only network checks. It does not change network settings.
"""
from __future__ import annotations

import argparse
import json
import re
import socket
import ssl
import subprocess
import time
from datetime import datetime, timezone
from typing import Any


DEFAULT_TARGET = "example.com"
EXTERNAL_TEST_IP = "1.1.1.1"
TIMEOUT_SECONDS = 3.0


def _timed_check(function):
    started = time.perf_counter()
    try:
        result = function()
        return result, round((time.perf_counter() - started) * 1000, 2)
    except Exception as exc:  # Network errors are expected diagnostic results.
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


def check_dns(hostname: str) -> dict[str, Any]:
    addresses = sorted(
        {
            item[4][0]
            for item in socket.getaddrinfo(hostname, None, family=socket.AF_INET)
        }
    )
    if not addresses:
        return {"status": "error", "message": "DNS не вернул IPv4-адреса."}
    return {"status": "ok", "addresses": addresses}


def check_https(hostname: str) -> dict[str, Any]:
    """Check TCP + TLS to a host; this does not verify its page content."""
    context = ssl.create_default_context()
    with socket.create_connection((hostname, 443), timeout=TIMEOUT_SECONDS) as raw:
        with context.wrap_socket(raw, server_hostname=hostname) as secure:
            return {
                "status": "ok",
                "message": "TCP и TLS успешно установлены.",
                "tls_version": secure.version(),
            }


def run_diagnostics(target: str = DEFAULT_TARGET) -> dict[str, Any]:
    gateway = get_default_gateway()
    local_ip = get_local_ip(gateway or EXTERNAL_TEST_IP)

    checks: dict[str, Any] = {}
    checks["gateway"] = check_gateway(gateway)

    external, elapsed = _timed_check(check_external_connection)
    external["duration_ms"] = elapsed
    checks["external_tcp"] = external

    dns, elapsed = _timed_check(lambda: check_dns(target))
    dns["duration_ms"] = elapsed
    checks["dns"] = dns

    https, elapsed = _timed_check(lambda: check_https(target))
    https["duration_ms"] = elapsed
    checks["https"] = https

    return {
        "application": "Network Guardian",
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "target": target,
        "local_network": {
            "local_ipv4": local_ip,
            "default_gateway": gateway,
            "status": "detected" if local_ip or gateway else "unknown",
        },
        "checks": checks,
        "note": (
            "Отсутствие ответа на отдельную проверку не всегда означает блокировку "
            "или неисправность. Результаты показывают только то, что проверено."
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
        status = result.get("status", "unknown")
        print(f"  {name}: {status}")
        if "message" in result:
            print(f"    {result['message']}")
        if "addresses" in result:
            print(f"    IP: {', '.join(result['addresses'])}")
        if "tls_version" in result:
            print(f"    TLS: {result['tls_version']}")
        if "duration_ms" in result:
            print(f"    Время: {result['duration_ms']} мс")
        if "error" in result:
            print(f"    Ошибка: {result['error']}")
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
