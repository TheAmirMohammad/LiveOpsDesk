from sqlalchemy import (
    JSON,
    Boolean,
    Column,
    Date,
    DateTime,
    Integer,
    MetaData,
    String,
    Table,
    Text,
    create_engine,
)
from sqlalchemy.engine import Engine
from sqlalchemy.pool import StaticPool

md = MetaData()

documents = Table(
    "documents",
    md,
    Column("doc_id", String(80), primary_key=True),
    Column("topic", String(80), nullable=False, index=True),
    Column("kind", String(30), nullable=False),
    Column("valid_from", Date, nullable=False),
    Column("valid_to", Date),  # NULL = open ended
    Column("facts", JSON, nullable=False),
)

# Validity range and language are denormalised onto every chunk (spec requirement).
chunks = Table(
    "chunks",
    md,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("doc_id", String(80), nullable=False, index=True),
    Column("topic", String(80), nullable=False),
    Column("kind", String(30), nullable=False),
    Column("lang", String(2), nullable=False, index=True),
    Column("seq", Integer, nullable=False),
    Column("title", Text, nullable=False),
    Column("text", Text, nullable=False),
    Column("keywords", JSON, nullable=False),
    Column("valid_from", Date, nullable=False),
    Column("valid_to", Date),
    Column("embedding", JSON, nullable=False),
)

answers = Table(
    "answers",
    md,
    Column("answer_id", String(32), primary_key=True),
    Column("ts", DateTime, nullable=False),
    Column("lang", String(2), nullable=False),
    Column("topic", String(80)),
    Column("status", String(20), nullable=False),
    Column("escalate", Boolean, nullable=False),
    Column("reason", String(40)),
    Column("question_redacted", Text, nullable=False),
    Column("player_hash", String(16)),
)

feedback = Table(
    "feedback",
    md,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("answer_id", String(32), nullable=False, index=True),
    Column("verdict", String(10), nullable=False),
    Column("note", Text),
    Column("ts", DateTime, nullable=False),
)

# Synthetic store. email / card_last4 exist on purpose: the lookup tool must never read them.
players = Table(
    "players",
    md,
    Column("player_id", String(20), primary_key=True),
    Column("platform", String(20), nullable=False),
    Column("region", String(10), nullable=False),
    Column("email", String(120), nullable=False),
    Column("card_last4", String(4)),
)

purchases = Table(
    "purchases",
    md,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("player_id", String(20), nullable=False, index=True),
    Column("item_name", String(80), nullable=False),
    Column("purchased_on", Date, nullable=False),
    Column("delivery_status", String(20), nullable=False),
    Column("order_ref", String(20), nullable=False),
)


def make_engine(url: str) -> Engine:
    if url.startswith("sqlite") and ":memory:" in url:
        return create_engine(url, poolclass=StaticPool, connect_args={"check_same_thread": False})
    if url.startswith("sqlite"):
        return create_engine(url, connect_args={"check_same_thread": False})
    return create_engine(url, pool_pre_ping=True)


def init_db(engine: Engine) -> None:
    md.create_all(engine)
