import unittest

from app.insee_log_t10 import add_demand_supply_pressure, normalize_insee_log_t10, normalize_insee_primary_residences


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

    def test_primary_residences_and_household_growth_from_log_t2(self):
        rows = [
            ("59360", "Loos", "2012", 11200.0, "A", None),
            ("59360", "Loos", "2017", 11900.0, "A", None),
            ("59360", "Loos", "2023", 12800.0, "A", None),
        ]
        result = normalize_insee_primary_residences(rows)
        self.assertEqual(result["59360"]["primary_residences_2023"], 12800.0)
        self.assertAlmostEqual(result["59360"]["household_growth"], (12800 / 11900 - 1) * 100)
        self.assertAlmostEqual(result["59360"]["primary_residence_growth_10y"], (12800 / 11200 - 1) * 100)

    def test_demand_supply_pressure_is_growth_rate_gap_in_percentage_points(self):
        rows = {
            "59360": {
                "tenant_household_growth": 8.0,
                "household_growth": 5.0,
            },
            "59361": {
                "tenant_household_growth": -1.0,
                "household_growth": 2.0,
            },
            "59362": {
                "tenant_household_growth": 4.0,
                "household_growth": None,
            },
        }
        result = add_demand_supply_pressure(rows)
        self.assertAlmostEqual(result["59360"]["demand_supply_pressure"], 3.0)
        self.assertAlmostEqual(result["59361"]["demand_supply_pressure"], -3.0)
        self.assertNotIn("demand_supply_pressure", result["59362"])

    def test_growth_is_missing_when_prior_census_is_unavailable(self):
        result = normalize_insee_log_t10([
            ("59360", "Loos", "2023", 6587, "A", None),
        ])
        self.assertIsNone(result["59360"]["tenant_household_growth"])
        self.assertIsNone(result["59360"]["tenant_household_growth_10y"])


if __name__ == "__main__":
    unittest.main()
