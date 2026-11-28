import os, json
import datetime as dt
from sqlalchemy import create_engine, inspect, text, Column, Integer, String, JSON, ForeignKey, DateTime
from sqlalchemy.orm import declarative_base, sessionmaker, relationship

URL = os.getenv("DATABASE_URL", "sqlite:///./peejay.db")  # PostgreSQL URL when deployed
engine = create_engine(URL, json_serializer=lambda o: json.dumps(o, ensure_ascii=False),  # keeps Malayalam searchable
                       connect_args={"check_same_thread": False} if URL.startswith("sqlite") else {})
SessionLocal = sessionmaker(bind=engine, autoflush=False)
Base = declarative_base()


def now():
    return dt.datetime.now(dt.timezone.utc).replace(tzinfo=None)


class Client(Base):
    __tablename__ = "clients"
    id = Column(Integer, primary_key=True)
    name = Column(String, nullable=False, index=True)   # only mandatory field
    extra = Column(JSON, default=dict)                  # date, size, any custom fields
    created_at = Column(DateTime, default=now)
    deleted_at = Column(DateTime, nullable=True, index=True)  # set = in the recycle bin
    products = relationship("Product", cascade="all, delete-orphan")


class Product(Base):
    __tablename__ = "products"
    id = Column(Integer, primary_key=True)
    client_id = Column(Integer, ForeignKey("clients.id"), nullable=False, index=True)
    name = Column(String, nullable=False, index=True)
    template = Column(String, default="coil")           # "coil" or "simple"
    extra = Column(JSON, default=dict)                  # spec lines, date, etc.
    source = Column(String, default="app")              # "app" or "imported"
    original_file = Column(String, nullable=True)       # kept for the old-data import
    created_at = Column(DateTime, default=now)
    deleted_at = Column(DateTime, nullable=True, index=True)  # set = in the recycle bin
    versions = relationship("Version", cascade="all, delete-orphan", order_by="Version.id")


class Version(Base):
    __tablename__ = "versions"
    id = Column(Integer, primary_key=True)
    product_id = Column(Integer, ForeignKey("products.id"), nullable=False, index=True)
    label = Column(String, default="")                  # e.g. "new rate Oct 2026"
    data = Column(JSON, default=dict)                   # all tables of this sheet
    created_at = Column(DateTime, default=now)


class Attribute(Base):
    """A saved product attribute (colour, grade...) offered in the dropdown on every product."""
    __tablename__ = "attributes"
    id = Column(Integer, primary_key=True)
    name = Column(String, nullable=False, index=True)
    scope = Column(String, nullable=False, default="product", server_default="product")  # "product" or "client"
    created_at = Column(DateTime, default=now)


def _migrate(eng):
    """Databases made by an older version get the newer columns; their data is kept."""
    insp = inspect(eng)
    wanted = [("clients", "deleted_at", "TIMESTAMP"), ("products", "deleted_at", "TIMESTAMP"),
              ("attributes", "scope", "VARCHAR NOT NULL DEFAULT 'product'")]
    with eng.begin() as con:
        for table, col, ddl in wanted:
            if table in insp.get_table_names() and col not in [c["name"] for c in insp.get_columns(table)]:
                con.execute(text(f"ALTER TABLE {table} ADD COLUMN {col} {ddl}"))


Base.metadata.create_all(engine)
_migrate(engine)
