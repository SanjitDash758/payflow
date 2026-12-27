from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, DeclarativeBase 
from app.core.config import settings

# 1. Database engine
engine = create_engine(
  settings.DATABASE_URL,
  pool_pre_ping = True,
)

# 2. Session Factory 
SessionLocal = sessionmaker(
  bind=engine,
  autoflush=False,
  expire_on_commit=False,
)

# 3. Base Class for all database models 

class Base(DeclarativeBase):
  pass 

# 4. Database session dependency 
def get_db():
  db = SessionLocal()

  try:
    yield db
  
  finally:
    db.close()

