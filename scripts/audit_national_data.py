"""Read-only live audit of IMMO PULSE national data connectors.

This script downloads and normalizes source data but never writes to the app database.
"""
import json
import sys
from pathlib import Path

from app.connectors import (
    fetch_lovac, normalize_lovac, fetch_terralyse,
    fetch_insee_population, normalize_insee_population,
    fetch_insee_comparator, normalize_insee_comparator,
    fetch_dvf, aggregate_dvf,
)
from app.insee_log_t10 import fetch_insee_log_t10

MIN_COMMUNES = {"lovac": 20000, "terralyse": 1000, "dvf": 500, "insee": 20000}


def audit_lovac():
    raw = fetch_lovac()
    rows = normalize_lovac(raw)
    return {"raw_rows": len(raw), "communes": len(rows),
            "fields": {k: sum(v.get(k) is not None for v in rows.values())
                       for k in ("vacancy_rate", "long_term_vacancy_rate", "private_stock")}}


def audit_terralyse():
    rows, title = fetch_terralyse()
    return {"resource": title, "communes": len(rows),
            "fields": {k: sum(v.get(k) is not None for v in rows.values())
                       for k in ("gross_yield", "rent_monthly_m2", "price_m2")}}


def audit_dvf():
    frame, title = fetch_dvf()
    rows = aggregate_dvf(frame)
    return {"resource": title, "raw_rows": len(frame), "communes": len(rows),
            "apartment_sales": sum(v["dvf_sales_count"] for v in rows.values()),
            "fields": {"median_price_m2": sum(v.get("dvf_median_price_m2") is not None
                                                for v in rows.values())}}


def audit_insee():
    payload, dataset = fetch_insee_population()
    population = normalize_insee_population(payload)
    comparator = normalize_insee_comparator(fetch_insee_comparator())
    housing = fetch_insee_log_t10()
    codes = set(population) | set(comparator) | set(housing)
    merged = {}
    for source in (population, comparator, housing):
        for code, values in source.items():
            merged.setdefault(code, {}).update(values)
    fields = ("population", "poverty_rate", "median_income",
              "tenant_household_growth", "primary_residence_growth_10y")
    return {"population_dataset": dataset,
            "population_observations": len(payload.get("observations", [])),
            "population_communes": len(population),
            "comparator_communes": len(comparator),
            "housing_communes": len(housing),
            "merged_communes": len(codes),
            "fields": {k: sum(v.get(k) is not None for v in merged.values()) for k in fields}}


AUDITORS = {"lovac": audit_lovac, "terralyse": audit_terralyse,
            "dvf": audit_dvf, "insee": audit_insee}


def main():
    selected = sys.argv[1] if len(sys.argv) > 1 else "lovac"
    sources = list(AUDITORS) if selected == "all" else [selected]
    if any(source not in AUDITORS for source in sources):
        raise SystemExit(f"Source inconnue : {selected}")
    report = {"result": "success", "sources": {}}
    failures = []
    for source in sources:
        print(f"\n=== Audit {source.upper()} ===", flush=True)
        try:
            result = AUDITORS[source]()
            result["minimum_expected_communes"] = MIN_COMMUNES[source]
            result["minimum_reached"] = result["communes" if source != "insee" else "merged_communes"] >= MIN_COMMUNES[source]
            if not result["minimum_reached"]:
                raise RuntimeError(f"Couverture trop faible : {result.get('communes', result.get('merged_communes'))} communes.")
            report["sources"][source] = result
            print(json.dumps(result, ensure_ascii=False, indent=2), flush=True)
        except Exception as exc:
            failures.append({"source": source, "error": str(exc)})
            report["sources"][source] = {"status": "error", "error": str(exc)}
            print(f"ECHEC {source}: {exc}", flush=True)
            if selected != "all":
                break
    if failures:
        report["result"] = "failure"
        report["failures"] = failures
    Path("national-data-audit.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print("\nRapport écrit dans national-data-audit.json", flush=True)
    if failures:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
