import unittest
from unittest.mock import MagicMock, patch

from src.network_guardian.diagnostic_core import (
    check_connection_stability,
    check_dns,
    check_http,
    check_route,
    get_default_gateway,
    get_local_ip,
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

    def test_dns_returns_ipv4_addresses(self):
        fake_result = [(None, None, None, None, ("203.0.113.10", 0))]
        with patch(
            "src.network_guardian.diagnostic_core.socket.getaddrinfo",
            return_value=fake_result,
        ):
            self.assertEqual(check_dns("example.test")["addresses"], ["203.0.113.10"])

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


if __name__ == "__main__":
    unittest.main()
