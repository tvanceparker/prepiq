"""Provision an isolated synthetic demo, or refresh its rolling history.

Run from the repository root: .venv/bin/python scripts/rolling_demo.py provision
Credentials are saved only in the ignored, owner-readable local registry file.
"""

import argparse
import asyncio
from datetime import date
from pathlib import Path
import secrets
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parents[1] / ".env")


async def run(args):
    import app.db.models
    from sqlalchemy import insert
    from app.db.session import Base, AsyncSessionLocal, async_engine
    from app.demo.blueprint import MARKER_KEY, TIMEZONE, VERSION
    from app.demo.registry import REGISTRY, read_registry, write_registry
    from app.demo.seed import seed_demo
    from app.utils.security import get_password_hash

    registry = read_registry()
    try:
        if args.command == "provision":
            if any(item["tier"] == args.tier for item in registry["tenants"]):
                raise ValueError(
                    "This tier is already enrolled. Use refresh to reset its synthetic data."
                )
            token = secrets.token_hex(32)
            username = f"prepiq_demo_{args.tier}_{secrets.token_hex(2)}"
            password = secrets.token_urlsafe(24)
            async with AsyncSessionLocal() as db:
                async with db.begin():
                    restaurant = (
                        await db.execute(
                            insert(Base.metadata.tables["restaurants"]).values(
                                name=f"PrepIQ {args.tier.title()} Demo",
                                email=f"{username}@example.com",
                                phone="(208) 555-0142",
                                address="100 Demo Avenue",
                                city="Twin Falls",
                                state="ID",
                                zip_code="83301",
                                subscription_tier=args.tier,
                                subscription_status="active",
                                forecast_length=30,
                                timezone=TIMEZONE,
                                eod_run_when_closed=False,
                                eod_run_after_close_mins=60,
                                sales_channels=["Dine in", "Takeaway"],
                                pos_mode="none",
                                pos_provider="none",
                                settings={
                                    MARKER_KEY: {
                                        "version": VERSION,
                                        "token": token,
                                        "enabled": True,
                                    }
                                },
                                hours_of_operation=[
                                    {
                                        "day": day,
                                        "open_time": "10:00",
                                        "close_time": "22:00",
                                        "is_closed": False,
                                    }
                                    for day in [
                                        "Monday",
                                        "Tuesday",
                                        "Wednesday",
                                        "Thursday",
                                        "Friday",
                                        "Saturday",
                                        "Sunday",
                                    ]
                                ],
                            )
                        )
                    ).inserted_primary_key[0]
                    role = (
                        await db.execute(
                            insert(Base.metadata.tables["roles"]).values(
                                restaurant_id=restaurant,
                                name="Admin",
                                description="Synthetic demo administrator",
                            )
                        )
                    ).inserted_primary_key[0]
                    await db.execute(
                        insert(Base.metadata.tables["employees"]).values(
                            restaurant_id=restaurant,
                            role_id=role,
                            name="Demo Operator",
                            username=username,
                            email=f"{username}@example.com",
                            phone="(208) 555-0142",
                            password_hash=get_password_hash(password),
                            login_code=secrets.randbelow(900000) + 100000,
                            is_active=True,
                            preferences={"theme": "dark", "auto_logout_minutes": 30},
                        )
                    )
                    await seed_demo(db, restaurant, token, today=args.date)
                registry["tenants"].append(
                    {
                        "restaurant_id": restaurant,
                        "tier": args.tier,
                        "token": token,
                        "username": username,
                        "password": password,
                    }
                )
                write_registry(registry)
                print(
                    f"Created rolling {args.tier} demo restaurant {restaurant}. Login saved in {REGISTRY}."
                )
        else:
            for item in registry["tenants"]:
                async with AsyncSessionLocal() as db:
                    async with db.begin():
                        changed = await seed_demo(
                            db,
                            item["restaurant_id"],
                            item["token"],
                            today=args.date,
                            force=args.force,
                        )
                    print(
                        f"Demo restaurant {item['restaurant_id']}: {'refreshed' if changed else 'already current'}"
                    )
    finally:
        await async_engine.dispose()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["provision", "refresh"])
    parser.add_argument("--tier", choices=["basic", "full"], default="full")
    parser.add_argument(
        "--date",
        type=date.fromisoformat,
        help="Fixture anchor for validation; automatic refresh uses the current local date",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Reset registered synthetic tenants even if already current",
    )
    asyncio.run(run(parser.parse_args()))
