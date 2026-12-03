"""Scoring IMMO PULSE — rendement élevé, risque locatif modéré.

Chaque sous-critère est ramené sur 0-100. Les critères absents sont exclus
du calcul de leur famille, mais la famille doit couvrir au moins 50 % de
son poids interne. Le score global n'est publié que si les six familles
sont disponibles et si la couverture pondérée atteint 70 %.
"""
WEIGHTS = {
    "rentabilite": (35, {
        "gross_yield": (18, "high", 3.0, 10.0),
        "price_m2": (5, "low", 500, 3000),
        "rent_monthly_m2": (7, "high", 6, 16),
        "dvf_sales_count": (5, "high", 5, 100),
    }),
    "demande": (25, {
        "population_growth_5y": (7, "high", -5, 8),
        "tenant_household_share": (5, "high", 20, 70),
        "tenant_household_growth": (7, "high", -5, 8),
        "demand_supply_pressure": (6, "high", 0.5, 3),
    }),
    "vacance": (20, {
        "vacancy_rate": (7, "low", 3, 18),
        "long_term_vacancy_rate": (7, "low", 1, 12),
        "rental_listings_per_1000": (3, "low", 1, 40),
        "median_listing_days": (3, "low", 7, 90),
    }),
    "economie": (10, {
        "unemployment_rate": (3, "low", 5, 18),
        "poverty_rate": (3, "low", 5, 35),
        "median_income": (2, "high", 14000, 30000),
        "employment_growth": (2, "high", -5, 8),
    }),
    "demographie": (5, {
        "population_growth_10y": (1, "high", -10, 15),
        "household_growth": (2, "high", -5, 10),
        "population_growth_5y": (2, "high", -5, 8),
    }),
    "attractivite": (5, {
        "healthcare_per_1000": (1.5, "high", 0, 12),
        "transport_score": (1, "high", 0, 100),
        "education_per_1000": (1, "high", 0, 15),
        "shops_per_1000": (1, "high", 0, 25),
        "employment_catchment": (0.5, "high", 0, 100),
    }),
}

def _score(value, direction, low, high):
    if value is None:
        return None
    try:
        value = float(value)
    except (TypeError, ValueError):
        return None
    if high == low:
        return None
    ratio = (value - low) / (high - low)
    if direction == "low":
        ratio = 1 - ratio
    return max(0.0, min(100.0, ratio * 100))

def compute_score(city):
    family_scores = {}
    covered_weight = 0.0
    for family, (family_weight, criteria) in WEIGHTS.items():
        earned, present = 0.0, 0.0
        total = sum(item[0] for item in criteria.values())
        for field, (weight, direction, low, high) in criteria.items():
            value = getattr(city, field, None)
            score = _score(value, direction, low, high)
            if score is not None:
                earned += score * weight
                present += weight
        coverage = present / total if total else 0
        covered_weight += family_weight * coverage
        family_scores[family] = round(earned / present, 1) if present and coverage >= 0.5 else None

    global_coverage = round(covered_weight, 1)
    if any(v is None for v in family_scores.values()) or global_coverage < 70:
        return None, "insuffisant", global_coverage, family_scores

    score = sum(WEIGHTS[k][0] * family_scores[k] for k in WEIGHTS) / 100
    if family_scores["demande"] < 40 or family_scores["vacance"] < 35:
        score = min(score, 69)
    return round(score, 1), "complet", global_coverage, family_scores

def quality_label(coverage):
    if coverage >= 90: return "A"
    if coverage >= 80: return "B"
    if coverage >= 70: return "C"
    return "D"
