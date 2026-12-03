from datetime import datetime, timezone
from sqlalchemy import select
from .db import SessionLocal
from .models import City, SourceRun
from .connectors import fetch_lovac, normalize_lovac, fetch_terralyse, fetch_insee_population, normalize_insee_population, fetch_dvf, aggregate_dvf, fetch_insee_comparator, normalize_insee_comparator
from .scoring import compute_score, quality_label
from .insee_log_t10 import fetch_insee_log_t10

def _start(db,source):
    run=SourceRun(source=source,status="running",rows_received=0,started_at=datetime.now(timezone.utc))
    db.add(run); db.commit(); db.refresh(run); return run

def _finish(db,run,status,rows,message):
    run.status=status; run.rows_received=rows; run.message=(message or "")[:2000]
    run.finished_at=datetime.now(timezone.utc); db.commit()

def _upsert(db,code,values):
    city=db.scalar(select(City).where(City.insee_code==code))
    if city is None:
        city=City(insee_code=code,name=values.get("name") or code); db.add(city)
    for k,v in values.items():
        if k!="insee_code" and v is not None and hasattr(city,k): setattr(city,k,v)
    return city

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
        for code,v in rows.items(): _upsert(db,code,v)
        return len(rows),"Données LOVAC millésime 2025 : vacance et stock utilisent le même millésime ; évolution comparée à 2020. Les valeurs secretisées restent manquantes."
    return _run("LOVAC",work)

def sync_terralyse():
    def work(db):
        rows,title=fetch_terralyse()
        for code,v in rows.items(): _upsert(db,code,v)
        return len(rows),f"Ressource automatique : {title}. Mapping à contrôler sur le fichier réel."
    return _run("TERRALYSE",work)

def sync_dvf():
    def work(db):
        frame,title=fetch_dvf(); rows=aggregate_dvf(frame)
        for code,v in rows.items(): _upsert(db,code,v)
        return len(rows),f"DVF agrégé par commune depuis {title}."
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
        for code,values in rows.items(): _upsert(db,code,values)
        return len(rows),f"Population communale INSEE Melodi ({dataset}), revenus/pauvreté du comparateur territorial 2026 et historique des ménages locataires LOG T10 et des résidences principales LOG T2 (2012/2017/2023), avec écart de croissance demande/parc."

    return _run("INSEE",work)

def sync_all():
    return [sync_lovac(),sync_terralyse(),sync_dvf(),sync_insee()]
