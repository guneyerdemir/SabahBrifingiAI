from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import declarative_base, sessionmaker
from backend.app.core.config import settings

# SQLite için thread güvenliği ve foreign_keys desteği
engine = create_engine(
    settings.DATABASE_URL,
    connect_args={"check_same_thread": False} if "sqlite" in settings.DATABASE_URL else {},
    echo=False
)

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

Base = declarative_base()


def ensure_branch_metadata_columns(bind_engine=None) -> None:
    """
    Geriye dönük uyumlu şube metadata göçü (mevcut müşteri verilerini korur):
    `branches` tablosunda `sort_order`, `address`, `manager_name`, `manager_phone`
    sütunları eksikse güvenli şekilde ekler.
    """
    target = bind_engine or engine
    try:
        insp = inspect(target)
        if "branches" not in insp.get_table_names():
            return
        existing_cols = {c["name"] for c in insp.get_columns("branches")}
        additions = [
            ("sort_order", "INTEGER NOT NULL DEFAULT 1"),
            ("address", "VARCHAR(300)"),
            ("manager_name", "VARCHAR(150)"),
            ("manager_phone", "VARCHAR(50)"),
        ]
        missing = [(col, ddl) for col, ddl in additions if col not in existing_cols]
        if not missing:
            return
        with target.begin() as conn:
            for col, ddl in missing:
                conn.execute(text(f"ALTER TABLE branches ADD COLUMN {col} {ddl}"))
    except Exception:
        # Mevcut veritabanı üzerinde başarısız olursa uygulamayı çökertme
        pass


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
