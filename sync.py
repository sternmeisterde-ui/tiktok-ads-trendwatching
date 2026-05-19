"""
Run to pull fresh data from TikTok Creative Center.
Usage: python3 sync.py
"""
import asyncio
from fetcher import fetch_all_ads, is_edtech
from db import init_db, upsert_ads, get_stats

SOURCES = [
    {
        "key": "germany",
        "label": "Germany (all industries, 30d)",
        "country_code": "DE",
        "period": 30,
        "max_ads": 300,
    },
    {
        "key": "worldwide",
        "label": "Worldwide (all industries, 30d)",
        "country_code": "",
        "period": 30,
        "max_ads": 200,
    },
]


async def run():
    init_db()

    for cfg in SOURCES:
        print(f"\n{'='*50}")
        print(f"Fetching: {cfg['label']}")
        print(f"{'='*50}")

        ads = await fetch_all_ads(
            country_code=cfg["country_code"],
            period=cfg["period"],
            max_ads=cfg["max_ads"],
        )

        # Tag EdTech ads
        for ad in ads:
            ad["_is_edtech"] = is_edtech(ad)

        edtech_count = sum(1 for a in ads if a["_is_edtech"])
        print(f"\nResult: {len(ads)} total ads | {edtech_count} EdTech")

        if ads:
            n = upsert_ads(ads, source=cfg["key"], country_code=cfg["country_code"], period=cfg["period"])
            print(f"Saved: {n} ads to DB")

    print("\n" + "="*50)
    print("DB Summary:")
    for row in get_stats():
        print(f"  {row['source']}: {row['count']} ads (last update: {row['last_update'][:10]})")


if __name__ == "__main__":
    asyncio.run(run())
