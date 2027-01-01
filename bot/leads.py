"""Saves qualified leads for the sales team.

SQLite is used by default. DATABASE_URL can point to another database, such as PostgreSQL.
"""

import logging
import os
from datetime import datetime, timezone
from functools import lru_cache

from sqlalchemy import (
    Column, DateTime, Engine, Integer, MetaData, String, Table, create_engine, insert, select, update,
)
from sqlalchemy.exc import SQLAlchemyError

from bot import config

logger = logging.getLogger(__name__)

metadata = MetaData()
leads_table = Table(
    "leads",
    metadata,
    Column("id", Integer, primary_key=True),
    Column("name", String(60)),
    Column("journey", String(20), nullable=False),  # new_build, resale, specific_property, seller
    Column("property", String(200)),
    Column("budget", Integer),
    Column("postcode", String(8)),
    Column("phone", String(20), nullable=False),
    Column("email", String(254), nullable=False),
    Column("created_at", DateTime, nullable=False),
)


class LeadNotSaved(Exception):
    """The database could not be reached or refused the lead."""


@lru_cache
def get_engine() -> Engine:
    """Connect to the database, creating the leads table the first time."""
    default = f"sqlite:///{(config.PROJECT_DIR / 'leads.db').as_posix()}"
    engine = create_engine(os.getenv("DATABASE_URL") or default)
    metadata.create_all(engine)
    return engine


def save_lead(lead: dict, lead_id: int | None = None) -> int:
    """Save a new lead, or update one if lead_id is given. Returns the lead's id."""
    try:
        with get_engine().begin() as connection:
            if lead_id is not None:
                connection.execute(
                    update(leads_table).where(leads_table.c.id == lead_id).values(**lead)
                )
                return lead_id
            created_at = datetime.now(timezone.utc).replace(tzinfo=None)
            result = connection.execute(insert(leads_table).values(**lead, created_at=created_at))
            return result.inserted_primary_key[0]
    except SQLAlchemyError as error:
        # Only the type is logged, as the full error contains the visitor's details.
        logger.error("Lead not saved: %s", type(error).__name__)
        raise LeadNotSaved from None


def get_leads() -> list[dict]:
    with get_engine().connect() as connection:
        rows = connection.execute(select(leads_table).order_by(leads_table.c.id))
        return [dict(row) for row in rows.mappings()]
