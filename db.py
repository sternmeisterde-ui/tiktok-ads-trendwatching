import os
import json
from datetime import datetime
from dotenv import load_dotenv

load_dotenv()

DATABASE_URL = os.getenv("DATABASE_URL", "")


def get_conn():
    if DATABASE_URL:
        import psycopg2
        import psycopg2.extras
        conn = psycopg2.connect(DATABASE_URL)
        return conn
    else:
        import sqlite3
        conn = sqlite3.connect("trendwatcher.db")
        conn.row_factory = sqlite3.Row
        return conn


def _is_pg():
    return bool(DATABASE_URL)


def _placeholder():
    return "%s" if _is_pg() else "?"


def init_db():
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("""
        CREATE TABLE IF NOT EXISTS ads (
            id TEXT PRIMARY KEY,
            fetched_at TEXT,
            source TEXT,
            country_code TEXT,
            period INTEGER,
            is_edtech INTEGER DEFAULT 0,
            brand_name TEXT,
            ad_title TEXT,
            like_count INTEGER DEFAULT 0,
            comment_count INTEGER DEFAULT 0,
            share_count INTEGER DEFAULT 0,
            ctr REAL DEFAULT 0,
            cost INTEGER DEFAULT 0,
            industry_key TEXT,
            objective_key TEXT,
            video_cover TEXT,
            video_url TEXT,
            duration REAL DEFAULT 0,
            raw_json TEXT
        )
    """)
    conn.commit()
    cur.close()
    conn.close()
    print("DB ready.")


def upsert_ads(ads: list, source: str, country_code: str, period: int) -> int:
    conn = get_conn()
    cur = conn.cursor()
    p = _placeholder()
    inserted = 0

    for ad in ads:
        ad_id = str(ad.get("id", ""))
        if not ad_id:
            continue

        video_info = ad.get("video_info") or {}
        video_url = ""
        for quality in ["720p", "540p", "480p", "360p", "1080p"]:
            if quality in (video_info.get("video_url") or {}):
                video_url = video_info["video_url"][quality]
                break

        values = (
            ad_id,
            datetime.utcnow().isoformat(),
            source,
            country_code,
            period,
            1 if ad.get("_is_edtech") else 0,
            ad.get("brand_name") or "",
            ad.get("ad_title") or "",
            int(ad.get("like") or 0),
            int(ad.get("comment") or 0),
            int(ad.get("share") or 0),
            float(ad.get("ctr") or 0),
            int(ad.get("cost") or 0),
            ad.get("industry_key") or "",
            ad.get("objective_key") or "",
            video_info.get("cover") or "",
            video_url,
            float(video_info.get("duration") or 0),
            json.dumps(ad, ensure_ascii=False),
        )

        if _is_pg():
            cur.execute(f"""
                INSERT INTO ads
                (id, fetched_at, source, country_code, period, is_edtech,
                 brand_name, ad_title, like_count, comment_count, share_count,
                 ctr, cost, industry_key, objective_key,
                 video_cover, video_url, duration, raw_json)
                VALUES ({p},{p},{p},{p},{p},{p},{p},{p},{p},{p},{p},{p},{p},{p},{p},{p},{p},{p},{p})
                ON CONFLICT (id) DO UPDATE SET
                    fetched_at = EXCLUDED.fetched_at,
                    source = EXCLUDED.source,
                    like_count = EXCLUDED.like_count,
                    ctr = EXCLUDED.ctr,
                    raw_json = EXCLUDED.raw_json
            """, values)
        else:
            cur.execute(f"""
                INSERT OR REPLACE INTO ads
                (id, fetched_at, source, country_code, period, is_edtech,
                 brand_name, ad_title, like_count, comment_count, share_count,
                 ctr, cost, industry_key, objective_key,
                 video_cover, video_url, duration, raw_json)
                VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
            """, values)

        inserted += 1

    conn.commit()
    cur.close()
    conn.close()
    return inserted


def _fetchall_as_dicts(cur):
    cols = [d[0] for d in cur.description]
    return [dict(zip(cols, row)) for row in cur.fetchall()]


def get_ads(source: str = None, edtech_only: bool = False, limit: int = 200) -> list:
    conn = get_conn()
    cur = conn.cursor()
    p = _placeholder()
    conditions, params = [], []
    if source:
        conditions.append(f"source = {p}")
        params.append(source)
    if edtech_only:
        conditions.append("is_edtech = 1")
    where = ("WHERE " + " AND ".join(conditions)) if conditions else ""
    params.append(limit)
    cur.execute(f"SELECT * FROM ads {where} ORDER BY like_count DESC LIMIT {p}", params)
    rows = _fetchall_as_dicts(cur)
    cur.close()
    conn.close()
    return rows


def get_stats() -> list:
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("""
        SELECT source, COUNT(*) as count, SUM(is_edtech) as edtech_count, MAX(fetched_at) as last_update
        FROM ads GROUP BY source
    """)
    rows = _fetchall_as_dicts(cur)
    cur.close()
    conn.close()
    return rows


def get_industry_breakdown(source: str = None) -> list:
    conn = get_conn()
    cur = conn.cursor()
    p = _placeholder()
    where = f"WHERE source = {p}" if source else ""
    params = [source] if source else []
    cur.execute(
        f"SELECT industry_key, COUNT(*) as count FROM ads {where} GROUP BY industry_key ORDER BY count DESC LIMIT 20",
        params
    )
    rows = _fetchall_as_dicts(cur)
    cur.close()
    conn.close()
    return rows


def get_objective_breakdown(source: str = None) -> list:
    conn = get_conn()
    cur = conn.cursor()
    p = _placeholder()
    where = f"WHERE source = {p}" if source else ""
    params = [source] if source else []
    cur.execute(
        f"SELECT objective_key, COUNT(*) as count FROM ads {where} GROUP BY objective_key ORDER BY count DESC",
        params
    )
    rows = _fetchall_as_dicts(cur)
    cur.close()
    conn.close()
    return rows
