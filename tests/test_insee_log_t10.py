import unittest

from app.insee_log_t10 import normalize_insee_log_t10


class InseeLogT10Tests(unittest.TestCase):
    def test_extracts_tenant_households_and_growth_for_three_census_years(self):
        rows = [
            ("59360", "Loos", "2012", 5514.39504, "A", None),
            ("59360", "Loos", "2017", 5798.47341, "A", None),
            ("59360", "Loos", "2023", 6587.86325, "A", None),
            ("COM-59350", "Lille", "2012", 82171.16711, "A", None),
            ("COM-59350", "Lille", "2017", 84143.3524, "A", None),
            ("COM-59350", "Lille", "2023", 90769.06925, "A", None),
        ]
        result = normalize_insee_log_t10(rows)
        self.assertAlmostEqual(result["59360"]["tenant_households_2023"], 6587.86325)
        self.assertAlmostEqual(
            result["59360"]["tenant_household_growth"],
            (6587.86325 / 5798.47341 - 1) * 100,
        )
        self.assertAlmostEqual(
            result["59360"]["tenant_household_growth_10y"],
            (6587.86325 / 5514.39504 - 1) * 100,
        )
        self.assertAlmostEqual(result["59350"]["tenant_households_2012"], 82171.16711)

    def test_missing_or_confidential_values_are_not_replaced_with_zero(self):
        rows = [
            ("59360", "Loos", "2012", 5514, "A", None),
            ("59360", "Loos", "2017", 5798, "A", None),
            ("59360", "Loos", "2023", None, "A", None),
            ("59361", "Town", "2012", 100, "A", None),
            ("59361", "Town", "2017", 110, "A", None),
            ("59361", "Town", "2023", 120, "A", "C"),
        ]
        result = normalize_insee_log_t10(rows)
        self.assertNotIn("59360", result)
        self.assertNotIn("59361", result)

    def test_growth_is_missing_when_prior_census_is_unavailable(self):
        result = normalize_insee_log_t10([
            ("59360", "Loos", "2023", 6587, "A", None),
        ])
        self.assertIsNone(result["59360"]["tenant_household_growth"])
        self.assertIsNone(result["59360"]["tenant_household_growth_10y"])


if __name__ == "__main__":
    unittest.main()
