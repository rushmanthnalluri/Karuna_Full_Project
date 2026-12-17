import os
from sqlalchemy import create_engine
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker
from pymongo import MongoClient

# 📍 Helper: Load .env file manually from Spring Boot directory
def load_springboot_env():
    # Target path: c:\Karuna\Karuna_Full_Project\backend\springboot\.env
    base_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    env_path = os.path.join(base_dir, "backend", "springboot", ".env")
    
    if os.path.exists(env_path):
        print(f"📖 Loading environment from: {env_path}")
        with open(env_path, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line and not line.startswith("#") and "=" in line:
                    key, val = line.split("=", 1)
                    key = key.strip()
                    val = val.strip().strip('"').strip("'")
                    # Only set if not already present in environment
                    if key not in os.environ:
                        os.environ[key] = val
    else:
        print(f"⚠️ Environment file not found at: {env_path}")

# Load environment at module import time
load_springboot_env()

# Retrieve variables (with local fallback if needed)
POSTGRES_URL = os.environ["POSTGRES_URL"]
MONGODB_URI = os.environ["MONGODB_URI"]
JWT_SECRET = os.environ["KARUNA_JWT_SECRET"]
if len(JWT_SECRET.strip()) < 32:
    raise ValueError("KARUNA_JWT_SECRET must contain at least 32 characters")

# Convert JDBC url to standard SQLAlchemy URL (injecting username and password)
db_user = os.environ["POSTGRES_USERNAME"]
db_pass = os.environ["POSTGRES_PASSWORD"]
host_and_db = POSTGRES_URL.replace("jdbc:postgresql://", "")
sqlalchemy_db_url = f"postgresql://{db_user}:{db_pass}@{host_and_db}"

# Setup SQLAlchemy ORM engine
engine = create_engine(
    sqlalchemy_db_url,
    pool_pre_ping=True,
    pool_recycle=3600
)

# Run schema creation
from sqlalchemy import text
try:
    with engine.connect() as conn:
        conn.execute(text("CREATE SCHEMA IF NOT EXISTS karuna;"))
        conn.commit()
    print("🎨 Database schema 'karuna' verified/created successfully!")
except Exception:
    print("Database initialization failed. Check local settings and connectivity.")

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()

# Setup MongoDB NoSQL client
try:
    mongo_client = MongoClient(MONGODB_URI, serverSelectionTimeoutMS=5000)
    # Check connection
    mongo_client.server_info()
    mongo_db = mongo_client["karuna"]
    print("🍃 Connected to MongoDB Atlas successfully!")
except Exception:
    print("Database initialization failed. Check local settings and connectivity.")
    mongo_db = None

# DB Dependency injection helper
def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
