import unittest
from unittest.mock import patch
from types import SimpleNamespace
import pandas as pd

from app.connectors import normalize_lovac, fetch_lovac, fetch_terralyse, fetch_insee_population, normalize_insee_population, aggregate_dvf, normalize_insee_comparator


class LovacConnectorTests(unittest.TestCase):
    def test_matched_2025_fields_historical_trend_and_secret_values(self):
        rows = normalize_lovac([
            {"CODGEO_26":"01004","LIBGEO_26":"Ambérieu-en-Bugey","DEP":"01","LIB_DEP":"Ain",
             "LIB_REG":"Auvergne-Rhône-Alpes","pp_vacant_20":"679","ff_pp_total_20":"5776",
             "pp_vacant_25":"374","pp_vacant_plus_2ans_25":"207","ff_pp_total_25":"6005",
             "pp_vacant_26":"587","pp_vacant_plus_2ans_26":"210"},
            {"CODGEO_26":"01006","LIBGEO_26":"Ambléon","DEP":"01",
             "pp_vacant_25":"s","pp_vacant_plus_2ans_25":"s","ff_pp_total_25":"s",
             "pp_vacant_20":"s","ff_pp_total_20":"s"},
            {"CODGEO_26":"NOTACODE","LIBGEO_26":"Ligne invalide","pp_vacant_25":"12"}
        ])
        self.assertAlmostEqual(rows["01004"]["vacancy_rate"], 100*374/6005)
        self.assertAlmostEqual(rows["01004"]["long_term_vacancy_rate"], 100*207/6005)
        self.assertAlmostEqual(rows["01004"]["vacancy_rate_2020"], 100*679/5776)
        self.assertAlmostEqual(rows["01004"]["vacancy_rate_change_5y"], 100*374/6005-100*679/5776)
        self.assertIsNone(rows["01006"]["vacancy_rate"])
        self.assertIsNone(rows["01006"]["private_vacant"])
        self.assertNotIn("NOTACODE", rows)



    def test_fetch_lovac_checks_advertised_total_across_pages(self):
        first = SimpleNamespace(json=lambda: {"data":[{"CODGEO_26":"01001"}], "meta":{"total":2}, "links":{"next":"https://example.test/data/?page=2"}})
        first.raise_for_status = lambda: None
        second = SimpleNamespace(json=lambda: {"data":[{"CODGEO_26":"01002"}], "meta":{"total":2}, "links":{"next":None}})
        second.raise_for_status = lambda: None
        with patch("app.connectors.SESSION.get", side_effect=[first, second]) as get:
            rows = fetch_lovac()
        self.assertEqual(len(rows), 2)
        self.assertEqual(get.call_count, 2)
        self.assertIn("page=1", get.call_args_list[0].args[0])
        self.assertIn("page_size=50", get.call_args_list[0].args[0])
        self.assertEqual(
            get.call_args_list[1].args[0],
            "https://example.test/data/?page=2"
        )

    def test_fetch_lovac_rejects_truncated_pagination(self):
        response = SimpleNamespace(json=lambda: {"data":[{"CODGEO_26":"01001"}], "meta":{"total":3}, "links":{"next":None}})
        response.raise_for_status = lambda: None
        with patch("app.connectors.SESSION.get", return_value=response):
            with self.assertRaisesRegex(RuntimeError, "1 lignes reçues sur 3"):
                fetch_lovac()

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
        self.assertEqual(rows["59100"]["rent_estimate_confidence"], 0.0)
        self.assertAlmostEqual(rows["59000"]["price_vs_department"], 33.333333, places=4)
        self.assertAlmostEqual(rows["59100"]["price_vs_department"], -33.333333, places=4)



