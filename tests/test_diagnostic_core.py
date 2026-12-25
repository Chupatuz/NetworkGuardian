import unittest
import json
import socket
import struct
from unittest.mock import MagicMock, patch

from src.network_guardian.diagnostic_core import (
    check_connection_stability,
    check_dns,
    check_dns_over_udp,
    compare_dns_results,
    get_configured_dns_servers,
    check_http,
    check_https_ipv6,
    check_http_ipv6,
    check_ipv6_route,
    check_ipv6_route_table,
    _analyze_ipv6_route_table,
    _ipv6_connection_failure,
    check_route,
    get_default_gateway,
    get_local_ip,
    get_network_interfaces,
    parse_network_snapshot,
    _parse_netsh_ipv4_interface_metrics,
    run_diagnostics,
)


class DiagnosticCoreTests(unittest.TestCase):
    def test_gateway_is_detected_from_route_table(self):
        completed = type(
            "Completed",
            (),
            {"stdout": "IPv4 Route Table\n0.0.0.0  0.0.0.0  192.168.1.1  192.168.1.10  25"},
        )()
        with patch("src.network_guardian.diagnostic_core.subprocess.run", return_value=completed):
            self.assertEqual(get_default_gateway(), "192.168.1.1")

    def test_gateway_returns_none_when_missing(self):
        completed = type("Completed", (), {"stdout": "No default route"})()
        with patch("src.network_guardian.diagnostic_core.subprocess.run", return_value=completed):
            self.assertIsNone(get_default_gateway())

    def test_local_ip_returns_none_when_route_is_unavailable(self):
        with patch("src.network_guardian.diagnostic_core.socket.socket") as sock_class:
            sock = sock_class.return_value
            sock.connect.side_effect = OSError("network unavailable")
            self.assertIsNone(get_local_ip())
            sock.close.assert_called_once()

    def _mock_windows_dns(self, ipv4=None, ipv6=None, a_error=None, aaaa_error=None):
        payload = {
            "ipv4": {"addresses": ipv4 or [], "errorCode": a_error},
            "ipv6": {"addresses": ipv6 or [], "errorCode": aaaa_error},
        }
        completed = type(
            "Completed",
            (),
            {
                "stdout": json.dumps(payload),
                "stderr": "",
                "returncode": 0,
            },
        )()
        return patch(
            "src.network_guardian.diagnostic_core.subprocess.run",
            return_value=completed,
        )

    def test_windows_dns_returns_ipv4_addresses(self):
        with self._mock_windows_dns(ipv4=["203.0.113.10"]) as run:
            result = check_dns("example.test")
        self.assertEqual(result["status"], "ok")
        self.assertEqual(result["addresses"], ["203.0.113.10"])
        self.assertEqual(result["ipv6_addresses"], [])
        self.assertIn("Resolve-DnsName", run.call_args.args[0][-1])

    def test_windows_dns_distinguishes_ipv6_only_name_from_nxdomain(self):
        with self._mock_windows_dns(ipv6=["2001:db8::10"], a_error=9501) as run:
            result = check_dns("ipv6-only.example")
        self.assertEqual(result["status"], "no_ipv4_records")
        self.assertEqual(result["addresses"], [])
        self.assertEqual(result["ipv6_addresses"], ["2001:db8::10"])
        self.assertIn("IPv6", result["message"])
        self.assertIn("AAAA", run.call_args.args[0][-1])

    def test_windows_dns_keeps_ipv4_and_ipv6_addresses_separate(self):
        with self._mock_windows_dns(
            ipv4=["192.0.2.10"], ipv6=["2001:db8::10"]
        ):
            result = check_dns("dual-stack.example")
        self.assertEqual(result["status"], "ok")
        self.assertEqual(result["addresses"], ["192.0.2.10"])
        self.assertEqual(result["ipv6_addresses"], ["2001:db8::10"])

    def test_windows_dns_classifies_nxdomain(self):
        with self._mock_windows_dns(a_error=9003, aaaa_error=9003):
            result = check_dns("missing.example")
        self.assertEqual(result["status"], "nxdomain")

    def test_windows_dns_classifies_temporary_failure(self):
        with self._mock_windows_dns(a_error=1460, aaaa_error=1460):
            result = check_dns("example.test")
        self.assertEqual(result["status"], "timeout")

    def test_windows_dns_rejects_malformed_response(self):
        completed = type(
            "Completed", (), {"stdout": "not-json", "stderr": "", "returncode": 0}
        )()
        with patch(
            "src.network_guardian.diagnostic_core.subprocess.run",
            return_value=completed,
        ):
            self.assertEqual(check_dns("example.test")["status"], "error")

    def test_ipv6_https_uses_explicit_ipv6_socket_and_hostname_sni(self):
        raw = MagicMock()
        secure = MagicMock()
        secure.version.return_value = "TLSv1.3"
        context = MagicMock()
        context.wrap_socket.return_value = secure
        with patch("src.network_guardian.diagnostic_core._connect_ipv6", return_value=(raw, "2001:db8::10")) as connect, \
             patch("src.network_guardian.diagnostic_core.ssl.create_default_context", return_value=context):
            result = check_https_ipv6("ipv6.example", ["2001:db8::10"])
        self.assertEqual(result["status"], "ok")
        self.assertEqual(result["address_family"], "IPv6")
        self.assertEqual(result["remote_address"], "2001:db8::10")
        context.wrap_socket.assert_called_once_with(raw, server_hostname="ipv6.example")
        connect.assert_called_once_with("ipv6.example", 443, ["2001:db8::10"])

    def test_ipv6_https_reports_missing_aaaa_without_connecting(self):
        with patch("src.network_guardian.diagnostic_core._connect_ipv6") as connect:
            result = check_https_ipv6("ipv6.example", [])
        self.assertEqual(result["status"], "not_available")
        connect.assert_not_called()

    def test_ipv6_http_uses_explicit_address_and_preserves_tls_hostname(self):
        raw = MagicMock()
        secure = MagicMock()
        context = MagicMock()
        context.wrap_socket.return_value = secure
        response = MagicMock(status=200, reason="OK")
        response.read.return_value = b""
        with patch("src.network_guardian.diagnostic_core._connect_ipv6", return_value=(raw, "2001:db8::10")), \
             patch("src.network_guardian.diagnostic_core.ssl.create_default_context", return_value=context), \
             patch("http.client.HTTPSConnection.request", autospec=True, side_effect=lambda connection, *args, **kwargs: connection.connect()), \
             patch("http.client.HTTPSConnection.getresponse", return_value=response):
            result = check_http_ipv6("ipv6.example", ["2001:db8::10"])
        self.assertEqual(result["status"], "ok")
        self.assertEqual(result["address_family"], "IPv6")
        self.assertEqual(result["http_status"], 200)
        context.wrap_socket.assert_called_once_with(raw, server_hostname="ipv6.example")

    def test_ipv6_route_rejects_ipv4_destination(self):
        with patch("src.network_guardian.diagnostic_core.subprocess.run") as run:
            result = check_ipv6_route("192.0.2.1")
        self.assertEqual(result["status"], "error")
        run.assert_not_called()

    def test_ipv6_route_calls_windows_find_net_route_with_validated_address(self):
        completed = type("Completed", (), {
            "stdout": '{"status":"selected","interface_index":12,"interface_alias":"Ethernet"}',
            "stderr": "", "returncode": 0,
        })()
        with patch("src.network_guardian.diagnostic_core.subprocess.run", return_value=completed) as run:
            result = check_ipv6_route("2001:db8::10")
        self.assertEqual(result["status"], "selected")
        self.assertEqual(result["interface_index"], 12)
        self.assertIn("Find-NetRoute", run.call_args.args[0][-1])
        self.assertIn("MjAwMTpkYjg6OjEw", run.call_args.args[0][-1])

    def test_ipv6_traceroute_uses_windows_ipv6_switch(self):
        completed = type("Completed", (), {"stdout": "", "stderr": "", "returncode": 1})()
        with patch("src.network_guardian.diagnostic_core.subprocess.run", return_value=completed) as run:
            check_route("ipv6.example", address_family=6)
        self.assertIn("-6", run.call_args.args[0])

    def test_configured_dns_servers_are_parsed(self):
        completed = type("Completed", (), {"stdout": '[{"InterfaceAlias":"Ethernet","ServerAddresses":["192.0.2.53","1.1.1.1"]}]', "stderr": "", "returncode": 0})()
        with patch("src.network_guardian.diagnostic_core.subprocess.run", return_value=completed):
            result = get_configured_dns_servers()
        self.assertEqual(result["status"], "ok")
        self.assertEqual(result["servers"][0]["addresses"], ["192.0.2.53", "1.1.1.1"])

    def test_configured_dns_servers_handle_invalid_json(self):
        completed = type("Completed", (), {"stdout": "not-json", "stderr": "", "returncode": 0})()
        with patch("src.network_guardian.diagnostic_core.subprocess.run", return_value=completed):
            self.assertEqual(get_configured_dns_servers()["status"], "error")

    def test_independent_dns_parses_a_record(self):
        transaction_id = 1234
        question = bytes([7]) + b"example" + bytes([4]) + b"test\x00" + struct.pack("!HH", 1, 1)
        answer = b"\xc0\x0c" + struct.pack("!HHIH", 1, 1, 60, 4) + bytes([192, 0, 2, 10])
        packet = struct.pack("!HHHHHH", transaction_id, 0x8180, 1, 1, 0, 0) + question + answer
        with patch("src.network_guardian.diagnostic_core.secrets.randbelow", return_value=transaction_id), patch("src.network_guardian.diagnostic_core.socket.socket") as socket_class:
            sock = socket_class.return_value.__enter__.return_value
            sock.recvfrom.return_value = (packet, ("1.1.1.1", 53))
            result = check_dns_over_udp("example.test")
        self.assertEqual(result["status"], "ok")
        self.assertEqual(result["addresses"], ["192.0.2.10"])

    def test_independent_dns_classifies_nxdomain(self):
        transaction_id = 4321
        packet = struct.pack("!HHHHHH", transaction_id, 0x8183, 0, 0, 0, 0)
        with patch("src.network_guardian.diagnostic_core.secrets.randbelow", return_value=transaction_id), patch("src.network_guardian.diagnostic_core.socket.socket") as socket_class:
            sock = socket_class.return_value.__enter__.return_value
            sock.recvfrom.return_value = (packet, ("1.1.1.1", 53))
            result = check_dns_over_udp("missing.example")
        self.assertEqual(result["status"], "nxdomain")

    def test_independent_dns_classifies_timeout(self):
        with patch("src.network_guardian.diagnostic_core.socket.socket") as socket_class:
            sock = socket_class.return_value.__enter__.return_value
            sock.recvfrom.side_effect = socket.timeout()
            result = check_dns_over_udp("example.test")
        self.assertEqual(result["status"], "timeout")

    def test_dns_answer_difference_is_not_called_a_fault(self):
        result = compare_dns_results({"status": "ok", "addresses": ["203.0.113.1"]}, {"status": "ok", "addresses": ["203.0.113.2"]})
        self.assertEqual(result["status"], "different")
        self.assertIn("CDN", result["message"])

    def test_http_reports_server_status_code(self):
        response = MagicMock(status=200, reason="OK")
        connection = MagicMock()
        connection.getresponse.return_value = response
        with patch(
            "src.network_guardian.diagnostic_core.http.client.HTTPSConnection",
            return_value=connection,
        ):
            result = check_http("example.test")
        self.assertEqual(result["http_status"], 200)
        connection.close.assert_called_once()

    def test_stability_rejects_zero_samples(self):
        result = check_connection_stability(samples=0)
        self.assertEqual(result["status"], "error")
        self.assertIn("не меньше 1", result["message"])

    def test_route_parses_responding_hop(self):
        completed = type(
            "Completed",
            (),
            {
                "stdout": "Tracing route to example.test\n  1    <1 ms    192.168.1.1\n  2     *       Request timed out.\n",
                "returncode": 0,
            },
        )()
        with patch(
            "src.network_guardian.diagnostic_core.subprocess.run",
            return_value=completed,
        ) as subprocess_run:
            result = check_route("example.test", max_hops=2)
        command = subprocess_run.call_args.args[0]
        self.assertNotIn("-q", command)
        self.assertEqual(result["status"], "ok")
        self.assertEqual(result["responding_hops"], 1)
        self.assertEqual(result["hops"][0]["address"], "192.168.1.1")
        self.assertEqual(result["hops"][1]["responses"], 0)

    def test_route_parses_russian_millisecond_unit(self):
        completed = type(
            "Completed",
            (),
            {
                "stdout": "Трассировка маршрута\n  1    <1 мс    <1 мс    <1 мс    192.168.1.1\n",
                "returncode": 0,
            },
        )()
        with patch(
            "src.network_guardian.diagnostic_core.subprocess.run",
            return_value=completed,
        ):
            result = check_route("example.test", max_hops=1)
        self.assertEqual(result["status"], "ok")
        self.assertEqual(result["hops"][0]["responses"], 3)

    def test_route_address_without_timing_is_not_counted_as_a_response(self):
        completed = type(
            "Completed",
            (),
            {
                "stdout": "Tracing route to example.test\n  1    *    *    *    172.66.147.243\n",
                "returncode": 0,
            },
        )()
        with patch(
            "src.network_guardian.diagnostic_core.subprocess.run",
            return_value=completed,
        ):
            result = check_route("example.test", max_hops=1)
        self.assertEqual(result["status"], "no_reply")
        self.assertEqual(result["responding_hops"], 0)
        self.assertEqual(result["hops"][0]["address"], "172.66.147.243")
        self.assertEqual(result["hops"][0]["responses"], 0)

    def test_route_command_failure_is_not_reported_as_filtered_hops(self):
        completed = type("Completed", (), {"stdout": "", "returncode": 1})()
        with patch(
            "src.network_guardian.diagnostic_core.subprocess.run",
            return_value=completed,
        ):
            result = check_route("example.test")
        self.assertEqual(result["status"], "error")
        self.assertEqual(result["hops"], [])

    def test_route_timeout_is_reported(self):
        import subprocess

        with patch(
            "src.network_guardian.diagnostic_core.subprocess.run",
            side_effect=subprocess.TimeoutExpired("tracert", 10),
        ):
            result = check_route("example.test")
        self.assertEqual(result["status"], "timeout")

    def test_stability_reports_failed_attempts(self):
        good_connection = MagicMock()
        with patch(
            "src.network_guardian.diagnostic_core.socket.create_connection",
            side_effect=[good_connection, OSError("timeout"), good_connection],
        ):
            result = check_connection_stability(samples=3)
        self.assertEqual(result["attempts"], 3)
        self.assertEqual(result["successful_attempts"], 2)
        self.assertEqual(result["failed_attempts"], 1)
        self.assertEqual(result["failed_attempt_percent"], 33.3)
        self.assertEqual(result["status"], "partial")


    def test_network_snapshot_detects_active_virtual_vpn_route(self):
        payload = {
            "adapters": [{
                "Name": "Tunnel adapter", "InterfaceDescription": "Wintun Userspace Tunnel",
                "ifIndex": 42, "Status": "Up", "Virtual": True, "HardwareInterface": False,
            }],
            "configurations": [{
                "InterfaceIndex": 42, "InterfaceAlias": "Tunnel adapter",
                "IPv4Address": [{"IPAddress": "10.8.0.2"}],
                "DNSServer": [{"ServerAddresses": ["10.8.0.1", "2001:db8::53"]}],
            }],
            "default_routes": [{"InterfaceIndex": 42, "NextHop": "0.0.0.0", "RouteMetric": 5}],
            "vpn_connections": [],
        }
        result = parse_network_snapshot(payload)
        self.assertEqual(result["vpn"]["status"], "likely_active")
        self.assertEqual(result["vpn"]["traffic_through_vpn"], "yes")
        self.assertEqual(result["adapters"][0]["dns_servers"], ["10.8.0.1", "2001:db8::53"])
        self.assertTrue(result["adapters"][0]["is_default_route"])
        self.assertTrue(result["adapters"][0]["is_primary_default_route"])

    def test_adapter_name_alone_does_not_confirm_vpn(self):
        payload = {
            "adapters": [{
                "Name": "My VPN Ethernet", "InterfaceDescription": "Generic Network Adapter",
                "ifIndex": 7, "Status": "Up", "Virtual": False, "HardwareInterface": True,
            }],
            "configurations": [],
            "default_routes": [{"InterfaceIndex": 7, "NextHop": "192.0.2.1", "RouteMetric": 10}],
            "vpn_connections": [],
        }
        result = parse_network_snapshot(payload)
        self.assertEqual(result["vpn"]["status"], "not_detected")
        self.assertEqual(result["vpn"]["traffic_through_vpn"], "no")

    def test_windows_vpn_session_is_reported_without_claiming_route_usage(self):
        payload = {
            "adapters": [],
            "configurations": [],
            "default_routes": [{"InterfaceIndex": 3, "NextHop": "192.0.2.1", "RouteMetric": 20}],
            "vpn_connections": [{
                "Name": "Work VPN", "ServerAddress": "vpn.example.test",
                "ConnectionStatus": "Connected", "TunnelType": "Ikev2",
            }],
        }
        result = parse_network_snapshot(payload)
        self.assertEqual(result["vpn"]["status"], "confirmed")
        self.assertEqual(result["vpn"]["traffic_through_vpn"], "unknown")

    def test_network_snapshot_handles_empty_adapter_list(self):
        result = parse_network_snapshot({
            "adapters": [], "configurations": [], "default_routes": [], "vpn_connections": [],
        })
        self.assertEqual(result["status"], "ok")
        self.assertEqual(result["vpn"]["status"], "not_detected")
        self.assertEqual(result["adapters"], [])

    def test_network_snapshot_rejects_non_object(self):
        with self.assertRaises(ValueError):
            parse_network_snapshot([])

    def test_network_interface_command_handles_invalid_json(self):
        completed = type("Completed", (), {
            "stdout": "not-json", "stderr": "", "returncode": 0,
        })()
        with patch("src.network_guardian.diagnostic_core.subprocess.run", return_value=completed):
            result = get_network_interfaces()
        self.assertEqual(result["status"], "error")
        self.assertEqual(result["vpn"]["status"], "unknown")


    def test_default_route_selection_uses_route_and_interface_metrics(self):
        payload = {
            "adapters": [
                {"Name": "Tunnel", "InterfaceDescription": "Wintun Tunnel", "ifIndex": 42,
                 "Status": "Up", "Virtual": True, "HardwareInterface": False},
                {"Name": "Ethernet", "InterfaceDescription": "Ethernet Controller", "ifIndex": 7,
                 "Status": "Up", "Virtual": False, "HardwareInterface": True},
            ],
            "configurations": [],
            "default_routes": [
                {"InterfaceIndex": 42, "NextHop": "0.0.0.0", "RouteMetric": 5},
                {"InterfaceIndex": 7, "NextHop": "192.0.2.1", "RouteMetric": 20},
            ],
            "interface_metrics": [
                {"InterfaceIndex": 42, "InterfaceMetric": 100},
                {"InterfaceIndex": 7, "InterfaceMetric": 5},
            ],
            "vpn_connections": [],
        }
        result = parse_network_snapshot(payload)
        self.assertEqual(result["primary_default_route"]["interface_index"], 7)
        self.assertEqual(result["vpn"]["traffic_through_vpn"], "no")


    def test_partial_interface_snapshot_does_not_claim_vpn_is_off(self):
        result = parse_network_snapshot({
            "adapters": [], "configurations": [], "default_routes": [],
            "vpn_connections": [], "collection_error": "Get-NetAdapter failed",
        })
        self.assertEqual(result["status"], "partial")
        self.assertEqual(result["vpn"]["status"], "unknown")


    def test_teredo_tunnel_is_not_misclassified_as_vpn(self):
        result = parse_network_snapshot({
            "adapters": [{
                "Name": "Teredo Tunneling Pseudo-Interface",
                "InterfaceDescription": "Microsoft Teredo Tunneling Pseudo-Interface",
                "ifIndex": 11, "Status": "Up", "Virtual": True, "HardwareInterface": False,
            }],
            "configurations": [], "default_routes": [], "vpn_connections": [],
        })
        self.assertEqual(result["vpn"]["status"], "not_detected")


    def test_explicit_windows_ip_and_dns_lists_are_joined_by_interface_index(self):
        result = parse_network_snapshot({
            "adapters": [{
                "Name": "Ethernet", "InterfaceDescription": "Ethernet Controller",
                "ifIndex": 7, "Status": "Up", "Virtual": False, "HardwareInterface": True,
            }],
            "configurations": [],
            "ip_addresses": [
                {"InterfaceIndex": 7, "IPAddress": "192.0.2.10", "AddressFamily": "IPv4"},
                {"InterfaceIndex": 7, "IPAddress": "2001:db8::10", "AddressFamily": "IPv6"},
            ],
            "dns_servers": [
                {"InterfaceIndex": 7, "AddressFamily": "IPv4", "ServerAddresses": ["8.8.8.8"]},
                {"InterfaceIndex": 7, "AddressFamily": "IPv6", "ServerAddresses": ["2001:4860:4860::8888"]},
            ],
            "default_routes": [],
            "interface_metrics": [],
            "vpn_connections": [],
        })
        adapter = result["adapters"][0]
        self.assertEqual(adapter["ipv4_addresses"], ["192.0.2.10"])
        self.assertEqual(adapter["ipv6_addresses"], ["2001:db8::10"])
        self.assertEqual(adapter["dns_servers"], ["8.8.8.8", "2001:4860:4860::8888"])

    def test_missing_interface_metric_keeps_competing_default_routes_unknown(self):
        result = parse_network_snapshot({
            "adapters": [
                {"Name": "Tunnel", "InterfaceDescription": "Happ Tunnel", "ifIndex": 39,
                 "Status": "Up", "Virtual": True, "HardwareInterface": False},
                {"Name": "Ethernet", "InterfaceDescription": "Ethernet Controller", "ifIndex": 8,
                 "Status": "Up", "Virtual": False, "HardwareInterface": True},
                {"Name": "Radmin", "InterfaceDescription": "Famatech Radmin VPN Ethernet Adapter", "ifIndex": 9,
                 "Status": "Up", "Virtual": True, "HardwareInterface": False},
            ],
            "configurations": [],
            "default_routes": [
                {"InterfaceIndex": 39, "NextHop": "0.0.0.0", "RouteMetric": 0,
                 "InterfaceMetric": None},
                {"InterfaceIndex": 8, "NextHop": "192.0.2.1", "RouteMetric": 0,
                 "InterfaceMetric": 25},
                {"InterfaceIndex": 9, "NextHop": "26.0.0.1", "RouteMetric": 9256,
                 "InterfaceMetric": 1},
            ],
            "interface_metrics": [
                {"InterfaceIndex": 39, "InterfaceMetric": None},
                {"InterfaceIndex": 8, "InterfaceMetric": 25},
                {"InterfaceIndex": 9, "InterfaceMetric": 1},
            ],
            "vpn_connections": [],
        })
        self.assertIsNone(result["primary_default_route"])
        self.assertIsNone(result["default_routes"][0]["effective_metric"])
        self.assertEqual(result["vpn"]["traffic_through_vpn"], "unknown")

    def test_effective_metric_display_field_is_not_treated_as_a_cim_property(self):
        result = parse_network_snapshot({
            "adapters": [
                {"Name": "Tunnel", "InterfaceDescription": "Happ Tunnel", "ifIndex": 39,
                 "Status": "Up", "Virtual": True, "HardwareInterface": False},
                {"Name": "Ethernet", "InterfaceDescription": "Ethernet Controller", "ifIndex": 8,
                 "Status": "Up", "Virtual": False, "HardwareInterface": True},
            ],
            "configurations": [],
            "default_routes": [
                {"InterfaceIndex": 39, "NextHop": "0.0.0.0", "RouteMetric": 0,
                 "InterfaceMetric": None, "EffectiveMetric": 0},
                {"InterfaceIndex": 8, "NextHop": "192.0.2.1", "RouteMetric": 0,
                 "InterfaceMetric": 25, "EffectiveMetric": 25},
            ],
            "vpn_connections": [],
        })
        self.assertEqual(result["ipv4_routing"]["default_route_analysis"]["status"], "unknown")
        self.assertIsNone(result["primary_default_route"])

    def test_network_interface_collection_requests_real_route_and_interface_metrics(self):
        import json

        payload = {
            "adapters": [], "configurations": [], "ip_addresses": [], "dns_servers": [],
            "default_routes": [], "interface_metrics": [], "vpn_connections": [],
            "collection_error": "",
        }
        completed = type("Completed", (), {
            "stdout": json.dumps(payload), "stderr": "", "returncode": 0,
        })()
        with patch("src.network_guardian.diagnostic_core.subprocess.run", return_value=completed) as run:
            get_network_interfaces()
        command = run.call_args.args[0][-1]
        self.assertIn("Find-NetRoute -RemoteIPAddress", command)
        self.assertIn("Get-NetRoute -AddressFamily IPv4 |", command)
        self.assertIn("RouteMetric,InterfaceMetric", command)
        self.assertNotIn("EffectiveMetric", command)

    def test_happ_tunnel_adapter_is_recognized_as_likely_vpn(self):
        result = parse_network_snapshot({
            "adapters": [{
                "Name": "tunnel-adapter", "InterfaceDescription": "Happ Tunnel",
                "ifIndex": 39, "Status": "Up", "Virtual": True, "HardwareInterface": False,
            }],
            "configurations": [],
            "default_routes": [{"InterfaceIndex": 39, "NextHop": "0.0.0.0", "RouteMetric": 0}],
            "interface_metrics": [{"InterfaceIndex": 39, "InterfaceMetric": 25}],
            "vpn_connections": [],
        })
        self.assertEqual(result["vpn"]["status"], "likely_active")
        self.assertEqual(result["vpn"]["traffic_through_vpn"], "yes")
        self.assertTrue(result["adapters"][0]["vpn_likely"])

    def test_radmin_overlay_adapter_does_not_count_as_internet_vpn(self):
        result = parse_network_snapshot({
            "adapters": [{
                "Name": "Radmin VPN", "InterfaceDescription": "Famatech Radmin VPN Ethernet Adapter",
                "ifIndex": 55, "Status": "Up", "Virtual": True, "HardwareInterface": False,
            }],
            "configurations": [], "default_routes": [], "interface_metrics": [],
            "vpn_connections": [],
        })
        self.assertEqual(result["vpn"]["status"], "not_detected")
        self.assertFalse(result["adapters"][0]["vpn_likely"])
        self.assertEqual(result["adapters"][0]["vpn_indicators"], [])
        self.assertIn("Radmin VPN", result["adapters"][0]["network_indicators"][0])

    def test_multiple_routes_without_all_metrics_are_not_arbitrarily_selected(self):
        result = parse_network_snapshot({
            "adapters": [
                {"Name": "Tunnel", "InterfaceDescription": "Happ Tunnel", "ifIndex": 39,
                 "Status": "Up", "Virtual": True, "HardwareInterface": False},
                {"Name": "Ethernet", "InterfaceDescription": "Ethernet Controller", "ifIndex": 7,
                 "Status": "Up", "Virtual": False, "HardwareInterface": True},
            ],
            "configurations": [],
            "default_routes": [
                {"InterfaceIndex": 39, "NextHop": "0.0.0.0", "RouteMetric": 0},
                {"InterfaceIndex": 7, "NextHop": "192.0.2.1", "RouteMetric": 10},
            ],
            "interface_metrics": [{"InterfaceIndex": 39, "InterfaceMetric": 25}],
            "vpn_connections": [],
        })
        self.assertIsNone(result["primary_default_route"])
        self.assertEqual(result["vpn"]["traffic_through_vpn"], "unknown")


    def test_radmin_teredo_and_wan_miniports_do_not_trigger_vpn_detection(self):
        result = parse_network_snapshot({
            "adapters": [
                {"Name": "Radmin VPN", "InterfaceDescription": "Famatech Radmin VPN Ethernet Adapter",
                 "ifIndex": 55, "Status": "Up", "Virtual": True, "HardwareInterface": False},
                {"Name": "Teredo", "InterfaceDescription": "Microsoft Teredo Tunneling Pseudo-Interface",
                 "ifIndex": 11, "Status": "Up", "Virtual": True, "HardwareInterface": False},
                {"Name": "Local Area Connection* 6", "InterfaceDescription": "WAN Miniport (IP)",
                 "ifIndex": 16, "Status": "Up", "Virtual": True, "HardwareInterface": False},
                {"Name": "Ethernet", "InterfaceDescription": "Realtek PCIe GbE Family Controller",
                 "ifIndex": 8, "Status": "Up", "Virtual": False, "HardwareInterface": True},
            ],
            "configurations": [],
            "default_routes": [{"InterfaceIndex": 8, "NextHop": "192.0.2.1",
                                "RouteMetric": 0, "InterfaceMetric": 25}],
            "interface_metrics": [],
            "vpn_connections": [],
        })
        self.assertEqual(result["vpn"]["status"], "not_detected")
        self.assertEqual(result["vpn"]["traffic_through_vpn"], "no")
        self.assertEqual(result["ipv4_routing"]["default_route_analysis"]["selected_interface_index"], 8)
        self.assertTrue(all(not adapter["vpn_indicators"] for adapter in result["adapters"][:3]))

    def test_vpn_state_uses_likely_active_for_known_virtual_adapter(self):
        result = parse_network_snapshot({
            "adapters": [{"Name": "Tunnel", "InterfaceDescription": "Wintun Tunnel",
                          "ifIndex": 42, "Status": "Up", "Virtual": True,
                          "HardwareInterface": False}],
            "configurations": [], "default_routes": [], "vpn_connections": [],
        })
        self.assertEqual(result["vpn"]["status"], "likely_active")
        self.assertEqual(result["vpn"]["source"], "virtual_adapter")

    def test_vpn_state_is_not_detected_without_known_signals(self):
        result = parse_network_snapshot({
            "adapters": [{"Name": "Ethernet", "InterfaceDescription": "Ethernet Controller",
                          "ifIndex": 7, "Status": "Up", "Virtual": False,
                          "HardwareInterface": True}],
            "configurations": [], "default_routes": [], "vpn_connections": [],
        })
        self.assertEqual(result["vpn"]["status"], "not_detected")

    def test_active_windows_vpn_profile_maps_to_adapter_interface_index(self):
        result = parse_network_snapshot({
            "adapters": [{"Name": "Work VPN", "InterfaceDescription": "WAN Miniport (IKEv2)",
                          "ifIndex": 31, "Status": "Up", "Virtual": False,
                          "HardwareInterface": False}],
            "configurations": [{"InterfaceIndex": 31, "InterfaceAlias": "Work VPN"}],
            "default_routes": [],
            "ipv4_routes": [{"InterfaceIndex": 31, "DestinationPrefix": "0.0.0.0/0",
                             "NextHop": "0.0.0.0", "RouteMetric": 5, "InterfaceMetric": 10}],
            "vpn_connections": [{"Name": "Work VPN", "ConnectionStatus": "Connected"}],
            "find_net_route": {"InterfaceIndex": 31, "DestinationPrefix": "0.0.0.0/0",
                               "NextHop": "0.0.0.0"},
        })
        self.assertEqual(result["vpn"]["status"], "confirmed")
        self.assertEqual(result["vpn"]["mapped_windows_profiles"][0]["interface_index"], 31)
        self.assertEqual(result["vpn"]["traffic_through_vpn"], "yes")

    def test_find_net_route_is_separate_and_uses_route_result(self):
        result = parse_network_snapshot({
            "adapters": [{"Name": "Tunnel", "InterfaceDescription": "Wintun Tunnel",
                          "ifIndex": 42, "Status": "Up", "Virtual": True,
                          "HardwareInterface": False}],
            "configurations": [], "default_routes": [],
            "find_net_route": {"InterfaceIndex": 42, "DestinationPrefix": "0.0.0.0/0",
                               "NextHop": "0.0.0.0", "RouteMetric": 0},
        })
        self.assertEqual(result["ipv4_routing"]["find_net_route"]["interface_index"], 42)
        self.assertEqual(result["ipv4_routing"]["find_net_route"]["traffic_through_detected_vpn"], "yes")
        self.assertEqual(result["ipv4_routing"]["default_route_analysis"]["status"], "not_found")

    def test_split_tunnel_pair_uses_longest_prefix_over_default_route(self):
        result = parse_network_snapshot({
            "adapters": [
                {"Name": "Tunnel", "InterfaceDescription": "Wintun Tunnel", "ifIndex": 42,
                 "Status": "Up", "Virtual": True, "HardwareInterface": False},
                {"Name": "Ethernet", "InterfaceDescription": "Ethernet Controller", "ifIndex": 7,
                 "Status": "Up", "Virtual": False, "HardwareInterface": True},
            ],
            "configurations": [],
            "ipv4_routes": [
                {"InterfaceIndex": 7, "DestinationPrefix": "0.0.0.0/0",
                 "NextHop": "192.0.2.1", "RouteMetric": 1, "InterfaceMetric": 1},
                {"InterfaceIndex": 42, "DestinationPrefix": "0.0.0.0/1",
                 "NextHop": "0.0.0.0", "RouteMetric": 100, "InterfaceMetric": 100},
                {"InterfaceIndex": 42, "DestinationPrefix": "128.0.0.0/1",
                 "NextHop": "0.0.0.0", "RouteMetric": 100, "InterfaceMetric": 100},
            ],
            "vpn_connections": [],
        })
        analysis = result["ipv4_routing"]["ipv4_route_selection"]
        self.assertEqual(analysis["status"], "selected")
        self.assertEqual(analysis["selected_interface_index"], 42)
        self.assertEqual(analysis["method"], "longest_prefix_match")
        self.assertEqual(result["ipv4_routing"]["default_route_analysis"]["selected_interface_index"], 7)
        self.assertTrue(result["ipv4_routing"]["split_tunnel_analysis"]["detected"])

    def test_default_route_tie_or_incomplete_metrics_returns_unknown(self):
        result = parse_network_snapshot({
            "adapters": [
                {"Name": "Tunnel", "InterfaceDescription": "Wintun Tunnel", "ifIndex": 42,
                 "Status": "Up", "Virtual": True, "HardwareInterface": False},
                {"Name": "Ethernet", "InterfaceDescription": "Ethernet Controller", "ifIndex": 7,
                 "Status": "Up", "Virtual": False, "HardwareInterface": True},
            ],
            "configurations": [],
            "ipv4_routes": [
                {"InterfaceIndex": 42, "DestinationPrefix": "0.0.0.0/0",
                 "NextHop": "0.0.0.0", "RouteMetric": 5, "InterfaceMetric": 5},
                {"InterfaceIndex": 7, "DestinationPrefix": "0.0.0.0/0",
                 "NextHop": "192.0.2.1", "RouteMetric": 5, "InterfaceMetric": 5},
            ],
            "vpn_connections": [],
        })
        self.assertEqual(result["ipv4_routing"]["default_route_analysis"]["status"], "unknown")
        self.assertIsNone(result["primary_default_route"])

    def test_network_collector_requests_find_net_route_and_all_ipv4_routes(self):
        completed = type("Completed", (), {
            "stdout": '{"adapters":[],"configurations":[],"default_routes":[],"ipv4_routes":[],"find_net_route":null,"vpn_connections":[]}',
            "stderr": "", "returncode": 0,
        })()
        with patch("src.network_guardian.diagnostic_core.subprocess.run", return_value=completed) as run:
            get_network_interfaces()
        command = run.call_args.args[0][-1]
        self.assertIn("Get-NetRoute -AddressFamily IPv4 |", command)
        self.assertIn("$routeTarget = '1.1.1.1'", command)
        self.assertIn("Find-NetRoute -RemoteIPAddress $routeTarget", command)
        self.assertIn("MSFT_NetRoute", command)
        self.assertIn("Get-VpnConnection -ErrorAction Stop", command)
        self.assertIn("Get-VpnConnection -AllUserConnection -ErrorAction Stop", command)
        self.assertIn("$userVpnQuerySucceeded -and $allUserVpnQuerySucceeded", command)
        self.assertEqual(run.call_args.kwargs["timeout"], 20.0)


    def test_find_net_route_accepts_ifindex_property_from_cim_route(self):
        result = parse_network_snapshot({
            "adapters": [{"Name": "Tunnel", "InterfaceDescription": "Wintun Tunnel",
                          "ifIndex": 42, "Status": "Up", "Virtual": True,
                          "HardwareInterface": False}],
            "configurations": [], "default_routes": [],
            "find_net_route": {"ifIndex": 42, "DestinationPrefix": "0.0.0.0/0",
                               "NextHop": "0.0.0.0"},
        })
        self.assertEqual(result["ipv4_routing"]["find_net_route"]["interface_index"], 42)
        self.assertEqual(result["ipv4_routing"]["find_net_route"]["traffic_through_detected_vpn"], "yes")


    def test_vpn_state_is_unknown_when_windows_profile_query_failed(self):
        result = parse_network_snapshot({
            "adapters": [{"Name": "Ethernet", "InterfaceDescription": "Ethernet Controller",
                          "ifIndex": 7, "Status": "Up", "Virtual": False,
                          "HardwareInterface": True}],
            "configurations": [], "default_routes": [], "vpn_connections": [],
            "vpn_collection_succeeded": False,
        })
        self.assertEqual(result["vpn"]["status"], "unknown")


    def test_unmapped_active_windows_profile_keeps_route_use_unknown(self):
        result = parse_network_snapshot({
            "adapters": [
                {"Name": "Tunnel", "InterfaceDescription": "Wintun Tunnel", "ifIndex": 42,
                 "Status": "Up", "Virtual": True, "HardwareInterface": False},
                {"Name": "Ethernet", "InterfaceDescription": "Ethernet Controller", "ifIndex": 7,
                 "Status": "Up", "Virtual": False, "HardwareInterface": True},
            ],
            "configurations": [],
            "default_routes": [
                {"InterfaceIndex": 7, "NextHop": "192.0.2.1", "RouteMetric": 1,
                 "InterfaceMetric": 1},
            ],
            "vpn_connections": [
                {"Name": "Corporate VPN", "ConnectionStatus": "Connected"},
            ],
        })
        self.assertEqual(result["vpn"]["status"], "confirmed")
        self.assertFalse(result["vpn"]["mapped_windows_profiles"][0]["interface_match"])
        self.assertEqual(result["vpn"]["traffic_through_vpn"], "unknown")

    def test_unverified_profile_interface_index_is_not_used_for_route_matching(self):
        result = parse_network_snapshot({
            "adapters": [
                {"Name": "Ethernet", "InterfaceDescription": "Ethernet Controller", "ifIndex": 7,
                 "Status": "Up", "Virtual": False, "HardwareInterface": True},
            ],
            "configurations": [],
            "default_routes": [
                {"InterfaceIndex": 7, "NextHop": "192.0.2.1", "RouteMetric": 1,
                 "InterfaceMetric": 1},
            ],
            "vpn_connections": [
                {"Name": "Corporate VPN", "ConnectionStatus": "Connected", "InterfaceIndex": 99},
            ],
        })
        self.assertEqual(result["vpn"]["status"], "confirmed")
        self.assertIsNone(result["vpn"]["mapped_windows_profiles"][0]["interface_index"])
        self.assertEqual(result["vpn"]["traffic_through_vpn"], "unknown")


    def test_netsh_ipv4_interface_metric_parser_ignores_headers_and_parses_numeric_columns(self):
        output = """Idx     Met         MTU          State                Name
---  ----------  ----------  ------------  ---------------------------
  8          25        1500  connected     Ethernet
 39           5        1500  connected     Happ Tunnel
 55          35        1500  connected     Radmin VPN
"""
        self.assertEqual(
            _parse_netsh_ipv4_interface_metrics(output),
            {8: 25, 39: 5, 55: 35},
        )

    def test_unstable_network_snapshot_suppresses_vpn_and_route_conclusions(self):
        result = parse_network_snapshot({
            "adapters": [
                {"Name": "Tunnel", "InterfaceDescription": "Wintun Tunnel", "ifIndex": 42,
                 "Status": "Up", "Virtual": True, "HardwareInterface": False},
                {"Name": "Ethernet", "InterfaceDescription": "Ethernet Controller", "ifIndex": 7,
                 "Status": "Up", "Virtual": False, "HardwareInterface": True},
            ],
            "configurations": [],
            "default_routes": [
                {"InterfaceIndex": 42, "NextHop": "0.0.0.0", "RouteMetric": 1, "InterfaceMetric": 1},
                {"InterfaceIndex": 7, "NextHop": "192.0.2.1", "RouteMetric": 10, "InterfaceMetric": 10},
            ],
            "ipv4_routes": [
                {"InterfaceIndex": 42, "DestinationPrefix": "0.0.0.0/0",
                 "NextHop": "0.0.0.0", "RouteMetric": 1, "InterfaceMetric": 1},
                {"InterfaceIndex": 7, "DestinationPrefix": "0.0.0.0/0",
                 "NextHop": "192.0.2.1", "RouteMetric": 10, "InterfaceMetric": 10},
            ],
            "find_net_route": {"InterfaceIndex": 42, "DestinationPrefix": "0.0.0.0/0"},
            "vpn_connections": [],
            "snapshot_consistent": False,
        })
        self.assertEqual(result["status"], "partial")
        self.assertEqual(result["snapshot_consistency"]["status"], "unstable")
        self.assertEqual(result["vpn"]["status"], "unknown")
        self.assertEqual(result["vpn"]["traffic_through_vpn"], "unknown")
        self.assertEqual(result["ipv4_routing"]["default_route_analysis"]["status"], "unstable_snapshot")
        self.assertEqual(result["ipv4_routing"]["split_tunnel_analysis"]["status"], "unstable_snapshot")
        self.assertEqual(result["ipv4_routing"]["ipv4_route_selection"]["status"], "unstable_snapshot")
        self.assertEqual(result["ipv4_routing"]["find_net_route"]["status"], "unstable_snapshot")
        self.assertIsNone(result["primary_default_route"])

    def test_stable_network_snapshot_is_reported_without_downgrading_results(self):
        result = parse_network_snapshot({
            "adapters": [{"Name": "Ethernet", "InterfaceDescription": "Ethernet Controller",
                          "ifIndex": 7, "Status": "Up", "Virtual": False,
                          "HardwareInterface": True}],
            "configurations": [],
            "default_routes": [
                {"InterfaceIndex": 7, "NextHop": "192.0.2.1", "RouteMetric": 1,
                 "InterfaceMetric": 25},
            ],
            "vpn_connections": [],
            "snapshot_consistent": True,
        })
        self.assertEqual(result["snapshot_consistency"]["status"], "stable")
        self.assertEqual(result["ipv4_routing"]["default_route_analysis"]["status"], "selected")
        self.assertEqual(result["status"], "ok")

    def test_netsh_parser_rejects_conflicting_duplicate_interface_metrics(self):
        output = """Idx Met MTU State Name
 39   5 1500 connected Tunnel
 39  10 1500 connected Tunnel
  8  25 1500 connected Ethernet
"""
        self.assertEqual(_parse_netsh_ipv4_interface_metrics(output), {8: 25})

    def test_netsh_metric_fallback_resolves_missing_happ_interface_metric(self):
        result = parse_network_snapshot({
            "adapters": [
                {"Name": "Happ Tunnel", "InterfaceDescription": "Happ Tunnel", "ifIndex": 39,
                 "Status": "Up", "Virtual": True, "HardwareInterface": False},
                {"Name": "Ethernet", "InterfaceDescription": "Ethernet Controller", "ifIndex": 8,
                 "Status": "Up", "Virtual": False, "HardwareInterface": True},
            ],
            "configurations": [],
            "default_routes": [
                {"InterfaceIndex": 39, "DestinationPrefix": "0.0.0.0/0",
                 "NextHop": "0.0.0.0", "RouteMetric": 0, "InterfaceMetric": None},
                {"InterfaceIndex": 8, "DestinationPrefix": "0.0.0.0/0",
                 "NextHop": "192.0.2.1", "RouteMetric": 0, "InterfaceMetric": None},
            ],
            "interface_metrics": [
                {"InterfaceIndex": 39, "InterfaceMetric": None},
                {"InterfaceIndex": 8, "InterfaceMetric": 25},
            ],
            "netsh_ipv4_interfaces": (
                "Idx Met MTU State Name\n"
                "--- --- --- ----- ----\n"
                " 39   5 1500 connected Happ Tunnel\n"
                "  8  25 1500 connected Ethernet\n"
            ),
            "vpn_connections": [],
        })
        analysis = result["ipv4_routing"]["default_route_analysis"]
        self.assertEqual(analysis["status"], "selected")
        self.assertEqual(analysis["selected_interface_index"], 39)
        happ_route = next(r for r in result["default_routes"] if r["interface_index"] == 39)
        self.assertEqual(happ_route["interface_metric"], 5)
        self.assertEqual(happ_route["interface_metric_source"], "netsh interface ipv4")

    def test_null_metric_duplicate_does_not_overwrite_a_valid_interface_metric(self):
        result = parse_network_snapshot({
            "adapters": [
                {"Name": "Tunnel", "InterfaceDescription": "Wintun Tunnel", "ifIndex": 42,
                 "Status": "Up", "Virtual": True, "HardwareInterface": False},
                {"Name": "Ethernet", "InterfaceDescription": "Ethernet Controller", "ifIndex": 7,
                 "Status": "Up", "Virtual": False, "HardwareInterface": True},
            ],
            "configurations": [],
            "default_routes": [
                {"InterfaceIndex": 42, "NextHop": "0.0.0.0", "RouteMetric": 0, "InterfaceMetric": None},
                {"InterfaceIndex": 7, "NextHop": "192.0.2.1", "RouteMetric": 0, "InterfaceMetric": 30},
            ],
            "interface_metrics": [
                {"InterfaceIndex": 42, "InterfaceMetric": None},
                {"InterfaceIndex": 42, "InterfaceMetric": 10},
            ],
            "vpn_connections": [],
        })
        analysis = result["ipv4_routing"]["default_route_analysis"]
        self.assertEqual(analysis["status"], "selected")
        self.assertEqual(analysis["selected_interface_index"], 42)

    def test_conflicting_interface_metric_observations_remain_unknown(self):
        result = parse_network_snapshot({
            "adapters": [
                {"Name": "Tunnel", "InterfaceDescription": "Wintun Tunnel", "ifIndex": 42,
                 "Status": "Up", "Virtual": True, "HardwareInterface": False},
                {"Name": "Ethernet", "InterfaceDescription": "Ethernet Controller", "ifIndex": 7,
                 "Status": "Up", "Virtual": False, "HardwareInterface": True},
            ],
            "configurations": [],
            "default_routes": [
                {"InterfaceIndex": 42, "NextHop": "0.0.0.0", "RouteMetric": 0, "InterfaceMetric": None},
                {"InterfaceIndex": 7, "NextHop": "192.0.2.1", "RouteMetric": 0, "InterfaceMetric": 25},
            ],
            "interface_metrics": [
                {"InterfaceIndex": 42, "InterfaceMetric": 5},
                {"InterfaceIndex": 42, "InterfaceMetric": 10},
            ],
            "netsh_ipv4_interfaces": (
                "Idx Met MTU State Name\n"
                " 42   5 1500 connected Tunnel\n"
            ),
            "vpn_connections": [],
        })
        analysis = result["ipv4_routing"]["default_route_analysis"]
        self.assertEqual(analysis["status"], "unknown")
        self.assertIsNone(analysis["selected_interface_index"])

    def test_disagreeing_powershell_and_netsh_metrics_remain_unknown(self):
        result = parse_network_snapshot({
            "adapters": [
                {"Name": "Tunnel", "InterfaceDescription": "Wintun Tunnel", "ifIndex": 42,
                 "Status": "Up", "Virtual": True, "HardwareInterface": False},
                {"Name": "Ethernet", "InterfaceDescription": "Ethernet Controller", "ifIndex": 7,
                 "Status": "Up", "Virtual": False, "HardwareInterface": True},
            ],
            "configurations": [],
            "default_routes": [
                {"InterfaceIndex": 42, "NextHop": "0.0.0.0", "RouteMetric": 0, "InterfaceMetric": None},
                {"InterfaceIndex": 7, "NextHop": "192.0.2.1", "RouteMetric": 0, "InterfaceMetric": None},
            ],
            "interface_metrics": [
                {"InterfaceIndex": 42, "InterfaceMetric": 25},
                {"InterfaceIndex": 7, "InterfaceMetric": 30},
            ],
            "netsh_ipv4_interfaces": (
                "Idx Met MTU State Name\n"
                " 42   5 1500 connected Tunnel\n"
                "  7  30 1500 connected Ethernet\n"
            ),
            "vpn_connections": [],
        })
        analysis = result["ipv4_routing"]["default_route_analysis"]
        self.assertEqual(analysis["status"], "unknown")
        tunnel = next(r for r in result["default_routes"] if r["interface_index"] == 42)
        self.assertIsNone(tunnel["interface_metric"])
        self.assertEqual(tunnel["interface_metric_source"], "conflicting_observations")

    def test_route_and_interface_metric_disagreement_is_not_silently_preferred(self):
        result = parse_network_snapshot({
            "adapters": [
                {"Name": "Tunnel", "InterfaceDescription": "Wintun Tunnel", "ifIndex": 42,
                 "Status": "Up", "Virtual": True, "HardwareInterface": False},
                {"Name": "Ethernet", "InterfaceDescription": "Ethernet Controller", "ifIndex": 7,
                 "Status": "Up", "Virtual": False, "HardwareInterface": True},
            ],
            "configurations": [],
            "default_routes": [
                {"InterfaceIndex": 42, "NextHop": "0.0.0.0", "RouteMetric": 0, "InterfaceMetric": 5},
                {"InterfaceIndex": 7, "NextHop": "192.0.2.1", "RouteMetric": 0, "InterfaceMetric": 25},
            ],
            "interface_metrics": [
                {"InterfaceIndex": 42, "InterfaceMetric": 15},
                {"InterfaceIndex": 7, "InterfaceMetric": 25},
            ],
            "vpn_connections": [],
        })
        analysis = result["ipv4_routing"]["default_route_analysis"]
        self.assertEqual(analysis["status"], "unknown")
        tunnel = next(r for r in result["default_routes"] if r["interface_index"] == 42)
        self.assertIsNone(tunnel["interface_metric"])
        self.assertEqual(tunnel["interface_metric_source"], "conflicting_observations")

    def test_multiple_default_routes_on_one_interface_still_identify_interface(self):
        result = parse_network_snapshot({
            "adapters": [
                {"Name": "Tunnel", "InterfaceDescription": "Wintun Tunnel", "ifIndex": 42,
                 "Status": "Up", "Virtual": True, "HardwareInterface": False},
            ],
            "configurations": [],
            "default_routes": [
                {"InterfaceIndex": 42, "NextHop": "0.0.0.0", "RouteMetric": 0, "InterfaceMetric": None},
                {"InterfaceIndex": 42, "NextHop": "192.0.2.2", "RouteMetric": 5, "InterfaceMetric": None},
            ],
            "vpn_connections": [],
        })
        analysis = result["ipv4_routing"]["default_route_analysis"]
        self.assertEqual(analysis["status"], "selected")
        self.assertEqual(analysis["selected_interface_index"], 42)
        self.assertIn("одному интерфейсу", analysis["message"])

    def test_network_collector_requests_netsh_metric_fallback(self):
        import json

        payload = {
            "adapters": [], "configurations": [], "ip_addresses": [], "dns_servers": [],
            "default_routes": [], "ipv4_routes": [], "find_net_route": None,
            "interface_metrics": [], "netsh_ipv4_interfaces": "",
            "vpn_connections": [], "collection_error": "",
        }
        completed = type("Completed", (), {
            "stdout": json.dumps(payload), "stderr": "", "returncode": 0,
        })()
        with patch("src.network_guardian.diagnostic_core.subprocess.run", return_value=completed) as run:
            get_network_interfaces()
        command = run.call_args.args[0][-1]
        self.assertIn("netsh.exe interface ipv4 show interfaces", command)
        self.assertIn("netsh_ipv4_interfaces=$netshIPv4Interfaces", command)
        self.assertIn("snapshot_consistent=$snapshotConsistent", command)
        self.assertIn("$finalIPv4Routes = @(Get-NetRoute -AddressFamily IPv4", command)


    def test_destination_route_uses_longest_prefix_over_default_route(self):
        result = parse_network_snapshot({
            "adapters": [],
            "configurations": [],
            "ipv4_routes": [
                {"InterfaceIndex": 8, "DestinationPrefix": "0.0.0.0/0",
                 "NextHop": "192.0.2.1", "RouteMetric": 0, "InterfaceMetric": 25},
                {"InterfaceIndex": 39, "DestinationPrefix": "203.0.113.0/24",
                 "NextHop": "0.0.0.0", "RouteMetric": 10, "InterfaceMetric": 0},
            ],
            "find_net_route": {"InterfaceIndex": 39, "DestinationPrefix": "203.0.113.0/24",
                               "NextHop": "0.0.0.0", "RouteMetric": 10, "InterfaceMetric": 0},
            "find_net_route_destination": "203.0.113.7",
            "vpn_connections": [],
            "vpn_collection_succeeded": True,
            "snapshot_consistent": True,
        })
        analysis = result["ipv4_routing"]["destination_route_analysis"]
        self.assertEqual(analysis["status"], "selected")
        self.assertEqual(analysis["selected_interface_index"], 39)
        self.assertEqual(analysis["prefix_length"], 24)
        self.assertEqual(analysis["agreement"], "match")

    def test_destination_route_keeps_equal_metric_interface_tie_unknown(self):
        result = parse_network_snapshot({
            "adapters": [],
            "configurations": [],
            "ipv4_routes": [
                {"InterfaceIndex": 8, "DestinationPrefix": "203.0.113.0/24",
                 "NextHop": "192.0.2.1", "RouteMetric": 10, "InterfaceMetric": 5},
                {"InterfaceIndex": 39, "DestinationPrefix": "203.0.113.0/24",
                 "NextHop": "0.0.0.0", "RouteMetric": 10, "InterfaceMetric": 5},
            ],
            "find_net_route": {"InterfaceIndex": 39, "DestinationPrefix": "203.0.113.0/24"},
            "find_net_route_destination": "203.0.113.7",
            "vpn_connections": [],
            "vpn_collection_succeeded": True,
            "snapshot_consistent": True,
        })
        analysis = result["ipv4_routing"]["destination_route_analysis"]
        self.assertEqual(analysis["status"], "unknown")
        self.assertIsNone(analysis["selected_interface_index"])
        self.assertEqual(analysis["agreement"], "unverified")

    def test_destination_route_is_suppressed_for_unstable_snapshot(self):
        result = parse_network_snapshot({
            "adapters": [],
            "configurations": [],
            "ipv4_routes": [
                {"InterfaceIndex": 39, "DestinationPrefix": "203.0.113.0/24",
                 "NextHop": "0.0.0.0", "RouteMetric": 10, "InterfaceMetric": 0},
            ],
            "find_net_route": {"InterfaceIndex": 39},
            "find_net_route_destination": "203.0.113.7",
            "vpn_connections": [],
            "vpn_collection_succeeded": True,
            "snapshot_consistent": False,
        })
        analysis = result["ipv4_routing"]["destination_route_analysis"]
        self.assertEqual(analysis["status"], "unstable_snapshot")
        self.assertIsNone(analysis["selected_interface_index"])

    def test_network_collector_rejects_non_ipv4_destination(self):
        with patch("src.network_guardian.diagnostic_core.subprocess.run") as run:
            result = get_network_interfaces("example.com")
        self.assertEqual(result["status"], "error")
        run.assert_not_called()


    def test_run_diagnostics_routes_to_first_resolved_target_ipv4(self):
        with patch("src.network_guardian.diagnostic_core.get_default_gateway", return_value=None), \
             patch("src.network_guardian.diagnostic_core.get_local_ip", return_value=None), \
             patch("src.network_guardian.diagnostic_core.check_gateway", return_value={"status": "unknown"}), \
             patch("src.network_guardian.diagnostic_core.check_dns", return_value={"status": "ok", "addresses": ["203.0.113.9", "203.0.113.10"]}), \
             patch("src.network_guardian.diagnostic_core.get_network_interfaces", return_value={"status": "ok"}) as collect, \
             patch("src.network_guardian.diagnostic_core.check_external_connection", return_value={"status": "ok"}), \
             patch("src.network_guardian.diagnostic_core.check_connection_stability", return_value={"status": "ok"}), \
             patch("src.network_guardian.diagnostic_core.get_configured_dns_servers", return_value={"status": "ok"}), \
             patch("src.network_guardian.diagnostic_core.check_dns_over_udp", return_value={"status": "ok", "addresses": []}), \
             patch("src.network_guardian.diagnostic_core.compare_dns_results", return_value={"status": "same"}), \
             patch("src.network_guardian.diagnostic_core.check_https", return_value={"status": "ok"}), \
             patch("src.network_guardian.diagnostic_core.check_http", return_value={"status": "ok"}), \
             patch("src.network_guardian.diagnostic_core.check_route", return_value={"status": "ok"}):
            report = run_diagnostics("example.test")
        collect.assert_called_once_with(destination_ip="203.0.113.9")
        self.assertEqual(report["checks"]["dns"]["addresses"], ["203.0.113.9", "203.0.113.10"])

    def test_run_diagnostics_skips_destination_route_when_dns_has_no_ipv4(self):
        with patch("src.network_guardian.diagnostic_core.get_default_gateway", return_value=None), \
             patch("src.network_guardian.diagnostic_core.get_local_ip", return_value=None), \
             patch("src.network_guardian.diagnostic_core.check_gateway", return_value={"status": "unknown"}), \
             patch("src.network_guardian.diagnostic_core.check_dns", return_value={"status": "no_ipv4_records", "addresses": [], "ipv6_addresses": ["2001:db8::10"]}), \
             patch("src.network_guardian.diagnostic_core.get_network_interfaces", return_value={"status": "ok"}) as collect, \
             patch("src.network_guardian.diagnostic_core.check_external_connection", return_value={"status": "ok"}), \
             patch("src.network_guardian.diagnostic_core.check_connection_stability", return_value={"status": "ok"}), \
             patch("src.network_guardian.diagnostic_core.get_configured_dns_servers", return_value={"status": "ok"}), \
             patch("src.network_guardian.diagnostic_core.check_dns_over_udp", return_value={"status": "nxdomain", "addresses": []}), \
             patch("src.network_guardian.diagnostic_core.compare_dns_results", return_value={"status": "same"}), \
             patch("src.network_guardian.diagnostic_core.check_https") as https_check, \
             patch("src.network_guardian.diagnostic_core.check_http") as http_check, \
             patch("src.network_guardian.diagnostic_core.check_https_ipv6", return_value={"status": "not_available"}), \
             patch("src.network_guardian.diagnostic_core.check_http_ipv6", return_value={"status": "not_available"}), \
             patch("src.network_guardian.diagnostic_core.check_route", return_value={"status": "error"}) as route_check, \
             patch("src.network_guardian.diagnostic_core.check_ipv6_route_table", return_value={"status": "selected"}) as ipv6_route:
            report = run_diagnostics("ipv6-only.example")
        collect.assert_called_once_with(destination_ip=None)
        self.assertEqual(report["checks"]["dns"]["status"], "no_ipv4_records")
        route_check.assert_called_once_with("ipv6-only.example", address_family=6)
        ipv6_route.assert_called_once_with("2001:db8::10", set())
        https_check.assert_not_called()
        http_check.assert_not_called()
        self.assertEqual(report["checks"]["https"]["status"], "not_available")
        self.assertEqual(report["checks"]["http"]["status"], "not_available")
        self.assertEqual(report["checks"]["https"]["reason"], "no_ipv4_records")
        self.assertEqual(report["checks"]["https_ipv6"]["status"], "not_available")


