from sqlalchemy import String, Float, Integer, DateTime, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column
from datetime import datetime, timezone
from .db import Base

def utcnow():
    return datetime.now(timezone.utc)

class City(Base):
    __tablename__ = "cities"
    __table_args__ = (UniqueConstraint("insee_code", name="uq_city_insee"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    insee_code: Mapped[str] = mapped_column(String(10), index=True)
    name: Mapped[str] = mapped_column(String(160), index=True)
    department: Mapped[str | None] = mapped_column(String(3), nullable=True)
    region: Mapped[str | None] = mapped_column(String(80), nullable=True)
    rent_monthly_m2: Mapped[float | None] = mapped_column(Float, nullable=True)
    price_m2: Mapped[float | None] = mapped_column(Float, nullable=True)
    gross_yield: Mapped[float | None] = mapped_column(Float, nullable=True)
    price_vs_department: Mapped[float | None] = mapped_column(Float, nullable=True)
    rent_estimate_confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    private_vacant: Mapped[int | None] = mapped_column(Integer, nullable=True)
    private_vacant_over_2y: Mapped[int | None] = mapped_column(Integer, nullable=True)
    private_stock: Mapped[int | None] = mapped_column(Integer, nullable=True)
    vacancy_rate: Mapped[float | None] = mapped_column(Float, nullable=True)
    long_term_vacancy_rate: Mapped[float | None] = mapped_column(Float, nullable=True)
    rental_listings_per_1000: Mapped[float | None] = mapped_column(Float, nullable=True)
    median_listing_days: Mapped[float | None] = mapped_column(Float, nullable=True)
    dvf_median_price_m2: Mapped[float | None] = mapped_column(Float, nullable=True)
    dvf_sales_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    population: Mapped[int | None] = mapped_column(Integer, nullable=True)
    population_year: Mapped[str | None] = mapped_column(String(12), nullable=True)
    population_growth_5y: Mapped[float | None] = mapped_column(Float, nullable=True)
    population_growth_10y: Mapped[float | None] = mapped_column(Float, nullable=True)
    household_growth: Mapped[float | None] = mapped_column(Float, nullable=True)
    tenant_household_share: Mapped[float | None] = mapped_column(Float, nullable=True)
    tenant_household_growth: Mapped[float | None] = mapped_column(Float, nullable=True)
    demand_supply_pressure: Mapped[float | None] = mapped_column(Float, nullable=True)
    unemployment_rate: Mapped[float | None] = mapped_column(Float, nullable=True)
    poverty_rate: Mapped[float | None] = mapped_column(Float, nullable=True)
    median_income: Mapped[float | None] = mapped_column(Float, nullable=True)
    employment_growth: Mapped[float | None] = mapped_column(Float, nullable=True)
    healthcare_per_1000: Mapped[float | None] = mapped_column(Float, nullable=True)
    transport_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    education_per_1000: Mapped[float | None] = mapped_column(Float, nullable=True)
    shops_per_1000: Mapped[float | None] = mapped_column(Float, nullable=True)
    employment_catchment: Mapped[float | None] = mapped_column(Float, nullable=True)
    score: Mapped[float | None] = mapped_column(Float, nullable=True)
    score_status: Mapped[str] = mapped_column(String(24), default="insuffisant")
    coverage: Mapped[float] = mapped_column(Float, default=0)
    data_quality: Mapped[str] = mapped_column(String(12), default="D")
    last_updated: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

class SourceRun(Base):
    __tablename__ = "source_runs"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    source: Mapped[str] = mapped_column(String(40), index=True)
    status: Mapped[str] = mapped_column(String(24))
    rows_received: Mapped[int] = mapped_column(Integer, default=0)
    message: Mapped[str | None] = mapped_column(Text, nullable=True)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
