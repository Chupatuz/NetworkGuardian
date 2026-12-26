"""PySide6 desktop interface for Network Guardian."""

from __future__ import annotations

import json
import sys
from typing import Any

from PySide6.QtCore import QThread, Signal
from PySide6.QtWidgets import (
    QApplication,
    QLabel,
    QLineEdit,
    QMainWindow,
    QProgressBar,
    QPushButton,
    QTabWidget,
    QVBoxLayout,
    QWidget,
    QPlainTextEdit,
    QFrame,
    QHBoxLayout,
)

from .diagnostic_core import DEFAULT_TARGET, run_diagnostics


STATUS_LABELS = {
    "ok": "Успешно",
    "no_reply": "Нет ответа",
    "unknown": "Не определено",
    "error": "Ошибка",
    "timeout": "Тайм-аут",
    "connection_error": "Ошибка соединения",
    "nxdomain": "Домен не найден",
    "no_records": "Нет записей",
    "not_available": "Не применимо",
    "no_ipv4_records": "Есть IPv6, нет IPv4",
    "no_route": "Нет IPv6-маршрута",
    "not_found": "Маршрут не найден",
    "unstable_snapshot": "Снимок нестабилен",
    "partial": "Частично",
    "same": "Совпадает",
    "different": "Различается",
    "incomplete": "Неполное сравнение",
    "not_configured": "Не настроено",
    "connected": "VPN подключён",
    "confirmed": "VPN подтверждён",
    "likely_active": "VPN вероятно активен",
    "likely": "VPN вероятно активен",
    "not_detected": "VPN не обнаружен",
}


class DiagnosticWorker(QThread):
    """Run blocking diagnostics outside the GUI thread."""

    result_ready = Signal(dict)
    error_occurred = Signal(str)

    def __init__(self, target: str) -> None:
        super().__init__()
        self.target = target

    def run(self) -> None:
        try:
            self.result_ready.emit(run_diagnostics(self.target))
        except Exception as exc:  # Keep unexpected core errors inside the UI.
            self.error_occurred.emit(str(exc))


