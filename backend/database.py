import logging
from sqlalchemy import create_engine
from sqlalchemy.orm import declarative_base, sessionmaker
from backend.config import settings

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("AI-CRM-Database")

Base = declarative_base()
SessionLocal = None
engine = None

db_url = settings.DATABASE_URL
logger.info(f"Attempting connection to database: {db_url}")

try:
    # Try connecting to PostgreSQL
    # PostgreSQL link checks with a 3-second timeout to fail fast and fall back gracefully
    engine = create_engine(db_url, connect_args={"connect_timeout": 3} if "postgresql" in db_url else {})
    # Verify connection
    with engine.connect() as conn:
        logger.info("Successfully connected to PostgreSQL database.")
except Exception as e:
    logger.warning(f"Failed to connect to PostgreSQL at {db_url} due to: {e}")
    if settings.FALLBACK_TO_SQLITE:
        sqlite_url = "sqlite:///./crm.db"
        logger.warning(f"Falling back to local SQLite database: {sqlite_url}")
        # SQLite needs check_same_thread=False
        engine = create_engine(sqlite_url, connect_args={"check_same_thread": False})
    else:
        raise e

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
