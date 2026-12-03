import os
from pathlib import Path
from fastapi import FastAPI, Depends, BackgroundTasks
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session
from sqlalchemy import select, func
from .db import Base, engine, get_db
from .models import City, SourceRun
from .sync import sync_all, sync_lovac, sync_terralyse, sync_dvf, sync_insee
from .scheduler import start_scheduler

Base.metadata.create_all(bind=engine)
if os.getenv("SYNC_ON_START", "false").lower() == "true":
    start_scheduler()
app = FastAPI(title="IMMO PULSE API", version="0.4.0")
FRONTEND = Path(os.getenv("FRONTEND_DIR", "/app/frontend"))

@app.get("/api/health")
def health(db: Session = Depends(get_db)):
    return {"status":"ok","app":"IMMO PULSE","version":"0.4.0","cities_in_database":db.scalar(select(func.count(City.id))) or 0}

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
    if task is None: return {"error":"Source inconnue"}
    background_tasks.add_task(task)
    return {"accepted":True,"message":f"Synchronisation {source} lancée."}

@app.get("/api/cities")
def cities(q: str="", sort: str="gross_yield", limit: int=100, db: Session=Depends(get_db)):
    allowed={"gross_yield":City.gross_yield,"vacancy_rate":City.vacancy_rate,"price_m2":City.price_m2,"name":City.name}
    order=allowed.get(sort,City.gross_yield)
    query=select(City)
    if q: query=query.where(City.name.ilike(f"%{q}%"))
    rows=db.scalars(query.order_by(order.desc().nullslast()).limit(min(max(limit,1),1000))).all()
    return {"count":len(rows),"items":[{k:getattr(c,k) for k in ["insee_code","name","department","rent_monthly_m2","price_m2","gross_yield","private_vacant","private_vacant_over_2y","vacancy_rate","dvf_median_price_m2","dvf_sales_count","population","population_year","score","score_status","coverage","data_quality"]} for c in rows],"note":"Score global masqué tant que les six familles ne sont pas suffisamment renseignées."}

@app.get("/api/stats")
def stats(db: Session=Depends(get_db)):
    count=lambda col: db.scalar(select(func.count(City.id)).where(col.is_not(None))) or 0
    return {"cities":db.scalar(select(func.count(City.id))) or 0,"with_yield":count(City.gross_yield),"with_vacancy":count(City.vacancy_rate),"full_scores":count(City.score)}

@app.get("/")
def index():
    return FileResponse(FRONTEND/"index.html")
