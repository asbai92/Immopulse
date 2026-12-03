import os
from pathlib import Path
from fastapi import FastAPI, Depends, BackgroundTasks, HTTPException, Query
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session
from sqlalchemy import select, func, or_, case, not_
from .db import ensure_schema, engine, get_db
from .models import City, SourceRun
from .sync import sync_all, sync_lovac, sync_terralyse, sync_dvf, sync_insee, SOURCE_FIELDS
from .scoring import compute_score, quality_label, scoring_breakdown
from .scheduler import start_scheduler

ensure_schema()
if os.getenv("SYNC_ON_START", "false").lower() == "true":
    start_scheduler()
app = FastAPI(title="IMMO PULSE API", version="0.7.0")
FRONTEND = Path(os.getenv("FRONTEND_DIR", "/app/frontend"))

@app.get("/api/health")
def health(db: Session = Depends(get_db)):
    return {"status":"ok","app":"IMMO PULSE","version":"0.7.0","cities_in_database":db.scalar(select(func.count(City.id))) or 0}

@app.get("/api/sources")
def sources(db: Session = Depends(get_db)):
    latest={}
    for source in ["LOVAC","TERRALYSE","INSEE","DVF"]:
        run=db.scalar(select(SourceRun).where(SourceRun.source==source).order_by(SourceRun.id.desc()).limit(1))
        latest[source]=None if run is None else {"status":run.status,"rows":run.rows_received,"message":run.message,"started_at":run.started_at.isoformat() if run.started_at else None,"finished_at":run.finished_at.isoformat() if run.finished_at else None}
    return latest

@app.post("/api/sync/{source}")
def sync_source(source: str, background_tasks: BackgroundTasks):
    task={"lovac":sync_lovac,"terralyse":sync_terralyse,"dvf":sync_dvf,"insee":sync_insee,"all":sync_all}.get(source.lower())
    if task is None: raise HTTPException(status_code=404, detail="Source inconnue")
    background_tasks.add_task(task)
    return {"accepted":True,"message":f"Synchronisation {source} lancée."}

@app.get("/api/cities")
def cities(q: str="", sort: str="gross_yield", limit: int=100, min_yield: float | None=Query(default=None, ge=0, le=30), max_price: float | None=Query(default=None, gt=0), min_population: int | None=Query(default=None, ge=0), max_vacancy: float | None=Query(default=None, ge=0, le=100), min_tenant_growth: float | None=None, min_demand_supply_gap: float | None=None, scored_only: bool=False, db: Session=Depends(get_db)):
    allowed={"gross_yield":City.gross_yield,"vacancy_rate":City.vacancy_rate,"vacancy_rate_change_5y":City.vacancy_rate_change_5y,"long_term_vacancy_rate":City.long_term_vacancy_rate,"price_m2":City.price_m2,"tenant_household_growth":City.tenant_household_growth,"demand_supply_pressure":City.demand_supply_pressure,"population_growth_5y":City.population_growth_5y,"name":City.name,"score":City.score}
    if sort not in allowed: raise HTTPException(status_code=400,detail="Tri non autorisé")
    query=select(City)
    if q: query=query.where(City.name.ilike(f"%{q}%"))
    if min_yield is not None: query=query.where(City.gross_yield >= min_yield)
    if max_price is not None: query=query.where(City.price_m2 <= max_price)
    if min_population is not None: query=query.where(City.population >= min_population)
    if max_vacancy is not None: query=query.where(City.vacancy_rate <= max_vacancy)
    if min_tenant_growth is not None: query=query.where(City.tenant_household_growth >= min_tenant_growth)
    if min_demand_supply_gap is not None: query=query.where(City.demand_supply_pressure >= min_demand_supply_gap)
    # Le score est recalculé à la lecture : ne jamais trier sur une valeur persistée potentiellement périmée.
    if sort == "score" or scored_only:
        rows=db.scalars(query).all()
    else:
        rows=db.scalars(query.order_by(allowed[sort].desc().nullslast()).limit(min(max(limit,1),1000))).all()
    items=[]
    for c in rows:
        score,status,coverage,families=compute_score(c)
        items.append({k:getattr(c,k) for k in ["insee_code","name","department","rent_monthly_m2","price_m2","gross_yield","private_vacant","private_vacant_over_2y","vacancy_rate","vacancy_rate_2020","vacancy_rate_change_5y","dvf_median_price_m2","dvf_sales_count","population","population_year","tenant_household_growth","demand_supply_pressure","score_status","coverage","data_quality"]}|{"score":score,"score_status":status,"coverage":coverage,"family_scores":families})
    if scored_only:
        items=[item for item in items if item["score"] is not None]
    if sort == "score":
        items.sort(key=lambda item: (item["score"] is not None, item["score"] if item["score"] is not None else -1), reverse=True)
    items=items[:min(max(limit,1),1000)]
    return {"count":len(items),"items":items,"filters":{"min_yield":min_yield,"max_price":max_price,"min_population":min_population,"max_vacancy":max_vacancy,"min_tenant_growth":min_tenant_growth,"min_demand_supply_gap":min_demand_supply_gap,"scored_only":scored_only},"note":"Les filtres numériques sont appliqués en base ; les notes sont recalculées à la lecture et les données absentes ne sont jamais transformées en zéro."}

