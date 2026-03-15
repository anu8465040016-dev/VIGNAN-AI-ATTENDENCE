import sys
import time
from sqlalchemy import create_engine
from sqlalchemy.orm import declarative_base
from sqlalchemy.orm import sessionmaker
from sqlalchemy.exc import OperationalError

from .config import DATABASE_URL

engine = create_engine(
    DATABASE_URL,
    pool_pre_ping=True,
    pool_size=10,
    max_overflow=20
)

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

Base = declarative_base()

def get_db():
    """FastAPI dependency for obtaining a database session."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

def get_db_connection():
    """Legacy helper function in case psycopg2-like connection is expected."""
    return engine.raw_connection()

def check_db_connection():
    """Check if database is accessible"""
    try:
        with engine.connect() as connection:
            return True, "Database connection successful"
    except Exception as e:
        return False, f"Database connection failed: {str(e)}"

def init_db():
    """Initialize database tables if they don't exist"""
    try:
        from . import models  # Ensure models are imported to register with Base
        Base.metadata.create_all(bind=engine)
        
        with engine.begin() as conn:
            from sqlalchemy import text
            res = conn.execute(text("SELECT COUNT(*) FROM departments")).scalar()
            if res == 0:
                print("[DB] Seeding departments...")
                conn.execute(text("""
                    INSERT INTO departments (name, code, specialization) VALUES
                    ('Computer Science and Engineering', 'CSE', 'Core'),
                    ('Electronics and Communication Engineering', 'ECE', NULL),
                    ('Electrical and Electronics Engineering', 'EEE', NULL),
                    ('Mechanical Engineering', 'ME', NULL),
                    ('Civil Engineering', 'CE', NULL),
                    ('Information Technology', 'IT', NULL),
                    ('Artificial Intelligence & Data Science', 'AICD', NULL),
                    ('Computer Science and Engineering', 'CSE', 'Artificial Intelligence'),
                    ('Computer Science and Engineering', 'CSE', 'Data Science'),
                    ('Computer Science and Engineering', 'CSE', 'Cyber Security'),
                    ('Electronics and Computer Engineering', 'ECM', NULL),
                    ('Engineering & Applied Sciences', 'EAS', NULL),
                    ('Master of Business Administration', 'MBA', NULL),
                    ('Master of Computer Applications', 'MCA', NULL),
                    ('M.Tech - Computer Science', 'MTECH', 'Computer Science'),
                    ('M.Tech - Electronics', 'MTECH', 'Electronics'),
                    ('M.Tech - AI & Machine Learning', 'MTECH', 'AI & Machine Learning'),
                    ('M.Tech - Information Technology', 'MTECH', 'Information Technology')
                """))
                departments = conn.execute(text("SELECT id FROM departments")).scalars().all()
                for dep_id in departments:
                    for section_char in ['A', 'B', 'C', 'D', 'E', 'F', 'G']:
                        conn.execute(text("INSERT INTO sections (name, department_id) VALUES (:name, :dep_id)"), 
                                     {"name": section_char, "dep_id": dep_id})
                        
        print("[DB] Database tables initialized successfully")
        return True
    except Exception as e:
        print(f"[DB ERROR] Failed to initialize database: {e}", file=sys.stderr)
        return False