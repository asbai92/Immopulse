def compute_score(city):
    """Score provisoire honnête : aucun score global sans six familles de données."""
    available = []
    if city.gross_yield is not None:
        yield_score = max(0, min(100, (city.gross_yield - 3) / 5 * 80 + 20))
        available.append(("rentabilite", yield_score))
    if city.vacancy_rate is not None:
        vacancy_score = max(0, min(100, 100 - city.vacancy_rate * 4))
        available.append(("vacance", vacancy_score))
    coverage = len(available) / 6 * 100
    if len(available) < 4:
        return None, "insuffisant", coverage
    return None, "provisoire", coverage
