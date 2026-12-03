import unittest
from types import SimpleNamespace
from app.scoring import WEIGHTS, compute_score, scoring_breakdown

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

    def test_scoring_breakdown_exposes_bounds_and_missing_values(self):
        values=midpoint_values()
        values["tenant_household_growth"]=None
        details=scoring_breakdown(SimpleNamespace(**values))
        criterion=next(x for x in details["demande"]["criteria"] if x["field"]=="tenant_household_growth")
        self.assertIsNone(criterion["score"])
        self.assertEqual(criterion["weight"],7)
        self.assertEqual(criterion["minimum"],-5)
        self.assertEqual(details["demande"]["coverage"],72.0)

    def test_demand_supply_gap_uses_percentage_point_bounds(self):
        values=midpoint_values()
        values["demand_supply_pressure"]=3.0
        details=scoring_breakdown(SimpleNamespace(**values))
        criterion=next(x for x in details["demande"]["criteria"] if x["field"]=="demand_supply_pressure")
        self.assertEqual(criterion["minimum"],-5)
        self.assertEqual(criterion["maximum"],5)
        self.assertEqual(criterion["score"],80.0)

    def test_non_comparable_lovac_trend_is_not_scored(self):
        scored_fields = {field for _, (_, criteria) in WEIGHTS.items() for field in criteria}
        self.assertNotIn("vacancy_rate_change_5y", scored_fields)

    def test_same_population_growth_indicator_is_not_scored_twice(self):
        families = {family: set(criteria) for family, (_, criteria) in WEIGHTS.items()}
        self.assertFalse(families["demande"] & families["demographie"])
        self.assertIn("primary_residence_growth_10y", families["demographie"])

    def test_rent_is_not_double_counted_with_yield(self):
        values=midpoint_values()
        first=compute_score(SimpleNamespace(**values))[0]
        values["rent_monthly_m2"]=999999
        second=compute_score(SimpleNamespace(**values))[0]
        self.assertEqual(first,second)

if __name__=="__main__":
    unittest.main()