@app.get("/api/cities/{insee_code}")
def city_detail(insee_code: str, db: Session=Depends(get_db)):
    c=db.scalar(select(City).where(City.insee_code==insee_code))
    if c is None: raise HTTPException(status_code=404,detail="Commune inconnue")
    score,status,coverage,families=compute_score(c)
    return {"insee_code":c.insee_code,"name":c.name,"score":score,"score_status":status,"coverage":coverage,"family_scores":families,"scoring_details":scoring_breakdown(c),"indicators":{k:getattr(c,k) for k in c.__table__.columns.keys() if k not in {"id","insee_code","name"}}}

@app.get("/api/quality")
def data_quality(db: Session = Depends(get_db)):
    """Return source coverage and commune-code integrity for import audits."""
    total = db.scalar(select(func.count(City.id))) or 0
    sources = {}
    for source, fields in SOURCE_FIELDS.items():
        columns = [getattr(City, field) for field in fields if hasattr(City, field)]
        if not columns:
            continue
        coverage_expr = func.sum(case((or_(*(column.is_not(None) for column in columns)), 1), else_=0))
        field_exprs = [
            func.sum(case((column.is_not(None), 1), else_=0)).label(field)
            for field, column in zip(fields, columns)
        ]
        row = db.execute(select(coverage_expr.label("covered"), *field_exprs)).one()
        covered = int(row[0] or 0)
        sources[source.upper()] = {
            "communes_covered": covered,
            "coverage_percent": round(covered * 100 / total, 2) if total else 0,
            "fields": {field: int(row[index + 1] or 0) for index, field in enumerate(fields)},
        }

    numeric_code = City.insee_code.op("GLOB")("[0-9][0-9][0-9][0-9][0-9]")
    corsican_code = City.insee_code.op("GLOB")("2[AB][0-9][0-9][0-9]")
    valid_code = or_(numeric_code, corsican_code)
    invalid_count = db.scalar(
        select(func.count(City.id)).where(not_(valid_code))
    ) or 0
    invalid_examples = db.scalars(
        select(City.insee_code).where(not_(valid_code)).limit(10)
    ).all()
    quality_rows = db.execute(
        select(City.data_quality, func.count(City.id)).group_by(City.data_quality)
    ).all()
    quality_counts = {label: 0 for label in ("A", "B", "C", "D")}
    quality_counts.update({label: count for label, count in quality_rows if label in quality_counts})
    return {
        "communes_in_database": total,
        "valid_insee_codes": total - invalid_count,
        "invalid_insee_codes": invalid_count,
        "invalid_code_examples": invalid_examples,
        "quality_distribution": quality_counts,
        "sources": sources,
    }


@app.get("/api/stats")
def stats(db: Session=Depends(get_db)):
    count=lambda col: db.scalar(select(func.count(City.id)).where(col.is_not(None))) or 0
    all_cities=db.scalars(select(City)).all()
    full_scores=sum(1 for city in all_cities if compute_score(city)[0] is not None)
    return {"cities":len(all_cities),"with_yield":count(City.gross_yield),"with_vacancy":count(City.vacancy_rate),"full_scores":full_scores}

@app.get("/")
def index():
    return FileResponse(FRONTEND/"index.html")
