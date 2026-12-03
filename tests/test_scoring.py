import unittest
from types import SimpleNamespace
from app.scoring import compute_score

class ScoringTests(unittest.TestCase):
    def test_missing_families_never_produce_global_score(self):
        city=SimpleNamespace(gross_yield=8.0, price_m2=1200, rent_monthly_m2=10, dvf_sales_count=20,
                             vacancy_rate=8, long_term_vacancy_rate=4, rental_listings_per_1000=10, median_listing_days=30)
        score,status,coverage,families=compute_score(city)
        self.assertIsNone(score)
        self.assertEqual(status,"insuffisant")
        self.assertLess(coverage,70)

    def test_low_demand_caps_score(self):
        values={}
        for _,(_,criteria) in __import__("app.scoring",fromlist=["WEIGHTS"]).WEIGHTS.items():
            for field,(_,direction,low,high) in criteria.items():
                values[field]=(high if direction=="high" else low)
        values["tenant_household_share"]=20
        values["tenant_household_growth"]=-5
        values["demand_supply_pressure"]=0.5
        city=SimpleNamespace(**values)
        score,status,coverage,families=compute_score(city)
        self.assertEqual(status,"complet")
        self.assertLessEqual(score,69)
        self.assertEqual(coverage,100)

    def test_complete_balanced_city_scores(self):
        values={}
        for _,(_,criteria) in __import__("app.scoring",fromlist=["WEIGHTS"]).WEIGHTS.items():
            for field,(_,direction,low,high) in criteria.items():
                values[field]=(low+high)/2
        city=SimpleNamespace(**values)
        score,status,coverage,families=compute_score(city)
        self.assertEqual(status,"complet")
        self.assertEqual(score,50)
        self.assertEqual(coverage,100)

if __name__=="__main__":
    unittest.main()
