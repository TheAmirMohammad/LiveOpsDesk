"""Read-only account lookup tool with a field-level allowlist.

The synthetic `players` table also holds email and card_last4 so the allowlist is testable: the
tool builds its SELECT from ALLOWED_* only, so those columns can never reach a prompt or a log.
"""

import random
from datetime import date, timedelta

from sqlalchemy import insert, select
from sqlalchemy.engine import Engine

from liveops.db import players, purchases

ALLOWED_PLAYER_FIELDS = ("platform", "region")
ALLOWED_PURCHASE_FIELDS = ("order_ref", "item_name", "purchased_on", "delivery_status")


def lookup(engine: Engine, player_id: str) -> dict | None:
    with engine.connect() as c:
        p = (
            c.execute(
                select(*[players.c[f] for f in ALLOWED_PLAYER_FIELDS]).where(
                    players.c.player_id == player_id
                )
            )
            .mappings()
            .first()
        )
        if p is None:
            return None
        rows = (
            c.execute(
                select(*[purchases.c[f] for f in ALLOWED_PURCHASE_FIELDS])
                .where(purchases.c.player_id == player_id)
                .order_by(purchases.c.purchased_on.desc())
                .limit(5)
            )
            .mappings()
            .all()
        )
    return {**p, "purchases": [dict(r) for r in rows]}


def seed_synthetic(engine: Engine, n: int = 25, seed: int = 7) -> None:
    """Deterministic fake players. Idempotent: does nothing if players already exist."""
    with engine.begin() as c:
        if c.execute(select(players.c.player_id).limit(1)).first():
            return
        rng = random.Random(seed)
        items = [
            "Ember Pack",
            "Frostwing Skin",
            "Dragon Forge Pass",
            "Ranger Outfit",
            "Battle Pass",
        ]
        base = date(2026, 11, 1)
        for i in range(1, n + 1):
            pid = f"P-{1000 + i}"
            c.execute(
                insert(players).values(
                    player_id=pid,
                    platform=rng.choice(["pc", "playstation", "xbox"]),
                    region=rng.choice(["EU", "NA", "APAC"]),
                    email=f"synthetic{i}@example.invalid",
                    card_last4=f"{rng.randint(0, 9999):04d}",
                )
            )
            for j in range(rng.randint(1, 3)):
                c.execute(
                    insert(purchases).values(
                        player_id=pid,
                        item_name=rng.choice(items),
                        purchased_on=base + timedelta(days=rng.randint(0, 16)),
                        delivery_status=rng.choice(["delivered", "delivered", "pending", "failed"]),
                        order_ref=f"ORD-{i:03d}{j}",
                    )
                )
