import unittest

from exposure_service.validation import compare_versions, same_version, version


class VersionRepairTests(unittest.TestCase):
    def test_heron_release_zero_padding_and_suffix_order(self):
        self.assertTrue(same_version("2.0", "2.0.0", "heron"))
        self.assertEqual(compare_versions(version("2.0rc1", "heron"),
                                          version("2.0.0", "heron"), "heron"), -1)
        self.assertGreater(compare_versions(version("2.0.post1", "heron"),
                                            version("2.0.0", "heron"), "heron"), 0)
        self.assertGreater(compare_versions(version("1!2.0", "heron"),
                                            version("2.0.0", "heron"), "heron"), 0)

    def test_crane_alternating_runs_and_empty_digit_runs(self):
        self.assertGreater(compare_versions(version("1.2", "crane"),
                                            version("1.10", "crane"), "crane"), 0)
        self.assertLess(compare_versions(version("1~rc1", "crane"),
                                         version("1rc1", "crane"), "crane"), 0)
        self.assertLess(compare_versions(version("1.0~dfsg", "crane"),
                                         version("1.0+dfsg", "crane"), "crane"), 0)

    def test_crane_revision_is_compared_after_upstream(self):
        self.assertLess(compare_versions(version("1.2-1", "crane"),
                                         version("1.2-2", "crane"), "crane"), 0)
        self.assertLess(compare_versions(version("1.2~rc1-9", "crane"),
                                         version("1.2-1", "crane"), "crane"), 0)


if __name__ == "__main__":
    unittest.main()
