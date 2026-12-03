import unittest
from types import SimpleNamespace
from app.sync import _apply_source_snapshot

class SourceSnapshotTests(unittest.TestCase):
    def test_missing_value_clears_previous_source_value(self):
        city = SimpleNamespace(vacancy_rate=8.4, vacancy_rate_2020=7.1, private_stock=1200)
        _apply_source_snapshot(city, {"vacancy_rate": None, "private_stock": 1300},
                               ("vacancy_rate", "vacancy_rate_2020", "private_stock"))
        self.assertIsNone(city.vacancy_rate)
        self.assertIsNone(city.vacancy_rate_2020)
        self.assertEqual(city.private_stock, 1300)

    def test_refresh_does_not_clear_other_sources(self):
        city = SimpleNamespace(vacancy_rate=8.4, gross_yield=7.2)
        _apply_source_snapshot(city, {"vacancy_rate": 9.1},
                               ("vacancy_rate",))
        self.assertEqual(city.vacancy_rate, 9.1)
        self.assertEqual(city.gross_yield, 7.2)

    def test_secretized_or_omitted_values_are_not_retained(self):
        city = SimpleNamespace(tenant_household_growth=4.5, poverty_rate=18.0)
        _apply_source_snapshot(city, {"poverty_rate": 19.0},
                               ("tenant_household_growth", "poverty_rate"))
        self.assertIsNone(city.tenant_household_growth)
        self.assertEqual(city.poverty_rate, 19.0)

if __name__ == "__main__":
    unittest.main()
