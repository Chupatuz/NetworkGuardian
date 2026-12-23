import unittest
from unittest.mock import patch

from src.network_guardian.diagnostic_core import (
    check_dns,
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


if __name__ == "__main__":
    unittest.main()
