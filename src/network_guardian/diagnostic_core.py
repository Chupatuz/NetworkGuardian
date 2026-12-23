"""Network Guardian: read-only network diagnostics using the Python standard library."""
from __future__ import annotations

import argparse
import http.client
import json
import re
import socket
import ssl
import statistics
import subprocess
import time
from datetime import datetime, timezone
from typing import Any


DEFAULT_TARGET = "example.com"
EXTERNAL_TEST_IP = "1.1.1.1"
TIMEOUT_SECONDS = 3.0
STABILITY_SAMPLES = 5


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


def check_route(hostname: str, max_hops: int = 8) -> dict[str, Any]:
    """Run a short Windows traceroute and preserve raw hop lines for inspection."""
    if not isinstance(max_hops, int) or isinstance(max_hops, bool) or not 1 <= max_hops <= 30:
        return {
            "status": "error",
            "message": "Количество узлов маршрута должно быть от 1 до 30.",
        }

    try:
        completed = subprocess.run(
            ["tracert", "-d", "-4", "-h", str(max_hops), "-w", "700", hostname],
            capture_output=True,
            text=True,
            encoding="mbcs",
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
        response_count = len(re.findall(r"(?:<\s*)?\d+\s*ms", details, flags=re.IGNORECASE))
        hops.append(
            {
                "hop": hop_number,
                "responses": response_count,
                "address": address_match.group(0) if address_match else None,
                "raw": details,
            }
        )

    responding_hops = sum(1 for hop in hops if hop["responses"] > 0 or hop["address"])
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


def check_http(hostname: str) -> dict[str, Any]:
    """Request the site's root page and report its HTTP response status."""
    connection = http.client.HTTPSConnection(
        hostname, 443, timeout=TIMEOUT_SECONDS, context=ssl.create_default_context()
    )
    try:
        connection.request(
            "GET", "/", headers={"User-Agent": "NetworkGuardian/0.1"}
        )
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


def run_diagnostics(target: str = DEFAULT_TARGET) -> dict[str, Any]:
    gateway = get_default_gateway()
    local_ip = get_local_ip(gateway or EXTERNAL_TEST_IP)

    checks: dict[str, Any] = {}
    checks["gateway"] = check_gateway(gateway)

    external, elapsed = _timed_check(check_external_connection)
    external["duration_ms"] = elapsed
    checks["external_tcp"] = external

    stability, elapsed = _timed_check(check_connection_stability)
    stability["duration_ms"] = elapsed
    checks["connection_stability"] = stability

    dns, elapsed = _timed_check(lambda: check_dns(target))
    dns["duration_ms"] = elapsed
    checks["dns"] = dns

    https, elapsed = _timed_check(lambda: check_https(target))
    https["duration_ms"] = elapsed
    checks["https"] = https

    http, elapsed = _timed_check(lambda: check_http(target))
    http["duration_ms"] = elapsed
    checks["http"] = http

    route, elapsed = _timed_check(lambda: check_route(target))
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
