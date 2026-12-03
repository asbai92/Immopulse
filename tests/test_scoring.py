import unittest
from types import SimpleNamespace
from app.scoring import WEIGHTS, compute_score

def midpoint_values():
    values={}
    for _,(_,criteria) in WEIGHTS.items():
        for field,(_,direction,low,high) in criteria.items():
            values[field]=(low+high)/2
    return values

class ScoringTests(unittest.TestCase):
    def test_missing_families_never_produce_global_score(self):
        city=SimpleNamespace(gross_yield=8.0, price_m2=1200, vacancy_rate=8)
        score,status,coverage,_=compute_score(city)
        self.assertIsNone(score)
        self.assertEqual(status,"insuffisant")
        self.assertLess(coverage,70)

    def test_low_demand_caps_score(self):
        values=midpoint_values()
        values["population_growth_5y"]=-5
        values["tenant_household_share"]=20
        values["tenant_household_growth"]=-5
        values["demand_supply_pressure"]=0.5
        city=SimpleNamespace(**values)
        score,status,coverage,_=compute_score(city)
        self.assertEqual(status,"complet")
        self.assertLessEqual(score,69)
        self.assertEqual(coverage,100)

    def test_complete_balanced_city_scores_50(self):
        city=SimpleNamespace(**midpoint_values())
        score,status,coverage,_=compute_score(city)
        self.assertEqual((score,status,coverage),(50.0,"complet",100.0))

    def test_rent_is_not_double_counted_with_yield(self):
        values=midpoint_values()
        first=compute_score(SimpleNamespace(**values))[0]
        values["rent_monthly_m2"]=999999
        second=compute_score(SimpleNamespace(**values))[0]
        self.assertEqual(first,second)

if __name__=="__main__":
    unittest.main()
