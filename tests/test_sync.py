import unittest
from types import SimpleNamespace
from app.sync import _apply_source_snapshot, _replace_source_snapshot

class FakeScalars:
    def __init__(self, rows):
        self.rows = rows

    def all(self):
        return self.rows


class FakeDB:
    def __init__(self, cities):
        self.cities = cities

    def scalars(self, _statement):
        return FakeScalars(self.cities)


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

    def test_empty_snapshot_is_rejected_without_clearing_existing_data(self):
        city = SimpleNamespace(vacancy_rate=8.4)
        with self.assertRaisesRegex(RuntimeError, "extraction vide"):
            _replace_source_snapshot(FakeDB([city]), {}, ("vacancy_rate",))
        self.assertEqual(city.vacancy_rate, 8.4)

    def test_implausibly_small_snapshot_is_rejected(self):
        cities = [SimpleNamespace(vacancy_rate=8.0) for _ in range(100)]
        incoming = {f"{i:05d}": {"vacancy_rate": 9.0} for i in range(60)}
        with self.assertRaisesRegex(RuntimeError, "seuil 75%"):
            _replace_source_snapshot(FakeDB(cities), incoming, ("vacancy_rate",))
        self.assertTrue(all(city.vacancy_rate == 8.0 for city in cities))

if __name__ == "__main__":
    unittest.main()