class IPv6RouteTableTests(unittest.TestCase):
    def test_ipv6_route_table_collector_parses_windows_result(self):
        payload = {
            "routes": [{
                "InterfaceIndex": 39, "DestinationPrefix": "::/0",
                "RouteMetric": 0, "InterfaceMetric": 5, "NextHop": "::",
            }],
            "interface_metrics": [],
            "netsh_interfaces": "",
            "find_route": {
                "status": "selected", "interface_index": 39,
                "interface_alias": "Tunnel",
            },
            "snapshot_consistent": True,
            "collection_error": None,
        }
        completed = type("Completed", (), {
            "stdout": __import__("json").dumps(payload),
            "stderr": "", "returncode": 0,
        })()
        with patch("src.network_guardian.diagnostic_core.subprocess.run", return_value=completed) as run:
            result = check_ipv6_route_table("2001:4860:4860::8888", {39})
        self.assertEqual(result["status"], "selected")
        self.assertEqual(result["interface_index"], 39)
        self.assertEqual(result["destination_route_analysis"]["agreement"], "match")
        self.assertEqual(result["traffic_through_detected_vpn"], "yes")
        command = run.call_args.args[0][-1]
        self.assertIn("Get-NetRoute -AddressFamily IPv6", command)
        self.assertIn("Find-NetRoute", command)
        self.assertIn("Get-NetIPAddress -AddressFamily IPv6", command)
        self.assertIn("Get-NetAdapterBinding", command)
        self.assertIn("ping.exe -6", command)

    def test_windows_network_unreachable_is_classified_as_no_route(self):
        exc = OSError("network unreachable")
        exc.winerror = 10051
        result = _ipv6_connection_failure(exc)
        self.assertEqual(result["status"], "no_route")
        self.assertIn("IPv6", result["message"])

    def test_wrapped_windows_network_unreachable_keeps_no_route_classification(self):
        original = OSError("[WinError 10051] network is unreachable")
        original.winerror = 10051
        wrapped = OSError("Не удалось подключиться по IPv6: " + str(original))
        wrapped.__cause__ = original
        result = _ipv6_connection_failure(wrapped)
        self.assertEqual(result["status"], "no_route")
        self.assertEqual(result["error"], str(wrapped))

    def test_ipv6_socket_wrapper_preserves_original_winsock_error(self):
        original = OSError("[WinError 10051] network is unreachable")
        original.winerror = 10051
        raw = MagicMock()
        raw.connect.side_effect = original
        with patch("src.network_guardian.diagnostic_core.socket.socket", return_value=raw):
            with self.assertRaises(OSError) as caught:
                from src.network_guardian.diagnostic_core import _connect_ipv6
                _connect_ipv6("ipv6.example", 443, ["2001:db8::10"])
        self.assertIs(caught.exception.__cause__, original)
        self.assertEqual(_ipv6_connection_failure(caught.exception)["status"], "no_route")

    def _route(self, index, prefix, metric=10, interface_metric=5, next_hop="::"):
        return {
            "InterfaceIndex": index, "DestinationPrefix": prefix,
            "RouteMetric": metric, "InterfaceMetric": interface_metric,
            "NextHop": next_hop,
        }

    def test_longest_prefix_wins_over_ipv6_default_route(self):
        payload = {
            "routes": [
                self._route(8, "::/0", 10, 25),
                self._route(39, "2001:db8:1234::/48", 900, 900),
            ],
            "interface_metrics": [], "find_route": {
                "status": "selected", "interface_index": 39, "interface_alias": "Tunnel",
            },
            "snapshot_consistent": True,
        }
        result = _analyze_ipv6_route_table("2001:db8:1234::10", payload, {39})
        self.assertEqual(result["status"], "selected")
        self.assertEqual(result["interface_index"], 39)
        self.assertEqual(result["destination_route_analysis"]["prefix_length"], 48)
        self.assertEqual(result["destination_route_analysis"]["agreement"], "match")
        self.assertEqual(result["traffic_through_detected_vpn"], "yes")

    def test_equal_prefix_routes_use_complete_metrics(self):
        payload = {
            "routes": [
                self._route(8, "::/0", 20, 10),
                self._route(39, "::/0", 10, 10),
            ],
            "interface_metrics": [], "find_route": {"status": "selected", "interface_index": 39},
            "snapshot_consistent": True,
        }
        result = _analyze_ipv6_route_table("2001:4860:4860::8888", payload, {39})
        self.assertEqual(result["interface_index"], 39)
        self.assertEqual(result["destination_route_analysis"]["method"], "longest_prefix_then_metric")

    def test_equal_metrics_on_different_interfaces_remain_unknown(self):
        payload = {
            "routes": [self._route(8, "::/0", 10, 10), self._route(39, "::/0", 10, 10)],
            "interface_metrics": [], "find_route": {"status": "selected", "interface_index": 39},
            "snapshot_consistent": True,
        }
        result = _analyze_ipv6_route_table("2001:4860:4860::8888", payload, {39})
        self.assertEqual(result["status"], "unknown")
        self.assertIsNone(result["destination_route_analysis"]["selected_interface_index"])
        self.assertEqual(result["destination_route_analysis"]["agreement"], "unverified")

    def test_split_tunnel_pair_is_detected(self):
        payload = {
            "routes": [self._route(39, "::/1"), self._route(39, "8000::/1")],
            "interface_metrics": [], "find_route": {"status": "selected", "interface_index": 39},
            "snapshot_consistent": True,
        }
        result = _analyze_ipv6_route_table("2001:4860:4860::8888", payload, {39})
        self.assertEqual(result["split_tunnel_analysis"]["status"], "selected")
        self.assertEqual(result["split_tunnel_analysis"]["interface_index"], 39)

    def test_missing_ipv6_route_is_not_reported_as_transport_error(self):
        payload = {
            "routes": [], "interface_metrics": [],
            "find_route": {"status": "not_found", "interface_index": None},
            "snapshot_consistent": True,
        }
        result = _analyze_ipv6_route_table("2001:4860:4860::8888", payload, set())
        self.assertEqual(result["status"], "not_found")
        self.assertIsNone(result["interface_index"])
        self.assertEqual(result["traffic_through_detected_vpn"], "unknown")

    def test_unstable_ipv6_snapshot_suppresses_route_conclusions(self):
        payload = {
            "routes": [self._route(39, "::/0")],
            "interface_metrics": [], "find_route": {"status": "selected", "interface_index": 39},
            "snapshot_consistent": False,
        }
        result = _analyze_ipv6_route_table("2001:4860:4860::8888", payload, {39})
        self.assertEqual(result["status"], "unstable_snapshot")
        self.assertIsNone(result["interface_index"])
        self.assertEqual(result["traffic_through_detected_vpn"], "unknown")


    def test_ipv6_diagnosis_detects_disabled_binding_on_all_active_adapters(self):
        from src.network_guardian.diagnostic_core import _analyze_ipv6_configuration
        result = _analyze_ipv6_configuration({
            "snapshot_consistent": True, "adapters": [{"ifIndex": 8, "Status": "Up"}],
            "ipv6_bindings": [{"InterfaceIndex": 8, "Enabled": False}],
        }, {"status": "not_found"}, {"status": "not_found"})
        self.assertEqual(result["reason"], "ipv6_disabled")
        self.assertEqual(result["confidence"], "high")

    def test_ipv6_diagnosis_distinguishes_link_local_only_from_usable_address(self):
        from src.network_guardian.diagnostic_core import _analyze_ipv6_configuration
        result = _analyze_ipv6_configuration({
            "snapshot_consistent": True, "adapters": [{"ifIndex": 8, "Status": "Up"}],
            "ip_interfaces": [{"InterfaceIndex": 8, "ConnectionState": "Connected"}],
            "ipv6_bindings": [{"InterfaceIndex": 8, "Enabled": True}],
            "ip_addresses": [{"InterfaceIndex": 8, "IPAddress": "fe80::1234", "AddressState": "Preferred"}],
        }, {"status": "not_found"}, {"status": "not_found"})
        self.assertEqual(result["reason"], "no_usable_address")
        self.assertEqual(result["link_local_address_count"], 1)
        self.assertEqual(result["usable_unicast_address_count"], 0)

    def test_ipv6_diagnosis_exposes_nonpreferred_and_link_local_address_states(self):
        from src.network_guardian.diagnostic_core import _analyze_ipv6_configuration
        result = _analyze_ipv6_configuration({
            "snapshot_consistent": True,
            "adapters": [{"ifIndex": 8, "Status": "Up"}, {"ifIndex": 9, "Status": "Up"}],
            "ip_interfaces": [
                {"InterfaceIndex": 8, "ConnectionState": "Connected"},
                {"InterfaceIndex": 9, "ConnectionState": "Connected"},
            ],
            "ipv6_bindings": [
                {"InterfaceIndex": 8, "Enabled": True},
                {"InterfaceIndex": 9, "Enabled": True},
            ],
            "ip_addresses": [
                {"InterfaceIndex": 8, "IPAddress": "fe80::1234", "AddressState": "Preferred", "PrefixLength": 64},
                {"InterfaceIndex": 9, "IPAddress": "fdfd::1234", "AddressState": "Deprecated", "PrefixLength": 64},
            ],
        }, {"status": "not_found"}, {"status": "not_found"})
        self.assertEqual(result["reason"], "no_usable_address")
        self.assertEqual(result["link_local_address_count"], 1)
        self.assertEqual(result["assigned_unicast_address_count"], 1)
        self.assertEqual(result["usable_unicast_address_count"], 0)
        self.assertEqual(result["address_state_counts"], {"preferred": 1, "deprecated": 1})
        self.assertIn("AddressState", result["message"])
        self.assertEqual(result["address_inventory"][1]["address_type"], "unique_local")

    def test_ipv6_diagnosis_normalizes_all_numeric_windows_dad_states(self):
        from src.network_guardian.diagnostic_core import _analyze_ipv6_configuration

        result = _analyze_ipv6_configuration({
            "snapshot_consistent": True,
            "adapters": [{"ifIndex": 8, "Status": "Up"}],
            "ip_interfaces": [{"InterfaceIndex": 8, "ConnectionState": "Connected"}],
            "ipv6_bindings": [{"InterfaceIndex": 8, "Enabled": True}],
            "ip_addresses": [
                {"InterfaceIndex": 8, "IPAddress": "2001:db8::10", "AddressState": "0"},
                {"InterfaceIndex": 8, "IPAddress": "2001:db8::11", "AddressState": 1},
                {"InterfaceIndex": 8, "IPAddress": "2001:db8::12", "AddressState": "2"},
                {"InterfaceIndex": 8, "IPAddress": "2001:db8::13", "AddressState": 3},
                {"InterfaceIndex": 8, "IPAddress": "2001:db8::14", "AddressState": "4"},
            ],
        }, {"status": "not_found"}, {"status": "not_found"})

        self.assertEqual(result["address_state_counts"], {
            "invalid": 1,
            "tentative": 1,
            "duplicate": 1,
            "deprecated": 1,
            "preferred": 1,
        })
        self.assertEqual(result["assigned_unicast_address_count"], 5)
        self.assertEqual(result["usable_unicast_address_count"], 1)
        self.assertEqual(result["reason"], "no_default_route")
        self.assertEqual(
            [item["address_state"] for item in result["address_inventory"]],
            ["invalid", "tentative", "duplicate", "deprecated", "preferred"],
        )
        self.assertEqual(result["address_inventory"][-1]["address_state_raw"], "4")
        self.assertTrue(result["address_inventory"][-1]["preferred"])

    def test_ipv6_diagnosis_accepts_textual_and_numeric_preferred_state(self):
        from src.network_guardian.diagnostic_core import _analyze_ipv6_configuration

        payload = {
            "snapshot_consistent": True,
            "adapters": [{"ifIndex": 8, "Status": "Up"}],
            "ip_interfaces": [{"InterfaceIndex": 8, "ConnectionState": "Connected"}],
            "ipv6_bindings": [{"InterfaceIndex": 8, "Enabled": True}],
            "ip_addresses": [
                {"InterfaceIndex": 8, "IPAddress": "2001:db8::20", "AddressState": "Preferred"},
                {"InterfaceIndex": 8, "IPAddress": "2001:db8::21", "AddressState": 4},
            ],
        }
        result = _analyze_ipv6_configuration(
            payload, {"status": "not_found"}, {"status": "not_found"}
        )
        self.assertEqual(result["usable_unicast_address_count"], 2)
        self.assertEqual(result["address_state_counts"], {"preferred": 2})

    def test_ipv6_diagnosis_reports_active_interfaces_without_binding_evidence(self):
        from src.network_guardian.diagnostic_core import _analyze_ipv6_configuration
        result = _analyze_ipv6_configuration({
            "snapshot_consistent": True,
            "adapters": [{"ifIndex": 8, "Status": "Up"}],
            "ip_interfaces": [{"InterfaceIndex": 8, "ConnectionState": "Connected"}],
            "ipv6_bindings": [{"InterfaceIndex": 39, "Enabled": True}],
            "ip_addresses": [],
        }, {"status": "not_found"}, {"status": "not_found"})
        self.assertEqual(result["ipv6_binding_unknown_active_indexes"], [8])
        self.assertEqual(result["reason"], "no_usable_address")

    def test_ipv6_diagnosis_detects_missing_default_route_with_usable_address(self):
        from src.network_guardian.diagnostic_core import _analyze_ipv6_configuration
        result = _analyze_ipv6_configuration({
            "snapshot_consistent": True, "adapters": [{"ifIndex": 8, "Status": "Up"}],
            "ipv6_bindings": [{"InterfaceIndex": 8, "Enabled": True}],
            "ip_addresses": [{"InterfaceIndex": 8, "IPAddress": "fd12:3456::10", "AddressState": "Preferred"}],
        }, {"status": "not_found"}, {"status": "not_found"})
        self.assertEqual(result["reason"], "no_default_route")
        self.assertEqual(result["usable_unicast_address_count"], 1)

    def test_ipv6_gateway_no_reply_is_uncertain_not_proof_of_unreachable(self):
        from src.network_guardian.diagnostic_core import _analyze_ipv6_configuration
        result = _analyze_ipv6_configuration({
            "snapshot_consistent": True,
            "gateway_probe": [{"InterfaceIndex": 8, "NextHop": "fe80::1", "Status": "no_reply"}],
        }, {"status": "selected", "selected_interface_index": 8}, {"status": "selected", "prefix_length": 0})
        self.assertEqual(result["reason"], "gateway_no_reply")
        self.assertEqual(result["confidence"], "low")
        self.assertIn("не доказывает", result["message"])

    def test_ipv6_gateway_reply_is_reported_separately(self):
        from src.network_guardian.diagnostic_core import _analyze_ipv6_configuration
        result = _analyze_ipv6_configuration({
            "snapshot_consistent": True,
            "gateway_probe": [{"InterfaceIndex": 8, "NextHop": "fe80::1", "Status": "reply"}],
        }, {"status": "selected", "selected_interface_index": 8}, {"status": "selected", "prefix_length": 0})
        self.assertEqual(result["reason"], "gateway_reply")

    def test_ipv6_diagnosis_does_not_call_specific_route_missing_default(self):
        from src.network_guardian.diagnostic_core import _analyze_ipv6_configuration
        result = _analyze_ipv6_configuration({
            "snapshot_consistent": True,
            "ip_addresses": [{"InterfaceIndex": 8, "IPAddress": "2001:4860::10", "AddressState": "Preferred"}],
        }, {"status": "not_found"}, {"status": "selected"})
        self.assertEqual(result["reason"], "route_present")

    def test_ipv6_diagnosis_does_not_call_ambiguous_routes_missing(self):
        from src.network_guardian.diagnostic_core import _analyze_ipv6_configuration
        result = _analyze_ipv6_configuration({
            "snapshot_consistent": True,
            "ip_addresses": [{"InterfaceIndex": 8, "IPAddress": "2001:4860::10", "AddressState": "Preferred"}],
        }, {"status": "unknown"}, {"status": "unknown"})
        self.assertEqual(result["reason"], "unknown")

    def test_ipv6_diagnosis_remains_unknown_for_unstable_snapshot(self):
        from src.network_guardian.diagnostic_core import _analyze_ipv6_configuration
        result = _analyze_ipv6_configuration({
            "snapshot_consistent": False, "adapters": [{"ifIndex": 8, "Status": "Up"}],
            "ipv6_bindings": [{"InterfaceIndex": 8, "Enabled": False}],
        }, {"status": "not_found"}, {"status": "not_found"})
        self.assertEqual(result["reason"], "snapshot_unverified")
        self.assertEqual(result["confidence"], "none")


if __name__ == "__main__":
    unittest.main()
