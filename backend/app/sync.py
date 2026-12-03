from datetime import datetime, timezone
from sqlalchemy import select
from .db import SessionLocal
from .models import City, SourceRun
from .connectors import fetch_lovac, normalize_lovac, fetch_terralyse, fetch_insee_population, normalize_insee_population, fetch_dvf, aggregate_dvf, fetch_insee_comparator, normalize_insee_comparator
from .scoring import compute_score, quality_label
from .insee_log_t10 import fetch_insee_log_t10

# Each connector owns these fields. A successful refresh replaces the complete
# source snapshot, including clearing values that have become unavailable or confidential.
SOURCE_FIELDS = {
    "lovac": (
        "private_vacant", "private_vacant_over_2y", "private_stock",
        "vacancy_rate", "vacancy_rate_2020", "vacancy_rate_change_5y",
        "long_term_vacancy_rate",
    ),
    "terralyse": (
        "rent_monthly_m2", "price_m2", "gross_yield",
        "price_vs_department", "rent_estimate_confidence",
    ),
    "dvf": ("dvf_median_price_m2", "dvf_sales_count"),
    "insee": (
        "population", "population_year", "population_growth_5y",
        "population_growth_10y", "poverty_rate", "median_income",
        "unemployment_rate", "tenant_household_share",
        "tenant_households_2012", "tenant_households_2017",
        "tenant_households_2023", "tenant_household_growth",
        "tenant_household_growth_10y", "primary_residences_2012",
        "primary_residences_2017", "primary_residences_2023",
        "primary_residence_growth_10y", "household_growth",
        "demand_supply_pressure",
    ),
}

def _start(db,source):
    run=SourceRun(source=source,status="running",rows_received=0,started_at=datetime.now(timezone.utc))
    db.add(run); db.commit(); db.refresh(run); return run

def _finish(db,run,status,rows,message):
    run.status=status; run.rows_received=rows; run.message=(message or "")[:2000]
    run.finished_at=datetime.now(timezone.utc); db.commit()

def _apply_source_snapshot(city, values, fields):
    """Replace source-owned values; None means unavailable, never 'keep old'."""
    for field in fields:
        if hasattr(city, field):
            setattr(city, field, values.get(field))
    for key, value in values.items():
        if key != "insee_code" and value is not None and hasattr(city, key):
            setattr(city, key, value)
    return city

def _upsert(db,code,values,source_fields=None):
    city=db.scalar(select(City).where(City.insee_code==code))
    if city is None:
        city=City(insee_code=code,name=values.get("name") or code); db.add(city)
    if source_fields is None:
        for k,v in values.items():
            if k!="insee_code" and v is not None and hasattr(city,k): setattr(city,k,v)
        return city
    return _apply_source_snapshot(city, values, source_fields)

def _replace_source_snapshot(db, rows, fields, min_retention=0.75):
    """Replace a national snapshot only when it is non-empty and not implausibly smaller."""
    if not rows:
        raise RuntimeError("Synchronisation refusée : extraction vide, anciennes données conservées.")

    cities = db.scalars(select(City)).all()
    previous_count = sum(
        1 for city in cities
        if any(getattr(city, field, None) is not None for field in fields)
    )
    if previous_count >= 20 and len(rows) < previous_count * min_retention:
        raise RuntimeError(
            f"Synchronisation refusée : {len(rows)} communes reçues contre "
            f"{previous_count} précédemment couvertes (seuil {min_retention:.0%}). "
            "Anciennes données conservées ; vérifier l'extraction avant remplacement."
        )

    for city in cities:
        for field in fields:
            setattr(city, field, None)
    for code, values in rows.items():
        _upsert(db, code, values, fields)

def _refresh_scores(db):
    for city in db.scalars(select(City)).all():
        score,status,coverage,_=compute_score(city)
        city.score=score
        city.score_status=status
        city.coverage=coverage
        city.data_quality=quality_label(coverage)

def _run(source,fn):
    db=SessionLocal(); run=_start(db,source)
    try:
        count,message=fn(db)
        _refresh_scores(db)
        _finish(db,run,"success",count,message)
    except Exception as e:
        db.rollback()
        _finish(db,run,"error",0,str(e))
    result={"source":source,"status":run.status,"rows":run.rows_received,"message":run.message}
    db.close(); return result

def sync_lovac():
    def work(db):
        rows=normalize_lovac(fetch_lovac())
        _replace_source_snapshot(db,rows,SOURCE_FIELDS["lovac"])
        return len(rows),"Données LOVAC millésime 2025 : vacance et stock utilisent le même millésime ; évolution comparée à 2020. Les valeurs secretisées restent manquantes."
    return _run("LOVAC",work)

def sync_terralyse():
    def work(db):
        rows,title=fetch_terralyse()
        _replace_source_snapshot(db,rows,SOURCE_FIELDS["terralyse"])
        return len(rows),f"Ressource automatique : {title}. Les champs non publiés sont remis à indisponible."
    return _run("TERRALYSE",work)

def sync_dvf():
    def work(db):
        frame,title=fetch_dvf(); rows=aggregate_dvf(frame)
        _replace_source_snapshot(db,rows,SOURCE_FIELDS["dvf"],min_retention=0.40)
        return len(rows),f"DVF agrégé par commune depuis {title}. Les communes sans transaction exploitable ne conservent pas d'ancienne statistique."
    return _run("DVF",work)

def sync_insee():
    def work(db):
        payload,dataset=fetch_insee_population()
        rows=normalize_insee_population(payload)
        comparator=normalize_insee_comparator(fetch_insee_comparator())
        tenants=fetch_insee_log_t10()
        for code,values in comparator.items():
            rows.setdefault(code,{}).update(values)
        for code,values in tenants.items():
            rows.setdefault(code,{}).update(values)
        _replace_source_snapshot(db,rows,SOURCE_FIELDS["insee"])
        return len(rows),f"Population communale INSEE Melodi ({dataset}), revenus/pauvreté du comparateur territorial 2026 et historique des ménages locataires LOG T10 et des résidences principales LOG T2 (2012/2017/2023). Les valeurs absentes ou confidentielles remplacent les anciennes valeurs."
    return _run("INSEE",work)

def sync_all():
    return [sync_lovac(),sync_terralyse(),sync_dvf(),sync_insee()]
