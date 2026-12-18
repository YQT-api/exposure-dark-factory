import unittest
from tests.test_s3_3b2_asof import AsOfQueryTests

from exposure_service.store import state_snapshot


class HistoricalAsOfTests(AsOfQueryTests):
    """Basic history selection and D7 refusal behavior over live HTTP."""
    def test_below_first_snapshot_is_initial_fleet_and_current_day_equal(self):
        self.advance_to(3)
        # History starts at day 3; day zero uses exact configured initial state.
        self.assertEqual(self.request("GET", "/exposures?as_of=0", token="ops")[1],
                         {"exposures": [], "has_more": False})
        current = self.request("GET", "/exposures", token="ops")[1]
        self.assertEqual(self.request("GET", "/exposures?as_of=3", token="ops")[1], current)

    def test_import_floor_refuses_earlier_query(self):
        imported = state_snapshot(self.store.export())
        imported["day"] = 5
        imported["history"] = []
        imported["history_floor"] = 5
        self.assertEqual(self.request("POST", "/_test/import", imported)[0], 204)
        for path in ("/exposures?as_of=4", "/summary?as_of=4"):
            status, body = self.request("GET", path, token="ops")
            self.assertEqual(status, 422)
            self.assertEqual(body["error"]["code"], "validation_failed")

    def test_summary_valid_as_of_reports_requested_day(self):
        self.advance_to(3)
        historical = self.request("GET", "/summary?as_of=1", token="ops")[1]
        self.assertEqual(historical["day"], 1)
        self.assertEqual(historical["open_exposures"], 0)
