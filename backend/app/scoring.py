"""Scoring IMMO PULSE — rendement élevé, risque locatif modéré.

Le rendement brut reste le moteur principal. Le loyer au m² n'est pas noté
une seconde fois car il entre déjà dans le calcul du rendement. Les critères
de cohérence et de fiabilité sont distincts et ne sont notés que si leur
source fournit réellement les données nécessaires.
"""
WEIGHTS = {
    "rentabilite": (35, {
        "gross_yield": (18, "high", 3.0, 10.0),
        "price_m2": (5, "low", 500, 3000),
        "price_vs_department": (7, "low", -30, 30),
        "rent_estimate_confidence": (5, "high", 0, 100),
    }),
    "demande": (25, {
        "population_growth_5y": (7, "high", -5, 8),
        "tenant_household_share": (5, "high", 20, 70),
        "tenant_household_growth": (7, "high", -5, 8),
        "demand_supply_pressure": (6, "high", -5, 5),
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
        "primary_residence_growth_10y": (2, "high", -10, 20),
        "household_growth": (2, "high", -5, 10),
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
            score = _score(getattr(city, field, None), direction, low, high)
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

def scoring_breakdown(city):
    """Expose chaque critère, sa valeur, ses bornes et son score normalisé."""
    result = {}
    for family, (family_weight, criteria) in WEIGHTS.items():
        total_weight = sum(item[0] for item in criteria.values())
        present_weight = 0.0
        details = []
        weighted_score = 0.0
        for field, (weight, direction, low, high) in criteria.items():
            value = getattr(city, field, None)
            normalized = _score(value, direction, low, high)
            if normalized is not None:
                present_weight += weight
                weighted_score += normalized * weight
            details.append({
                "field": field,
                "value": value,
                "weight": weight,
                "direction": direction,
                "minimum": low,
                "maximum": high,
                "score": round(normalized, 1) if normalized is not None else None,
            })
        coverage = round(present_weight / total_weight * 100, 1) if total_weight else 0
        family_score = round(weighted_score / present_weight, 1) if present_weight and coverage >= 50 else None
        result[family] = {
            "weight_global": family_weight,
            "score": family_score,
            "coverage": coverage,
            "criteria": details,
        }
    return result
