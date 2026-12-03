import os
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import sessionmaker, DeclarativeBase

DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./immopulse.db")
connect_args = {"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {}
engine = create_engine(DATABASE_URL, connect_args=connect_args, future=True)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)

class Base(DeclarativeBase):
    pass

def ensure_schema():
    Base.metadata.create_all(bind=engine)
    if not DATABASE_URL.startswith("sqlite"):
        return
    inspector = inspect(engine)
    existing = {c["name"] for c in inspector.get_columns("cities")}
    for column in Base.metadata.tables["cities"].columns:
        if column.name not in existing:
            sql_type = column.type.compile(dialect=engine.dialect)
            with engine.begin() as conn:
                conn.execute(text(f'ALTER TABLE cities ADD COLUMN "{column.name}" {sql_type}'))
    existing_runs = {c["name"] for c in inspect(engine).get_columns("source_runs")}
    for column in Base.metadata.tables["source_runs"].columns:
        if column.name not in existing_runs:
            sql_type = column.type.compile(dialect=engine.dialect)
            with engine.begin() as conn:
                conn.execute(text(f'ALTER TABLE source_runs ADD COLUMN "{column.name}" {sql_type}'))

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
