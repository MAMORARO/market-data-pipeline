import os
from pathlib import Path

import uuid
from sqlalchemy import text
from sqlalchemy.dialects.postgresql import UUID
from  .base import Base
from decimal import Decimal  
from sqlalchemy import Numeric
from typing import Any 
from dotenv import load_dotenv
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker 
from sqlalchemy import String , Integer,Date,Float
from sqlalchemy.orm import Mapped, mapped_column
from datetime import datetime
from sqlalchemy import ForeignKey
from sqlalchemy.dialects.postgresql import JSONB




load_dotenv(Path(__file__).resolve().parents[3] / ".env", override=True, encoding="utf-8-sig")

DATABASE_URL = os.getenv("DATABASE_URL")

if not DATABASE_URL:
    raise ValueError("DATABASE_URL is not configured")

engine = create_engine(
    DATABASE_URL,
    pool_pre_ping=True,
)

SessionLocal = sessionmaker(
    bind=engine,
    autoflush=False,
)

# I'm going to write tables 



class PipelineRun(Base):
    __tablename__ ="pipeline_runs"


    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True),primary_key=True,server_default=text("uuidv7()"))
    started_at :  Mapped[datetime] =mapped_column(Date , default=datetime.now)
    finished_at : Mapped[datetime] = mapped_column(Date,default=datetime.now,nullable=True)
    status: Mapped[str] =mapped_column(String(20), default="running")
    rows_fetched: Mapped[int] = mapped_column(Integer,default=0)
    rows_inserted:Mapped[int] = mapped_column(Integer, default=0)
    rows_updated :Mapped[int] =mapped_column(Integer , default=0)
    rows_rejected :Mapped[int] =mapped_column(Integer , default=0)
    error : Mapped[str] = mapped_column(String(120))

class RawBar(Base):

    __tablename__ ="raw_bar"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True),primary_key=True,server_default=text("uuidv7()"))
    run_id : Mapped[int] = mapped_column(ForeignKey("pipeline_run.id"))
    symbol : Mapped[str] =mapped_column(String, index =True)
    adjustment : Mapped[str] = mapped_column(String(100))
    feed : Mapped[str] = mapped_column(String(100))
    payload : Mapped[dict[str, Any]] = mapped_column(JSONB)
    source : Mapped[str] =mapped_column(String, default="Alpaca")
    retrieved_at :Mapped[datetime] = mapped_column(Date, default=datetime.now)



class DailyBar(Base):
    __tablename__ ="daily_bar"

    symbol : Mapped[int] = mapped_column(primary_key=True)
    bar_date: Mapped[int] = mapped_column(primary_key=True)
    open : Mapped[float] = mapped_column(Float)
    high :  Mapped[Decimal] = mapped_column(Numeric(18,4))
    low :  Mapped[Decimal] = mapped_column(Numeric(18,4))
    close :  Mapped[Decimal] = mapped_column(Numeric(18,4))
    volume : Mapped[int] =mapped_column(Integer)
    adjustment : Mapped[str] = mapped_column(String )
    run_id : Mapped[int] = mapped_column(ForeignKey(PipelineRun.id))
    loaded_at : Mapped[datetime] = mapped_column(Date,default=datetime.now)



class RejectedRecords(Base):
    __tablename__ ="rejected_records"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True),primary_key=True,server_default=text("uuidv7()"))
    run_id : Mapped[int] = mapped_column(primary_key=True)
    symbol : Mapped[int] = mapped_column(primary_key=True)
    record : Mapped[dict[str,Any]] =mapped_column(JSONB)
    reason : Mapped[str] = mapped_column(String)
    rejected_at : Mapped[datetime] =mapped_column(Date, default=datetime.now)





    
    
    
