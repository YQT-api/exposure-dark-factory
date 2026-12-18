import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))
import server  # noqa: E402


class HealthTest(unittest.TestCase):
    def test_health_ok(self):
        self.assertEqual(server.health()["status"], "ok")


if __name__ == "__main__":
    unittest.main()