class ResultCard(QFrame):
    def __init__(self, title: str) -> None:
        super().__init__()
        self.setObjectName("resultCard")
        layout = QVBoxLayout(self)
        self.title_label = QLabel(title)
        self.title_label.setObjectName("cardTitle")
        self.status_label = QLabel("Ожидание проверки")
        self.status_label.setObjectName("cardStatus")
        self.detail_label = QLabel("Запустите диагностику, чтобы получить результат.")
        self.detail_label.setObjectName("cardDetail")
        self.detail_label.setWordWrap(True)
        layout.addWidget(self.title_label)
        layout.addWidget(self.status_label)
        layout.addWidget(self.detail_label)

    def set_result(self, status: str, detail: str) -> None:
        self.status_label.setText(STATUS_LABELS.get(status, status or "Неизвестно"))
        self.detail_label.setText(detail)


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("Network Guardian")
        self.resize(960, 720)
        self.setMinimumSize(760, 580)
        self._worker: DiagnosticWorker | None = None

        root = QWidget()
        root_layout = QVBoxLayout(root)
        root_layout.setContentsMargins(28, 24, 28, 24)
        root_layout.setSpacing(16)

        heading = QLabel("Network Guardian")
        heading.setObjectName("heading")
        subtitle = QLabel("Диагностика подключения, DNS и доступности сайта")
        subtitle.setObjectName("subtitle")
        root_layout.addWidget(heading)
        root_layout.addWidget(subtitle)

        controls = QHBoxLayout()
        self.target_input = QLineEdit(DEFAULT_TARGET)
        self.target_input.setPlaceholderText("Например, example.com")
        self.target_input.setClearButtonEnabled(True)
        self.run_button = QPushButton("Запустить диагностику")
        self.run_button.setObjectName("primaryButton")
        self.run_button.clicked.connect(self.start_diagnostics)
        self.target_input.returnPressed.connect(self.start_diagnostics)
        controls.addWidget(self.target_input, 1)
        controls.addWidget(self.run_button)
        root_layout.addLayout(controls)

        self.progress = QProgressBar()
        self.progress.setTextVisible(False)
        self.progress.setRange(0, 1)
        self.progress.setValue(0)
        self.progress.hide()
        root_layout.addWidget(self.progress)

        self.status_label = QLabel("Готово к проверке")
        self.status_label.setObjectName("statusLine")
        root_layout.addWidget(self.status_label)

        self.tabs = QTabWidget()
        self.summary_page = QWidget()
        summary_layout = QVBoxLayout(self.summary_page)
        summary_layout.setContentsMargins(4, 12, 4, 4)
        summary_layout.setSpacing(12)

        self.overall_label = QLabel("Запустите диагностику")
        self.overall_label.setObjectName("overall")
        self.overall_label.setWordWrap(True)
        summary_layout.addWidget(self.overall_label)

        cards = QHBoxLayout()
        cards.setSpacing(12)
        self.cards = {
            "internet": ResultCard("Интернет"),
            "dns": ResultCard("DNS"),
            "website": ResultCard("Сайт"),
            "gateway": ResultCard("Шлюз"),
        }
        for card in self.cards.values():
            cards.addWidget(card, 1)
        summary_layout.addLayout(cards)
        summary_layout.addStretch(1)

        self.network_view = QPlainTextEdit()
        self.network_view.setReadOnly(True)
        self.network_view.setPlaceholderText("Сетевые интерфейсы и состояние VPN появятся после диагностики.")
        self.expert_view = QPlainTextEdit()
        self.expert_view.setReadOnly(True)
        self.expert_view.setPlaceholderText("Подробный отчёт появится после диагностики.")
        self.tabs.addTab(self.summary_page, "Обзор")
        self.tabs.addTab(self.network_view, "Сеть и VPN")
        self.tabs.addTab(self.expert_view, "Подробности")
        root_layout.addWidget(self.tabs, 1)

        self.setCentralWidget(root)
        self.setStyleSheet("""
            QMainWindow, QWidget { background: #10151d; color: #e8edf5; }
            QLabel#heading { font-size: 28px; font-weight: 700; }
            QLabel#subtitle { color: #9aa8ba; font-size: 13px; }
            QLineEdit {
                background: #1b2430; border: 1px solid #344255;
                border-radius: 8px; padding: 11px 12px; color: #f3f6fb;
                selection-background-color: #3978c6;
            }
            QPushButton {
                background: #263445; border: 1px solid #3b4e65;
                border-radius: 8px; padding: 10px 16px; font-weight: 600;
            }
            QPushButton#primaryButton { background: #2867b2; border-color: #367acb; }
            QPushButton:disabled { color: #8290a1; background: #202a36; }
            QLabel#statusLine { color: #9aa8ba; }
            QLabel#overall { font-size: 18px; font-weight: 600; padding: 8px 2px; }
            QFrame#resultCard {
                background: #19222e; border: 1px solid #2d3b4d;
                border-radius: 10px; min-height: 132px;
            }
            QLabel#cardTitle { color: #aab8ca; font-size: 12px; }
            QLabel#cardStatus { font-size: 17px; font-weight: 700; padding-top: 5px; }
            QLabel#cardDetail { color: #aab8ca; font-size: 12px; }
            QTabWidget::pane { border: 1px solid #2d3b4d; border-radius: 8px; }
            QTabBar::tab {
                background: #19222e; padding: 9px 16px;
                border: 1px solid #2d3b4d; border-bottom: none;
            }
            QTabBar::tab:selected { background: #26384d; }
            QPlainTextEdit {
                background: #121a24; color: #dce6f2;
                border: 1px solid #2d3b4d; border-radius: 8px;
                padding: 12px; font-family: Consolas, monospace; font-size: 12px;
            }
            QProgressBar { background: #202a36; border: none; border-radius: 3px; height: 6px; }
            QProgressBar::chunk { background: #4a91df; border-radius: 3px; }
        """)

    def start_diagnostics(self) -> None:
        target = self.target_input.text().strip()
        if not target:
            self.status_label.setText("Введите доменное имя для проверки.")
            self.target_input.setFocus()
            return
        if self._worker is not None and self._worker.isRunning():
            return

        self.run_button.setEnabled(False)
        self.target_input.setEnabled(False)
        self.progress.setRange(0, 0)
        self.progress.show()
        self.status_label.setText(f"Выполняется диагностика {target}…")
        self.overall_label.setText("Проверки выполняются. Это может занять некоторое время.")
        self._worker = DiagnosticWorker(target)
        self._worker.result_ready.connect(self.show_report)
        self._worker.error_occurred.connect(self.show_error)
        self._worker.finished.connect(self.finish_worker)
        self._worker.start()

    def finish_worker(self) -> None:
        self.progress.hide()
        self.run_button.setEnabled(True)
        self.target_input.setEnabled(True)
        self._worker = None

    def show_error(self, message: str) -> None:
        self.status_label.setText("Не удалось завершить диагностику.")
        self.overall_label.setText(f"Произошла непредвиденная ошибка: {message}")
        self.expert_view.setPlainText(message)

    def show_report(self, report: dict[str, Any]) -> None:
        checks = report.get("checks", {})
        network = report.get("local_network", {})
        external = checks.get("external_tcp", {})
        dns = checks.get("dns", {})
        https = checks.get("https", {})
        http = checks.get("http", {})
        https_ipv6 = checks.get("https_ipv6", {})
        http_ipv6 = checks.get("http_ipv6", {})
        ipv6_route = checks.get("ipv6_route", {})
        gateway = checks.get("gateway", {})

        external_status = external.get("status", "unknown")
        dns_status = dns.get("status", "unknown")
        site_status = https.get("status", "unknown")
        if site_status != "ok" and https_ipv6.get("status") == "ok":
            site_status = "ok"
        gateway_status = gateway.get("status", "unknown")

        self.cards["internet"].set_result(
            external_status,
            external.get("message", "Проверка внешнего TCP-соединения."),
        )
        dns_detail = dns.get("message", "Системная DNS-проверка.")
        if dns.get("addresses"):
            dns_detail += "\nIP: " + ", ".join(dns["addresses"])
        if dns.get("ipv6_addresses"):
            dns_detail += "\nIPv6: " + ", ".join(dns["ipv6_addresses"])
        configured = dns.get("configured_servers", {}).get("servers", [])
        if configured:
            adapters = [
                f'{item.get("interface", "Интерфейс")}: {", ".join(item.get("addresses", []))}'
                for item in configured
            ]
            dns_detail += "\nDNS интерфейсов: " + "; ".join(adapters)
        self.cards["dns"].set_result(dns_status, dns_detail)

        site_detail = https.get("message", "HTTPS/TLS-проверка.")
        if https.get("tls_version"):
            site_detail += f' ({https["tls_version"]})'
        if http.get("http_status") is not None:
            site_detail += f'\nHTTP: {http["http_status"]} {http.get("reason", "")}'
        site_detail += f'\nIPv6 HTTPS: {https_ipv6.get("status", "unknown")} — {https_ipv6.get("message", "")}'
        if https_ipv6.get("tls_version"):
            site_detail += f' ({https_ipv6["tls_version"]})'
        if http_ipv6.get("http_status") is not None:
            site_detail += f'\nIPv6 HTTP: {http_ipv6["http_status"]} {http_ipv6.get("reason", "")}'
        self.cards["website"].set_result(site_status, site_detail)

        gateway_detail = gateway.get("message", "Проверка шлюза.")
        if network.get("default_gateway"):
            gateway_detail += f'\n{network["default_gateway"]}'
        self.cards["gateway"].set_result(gateway_status, gateway_detail)

        if external_status == "ok":
            overall = "Внешнее подключение подтверждено."
            if dns_status not in {"ok", "no_ipv4_records"}:
                overall += " При этом есть замечание к DNS — откройте подробности."
        else:
            overall = "Не удалось подтвердить внешнее TCP-подключение. Это не всегда означает полный обрыв интернета."
        if gateway_status == "no_reply":
            overall += " Шлюз не ответил на ping; ICMP может фильтроваться."
        self.overall_label.setText(overall)
        interfaces = report.get("network_interfaces", {})
        vpn = interfaces.get("vpn", {})
        interface_lines = [
            "СОСТОЯНИЕ VPN",
            f"Статус: {STATUS_LABELS.get(vpn.get('status', 'unknown'), vpn.get('status', 'unknown'))}",
            f"Уверенность: {vpn.get('confidence', 'не определена')}",
            vpn.get("message", "Сведения о VPN отсутствуют."),
            f"Согласованность снимка: {interfaces.get('snapshot_consistency', {}).get('status', 'unverified')}",
            interfaces.get("snapshot_consistency", {}).get("message", "Согласованность снимка не проверена."),
            f"Маршрут по таблице через VPN: {vpn.get('traffic_through_vpn', 'unknown')}",
            f"Find-NetRoute: {interfaces.get('ipv4_routing', {}).get('find_net_route', {}).get('traffic_through_detected_vpn', 'unknown')}",
            vpn.get("traffic_message", ""),
            "",
            "АНАЛИЗ ТАБЛИЦЫ МАРШРУТОВ IPv4",
            f"Маршрут /0: {interfaces.get('ipv4_routing', {}).get('default_route_analysis', {}).get('status', 'unknown')} — {interfaces.get('ipv4_routing', {}).get('default_route_analysis', {}).get('message', '')}",
            f"Общий выбор IPv4: {interfaces.get('ipv4_routing', {}).get('ipv4_route_selection', {}).get('status', 'unknown')} — {interfaces.get('ipv4_routing', {}).get('ipv4_route_selection', {}).get('message', '')}",
            f"Split tunnel /1: {interfaces.get('ipv4_routing', {}).get('split_tunnel_analysis', {}).get('status', 'unknown')} — {interfaces.get('ipv4_routing', {}).get('split_tunnel_analysis', {}).get('message', '')}",
            (
                f"Find-NetRoute для {interfaces.get('ipv4_routing', {}).get('find_net_route', {}).get('destination')}: интерфейс №{interfaces.get('ipv4_routing', {}).get('find_net_route', {}).get('interface_index')}"
                if interfaces.get("ipv4_routing", {}).get("find_net_route", {}).get("destination") and interfaces.get("ipv4_routing", {}).get("find_net_route", {}).get("interface_index") is not None
                else "Find-NetRoute не выполнялся: DNS не вернул IPv4-адрес назначения."
                if interfaces.get("ipv4_routing", {}).get("find_net_route", {}).get("destination") is None
                else "Find-NetRoute не вернул выбранный интерфейс."
            ),
            "",
            "АНАЛИЗ IPv6",
            f"IPv6 HTTPS: {https_ipv6.get('status', 'unknown')} — {https_ipv6.get('message', '')}",
            f"IPv6 HTTP: {http_ipv6.get('status', 'unknown')} — {http_ipv6.get('message', '')}",
            f"IPv6-маршрут к назначению: {STATUS_LABELS.get(ipv6_route.get('status', 'unknown'), ipv6_route.get('status', 'unknown'))} — интерфейс №{ipv6_route.get('interface_index') if ipv6_route.get('interface_index') is not None else 'не определён'} ({ipv6_route.get('interface_alias') or 'имя не получено'})",
            ipv6_route.get("message", "IPv6-маршрут не проверен."),
            f"Причина состояния IPv6: {ipv6_route.get('ipv6_configuration_diagnosis', {}).get('status', 'unknown')} — {ipv6_route.get('ipv6_configuration_diagnosis', {}).get('message', 'нет данных')}",
            f"Уверенность диагностики IPv6: {ipv6_route.get('ipv6_configuration_diagnosis', {}).get('confidence', 'не определена')}",
            f"IPv6-адреса: назначено unicast={ipv6_route.get('ipv6_configuration_diagnosis', {}).get('assigned_unicast_address_count', 0)}, Preferred={ipv6_route.get('ipv6_configuration_diagnosis', {}).get('usable_unicast_address_count', 0)}, link-local={ipv6_route.get('ipv6_configuration_diagnosis', {}).get('link_local_address_count', 0)}",
            f"Состояния IPv6-адресов (нормализованные): {ipv6_route.get('ipv6_configuration_diagnosis', {}).get('address_state_counts', {})}",
            *[
                f"IPv6 {item.get('address', '?')} — {item.get('address_state', 'unknown')} (Windows AddressState={item.get('address_state_raw', 'не получен')}; {item.get('address_type', 'тип неизвестен')})"
                for item in ipv6_route.get('ipv6_configuration_diagnosis', {}).get('address_inventory', [])
            ],
            f"Активные интерфейсы без подтверждённой IPv6-привязки: {ipv6_route.get('ipv6_configuration_diagnosis', {}).get('ipv6_binding_unknown_active_indexes', [])}",
            f"IPv6 default route: {ipv6_route.get('default_route_analysis', {}).get('status', 'unknown')} — {ipv6_route.get('default_route_analysis', {}).get('message', 'нет данных')}",
            f"IPv6 split tunnel /1: {ipv6_route.get('split_tunnel_analysis', {}).get('status', 'unknown')} — {ipv6_route.get('split_tunnel_analysis', {}).get('message', 'нет данных')}",
            f"Сверка таблицы с Find-NetRoute: {ipv6_route.get('destination_route_analysis', {}).get('agreement', 'unverified')}",
            f"Маршрут IPv6 через обнаруженный VPN: {ipv6_route.get('traffic_through_detected_vpn', 'unknown')}",
            f"Согласованность IPv6-снимка: {ipv6_route.get('snapshot_consistency', {}).get('status', 'unverified')} — {ipv6_route.get('snapshot_consistency', {}).get('message', '')}",
            "",
            "МАРШРУТ К КОНКРЕТНОМУ НАЗНАЧЕНИЮ",
            f"IPv4 назначения: {interfaces.get('ipv4_routing', {}).get('destination_route_analysis', {}).get('destination_ip') or 'не определён (DNS не вернул IPv4)'}",
            f"Анализ таблицы: {interfaces.get('ipv4_routing', {}).get('destination_route_analysis', {}).get('status', 'unknown')} — интерфейс №{interfaces.get('ipv4_routing', {}).get('destination_route_analysis', {}).get('selected_interface_index') or 'не определён'}",
            f"Сверка с Find-NetRoute: {interfaces.get('ipv4_routing', {}).get('destination_route_analysis', {}).get('agreement', 'unverified')}",
            f"Маршрут через обнаруженный VPN: {interfaces.get('ipv4_routing', {}).get('destination_route_analysis', {}).get('traffic_through_detected_vpn', 'unknown')}",
            interfaces.get('ipv4_routing', {}).get('destination_route_analysis', {}).get('message', 'Анализ маршрута назначения недоступен.'),
            "",
            "ВЫБРАННЫЙ IPv4 МАРШРУТ",
            (
                f"Интерфейс по анализу таблицы: №{interfaces.get('ipv4_routing', {}).get('ipv4_route_selection', {}).get('selected_interface_index')}"
                if interfaces.get("ipv4_routing", {}).get("ipv4_route_selection", {}).get("status") == "selected"
                else "Интерфейс по таблице маршрутов не определён однозначно."
            ),
            "",
            "СЕТЕВЫЕ ИНТЕРФЕЙСЫ",
        ]
        mapped_profiles = vpn.get("mapped_windows_profiles", [])
        if mapped_profiles:
            interface_lines.extend(["", "СОПОСТАВЛЕНИЕ WINDOWS VPN-ПРОФИЛЕЙ"])
            for profile in mapped_profiles:
                mapped_index = profile.get("interface_index")
                if profile.get("interface_match"):
                    interface_lines.append(
                        f'{profile.get("name", "VPN")}: интерфейс №{mapped_index} '
                        f'({profile.get("mapping_method") or "сопоставлен"})'
                    )
                else:
                    interface_lines.append(
                        f'{profile.get("name", "VPN")}: интерфейс не сопоставлен; '
                        "использование этого профиля в маршруте не подтверждено."
                    )

        if interfaces.get("status") not in {"ok", "partial"}:
            interface_lines.append(interfaces.get("message", "Не удалось получить сведения об интерфейсах."))
        else:
            for adapter in interfaces.get("adapters", []):
                state = adapter.get("status", "Unknown")
                kind = "виртуальный" if adapter.get("is_virtual") else "физический/неопределённый"
                interface_lines.extend([
                    "",
                    f"{adapter.get('name', 'Интерфейс')} — {state} ({kind})",
                    f"Описание: {adapter.get('description') or 'не указано'}",
                    f"IPv4: {', '.join(adapter.get('ipv4_addresses', [])) or 'нет'}",
                    f"IPv6: {', '.join(adapter.get('ipv6_addresses', [])) or 'нет'}",
                    f"Шлюзы: {', '.join(adapter.get('gateways', [])) or 'нет'}",
                    f"DNS: {', '.join(adapter.get('dns_servers', [])) or 'нет'}",
                    f"Есть маршрут по умолчанию: {'да' if adapter.get('is_default_route') else 'нет'}",
                    f"Метрика маршрута: {adapter.get('route_metric') if adapter.get('route_metric') is not None else 'не определена'}",
                    f"Метрика интерфейса: {adapter.get('route_interface_metric') if adapter.get('route_interface_metric') is not None else 'не определена'}",
                    f"Источник метрики интерфейса: {adapter.get('route_interface_metric_source') or 'не определён'}",
                    f"Эффективная метрика: {adapter.get('route_effective_metric') if adapter.get('route_effective_metric') is not None else 'не определена'}",
                    f"Шлюз маршрута: {'напрямую (on-link)' if adapter.get('route_gateway') == '0.0.0.0' else (adapter.get('route_gateway') or 'не указан')}",
                    f"Выбранный маршрут: {'да' if adapter.get('is_primary_default_route') else 'нет'}",
                ])
                if adapter.get("vpn_indicators"):
                    interface_lines.append("Признаки VPN: " + "; ".join(adapter["vpn_indicators"]))
                if adapter.get("network_indicators"):
                    interface_lines.append("Другие сетевые функции: " + "; ".join(adapter["network_indicators"]))
            if not interfaces.get("adapters"):
                interface_lines.append("Сетевые адаптеры не обнаружены.")
            if interfaces.get("collection_warning"):
                interface_lines.extend(["", "Предупреждение Windows: " + interfaces["collection_warning"]])
        self.network_view.setPlainText("\n".join(interface_lines))
        self.status_label.setText(f'Диагностика завершена: {report.get("target", "")}')
        self.expert_view.setPlainText(json.dumps(report, ensure_ascii=False, indent=2))


def main() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName("Network Guardian")
    window = MainWindow()
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