class InseePopulationConnectorTests(unittest.TestCase):
    def test_fetch_population_requires_all_requested_years(self):
        def response(year):
            payload={"observations":[{"dimensions":{"GEO":{"id":"COM-59000"},"TIME_PERIOD":{"id":year},
                "RP_MEASURE":{"id":"POP"},"SEX":{"id":"_T"},"AGE":{"id":"_T"}},
                "measures":{"OBS_VALUE_NIVEAU":{"value":1000}}}],"totalCount":1}
            obj=SimpleNamespace(json=lambda:payload)
            obj.raise_for_status=lambda:None
            return obj
        with patch("app.connectors.SESSION.get",side_effect=[response("2012"),response("2017"),response("2023")]) as get:
            payload,dataset=fetch_insee_population()
        self.assertEqual(len(payload["observations"]),3)
        self.assertEqual(get.call_count,3)

    def test_fetch_population_rejects_truncated_year(self):
        response=SimpleNamespace(json=lambda:{"observations":[{"x":1}],"totalCount":2})
        response.raise_for_status=lambda:None
        with patch("app.connectors.SESSION.get",return_value=response):
            with self.assertRaisesRegex(RuntimeError,"INSEE Melodi 2012: réponse incomplète"):
                fetch_insee_population()

    def test_fetch_population_rejects_empty_year(self):
        response=SimpleNamespace(json=lambda:{"observations":[],"totalCount":0})
        response.raise_for_status=lambda:None
        with patch("app.connectors.SESSION.get",return_value=response):
            with self.assertRaisesRegex(RuntimeError,"INSEE Melodi 2012: aucune observation"):
                fetch_insee_population()

    def test_population_and_growth_by_commune_without_double_counting(self):
        def obs(code,year,value,age="_T",sex="_T",measure="POP"):
            return {"dimensions":{"GEO":{"id":"COM-"+code},"TIME_PERIOD":{"id":year},
                    "RP_MEASURE":{"id":measure},"SEX":{"id":sex},"AGE":{"id":age}},
                    "measures":{"OBS_VALUE_NIVEAU":{"value":value}}}
        payload={"observations":[
            obs("59000","2012",1000),obs("59000","2017",1100),obs("59000","2023",1200),
            obs("59000","2023",600,age="Y0T19"),
            obs("59001","2023",None),
            obs("2A004","2012",1000),obs("2A004","2017",1100),obs("2A004","2023",1200),
            obs("2B033","2023",800)
        ]}
        rows=normalize_insee_population(payload)
        self.assertEqual(rows["59000"]["population"],1200)
        self.assertEqual(rows["2A004"]["population"],1200)
        self.assertEqual(rows["2B033"]["population"],800)
        self.assertAlmostEqual(rows["2A004"]["population_growth_5y"],(1200/1100-1)*100)
        self.assertEqual(rows["59000"]["population_year"],"2023")
        self.assertAlmostEqual(rows["59000"]["population_growth_5y"],(1200/1100-1)*100)
        self.assertAlmostEqual(rows["59000"]["population_growth_10y"],20.0)
        self.assertNotIn("59001",rows)



class InseeComparatorTests(unittest.TestCase):
    def test_income_and_poverty_are_mapped_only_for_communes(self):
        frame=pd.DataFrame([
            {"GEO":"COM-59000","GEO_OBJECT":"COM","TAB_MEASURE_LABEL":"Niveau de vie médian (€)","TIME_PERIOD":"2023","OBS_VALUE":"22000"},
            {"GEO":"COM-59000","GEO_OBJECT":"COM","TAB_MEASURE_LABEL":"Niveau de vie médian (€)","TIME_PERIOD":"2017","OBS_VALUE":"19500"},
            {"GEO":"COM-59000","GEO_OBJECT":"COM","TAB_MEASURE_LABEL":"Taux de pauvreté (%)","OBS_VALUE":"18.4"},
            {"GEO":"COM-59000","GEO_OBJECT":"COM","TAB_MEASURE_LABEL":"Part des ménages propriétaires de leur résidence principale en 2023, en %","OBS_VALUE":"42.0"},
            {"GEO":"DEP-59","GEO_OBJECT":"DEP","TAB_MEASURE_LABEL":"Taux de pauvreté (%)","OBS_VALUE":"19.0"},
            {"GEO":"COM-59001","GEO_OBJECT":"COM","TAB_MEASURE_LABEL":"Taux de pauvreté (%)","OBS_VALUE":"s"},
        ])
        rows=normalize_insee_comparator(frame)
        self.assertEqual(rows["59000"]["median_income"],22000)
        self.assertEqual(rows["59000"]["poverty_rate"],18.4)
        self.assertEqual(rows["59000"]["tenant_household_share"],58.0)
        self.assertNotIn("59001",rows)



class DvfAggregationTests(unittest.TestCase):
    def test_one_mutation_is_counted_once_and_apartment_surfaces_are_combined(self):
        frame=pd.DataFrame([
            {"Code departement":"59","Code commune":"001","Valeur fonciere":"200000",
             "Type local":"Appartement","Surface reelle bati":"40","Date mutation":"2025-01-10",
             "No disposition":"1","No Volume":"A","No plan":"10"},
            {"Code departement":"59","Code commune":"001","Valeur fonciere":"200000",
             "Type local":"Appartement","Surface reelle bati":"60","Date mutation":"2025-01-10",
             "No disposition":"1","No Volume":"B","No plan":"11"},
            # Duplicate export line for the same local must not inflate area.
            {"Code departement":"59","Code commune":"001","Valeur fonciere":"200000",
             "Type local":"Appartement","Surface reelle bati":"40","Date mutation":"2025-01-10",
             "No disposition":"1","No Volume":"A","No plan":"10"},
            {"Code departement":"59","Code commune":"001","Valeur fonciere":"150000",
             "Type local":"Appartement","Surface reelle bati":"50","Date mutation":"2025-02-10",
             "No disposition":"2","No Volume":"C","No plan":"12"},
        ])
        result=aggregate_dvf(frame)
        self.assertEqual(result["59001"]["dvf_sales_count"],2)
        self.assertAlmostEqual(result["59001"]["dvf_median_price_m2"],2500.0)

if __name__ == "__main__":
    unittest.main()
