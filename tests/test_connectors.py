import unittest
from unittest.mock import patch
from types import SimpleNamespace
import pandas as pd

from app.connectors import normalize_lovac, fetch_terralyse


class LovacConnectorTests(unittest.TestCase):
    def test_exact_2026_fields_and_secret_values(self):
        rows = normalize_lovac([
            {"CODGEO_26":"01004","LIBGEO_26":"Ambérieu-en-Bugey","DEP":"01","LIB_DEP":"Ain",
             "LIB_REG":"Auvergne-Rhône-Alpes","pp_vacant_26":"587",
             "pp_vacant_plus_2ans_26":"210","ff_pp_total_25":"6005"},
            {"CODGEO_26":"01006","LIBGEO_26":"Ambléon","DEP":"01",
             "pp_vacant_26":"s","pp_vacant_plus_2ans_26":"s","ff_pp_total_25":"s"}
        ])
        self.assertAlmostEqual(rows["01004"]["vacancy_rate"], 100*587/6005)
        self.assertAlmostEqual(rows["01004"]["long_term_vacancy_rate"], 100*210/6005)
        self.assertIsNone(rows["01006"]["vacancy_rate"])
        self.assertIsNone(rows["01006"]["private_vacant"])


class TerralyseConnectorTests(unittest.TestCase):
    def test_verified_2026_columns_and_department_comparison(self):
        frame = pd.DataFrame([
            {"code_insee":"59000","commune":"Alpha","code_departement":"59","departement":"Nord",
             "region":"Hauts-de-France","loyer_appartement_m2_mois_2025":"12.0",
             "observations_loyer_appartement":"50","precision_loyer_appartement":"commune",
             "loyer_appartement_fiable":"oui","prix_m2_appartement_2025":"2000",
             "rendement_brut_appartement_pct":"7.2"},
            {"code_insee":"59100","commune":"Beta","code_departement":"59","departement":"Nord",
             "region":"Hauts-de-France","loyer_appartement_m2_mois_2025":"10.0",
             "observations_loyer_appartement":"20","precision_loyer_appartement":"maille",
             "loyer_appartement_fiable":"non","prix_m2_appartement_2025":"1000",
             "rendement_brut_appartement_pct":"12.0"},
        ])
        with patch("app.connectors._download_frame", return_value=(frame, {"title":"Données par commune"})):
            rows, title = fetch_terralyse()
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows["59000"]["gross_yield"], 7.2)
        self.assertEqual(rows["59000"]["rent_estimate_confidence"], 100.0)
        self.assertEqual(rows["59100"]["rent_estimate_confidence"], 35.0)
        self.assertAlmostEqual(rows["59000"]["price_vs_department"], 33.333333, places=4)
        self.assertAlmostEqual(rows["59100"]["price_vs_department"], -33.333333, places=4)


if __name__ == "__main__":
    unittest.main()
