"""
TikTok Creative Center fetcher.
Uses Playwright to intercept browser requests and redirect them to different pages,
bypassing TikTok's request signing (user-sign is tied to timestamp, not page number).
"""
import os
import asyncio
from urllib.parse import urlparse, parse_qs, urlencode, urlunparse
from playwright.async_api import async_playwright
from dotenv import load_dotenv

load_dotenv()

COOKIES_RAW = os.getenv("TIKTOK_COOKIES", "")
CREATIVE_CENTER_URL = "https://ads.tiktok.com/business/creativecenter/inspiration/topads/pc/en"

# Each browser page load triggers ~2 top_ads API calls (both page=1).
# We redirect them to our desired pages sequentially.
CALLS_PER_LOAD = 2

# Education label prefix covers Education parent + all sub-industries
EDTECH_LABEL_PREFIX = "label_10"


def parse_cookies(cookie_str: str) -> list:
    cookies = []
    for part in cookie_str.split(";"):
        part = part.strip()
        if "=" in part:
            name, value = part.split("=", 1)
            cookies.append({
                "name": name.strip(),
                "value": value.strip(),
                "domain": ".tiktok.com",
                "path": "/",
            })
    return cookies


def is_edtech(ad: dict) -> bool:
    return (ad.get("industry_key") or "").startswith(EDTECH_LABEL_PREFIX)


async def fetch_all_ads(
    country_code: str = "",
    period: int = 30,
    max_ads: int = 200,
) -> list:
    """
    Fetch top ads from TikTok Creative Center.
    country_code: "" = worldwide (no filter), "DE" = Germany, etc.
    max_ads: stop after collecting this many unique ads.
    """
    all_ads = []
    seen_ids: set = set()
    total_available: int = 0
    page_counter = {"n": 0}

    nav_region = country_code if country_code else "WORLDWIDE"
    nav_url = f"{CREATIVE_CENTER_URL}?period={period}&region={nav_region}"

    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        context = await browser.new_context(
            user_agent="Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
        )
        if COOKIES_RAW:
            await context.add_cookies(parse_cookies(COOKIES_RAW))

        async def handle_route(route):
            if "top_ads/v2/list" in route.request.url:
                parsed = urlparse(route.request.url)
                params = parse_qs(parsed.query, keep_blank_values=True)

                # Control country_code
                if country_code:
                    params["country_code"] = [country_code]
                else:
                    params.pop("country_code", None)

                # Redirect to next desired page
                page_counter["n"] += 1
                target_page = page_counter["n"]
                params["page"] = [str(target_page)]

                new_query = urlencode({k: v[0] for k, v in params.items()})
                new_url = urlunparse(parsed._replace(query=new_query))
                await route.continue_(url=new_url)
            else:
                await route.continue_()

        async def on_resp(r):
            nonlocal total_available
            if "top_ads/v2/list" in r.url:
                try:
                    body = await r.json()
                    if body.get("code") != 0:
                        return
                    data = body.get("data", {})
                    pag = data.get("pagination", {})
                    if pag.get("total_count"):
                        total_available = pag["total_count"]
                    for ad in data.get("materials", []):
                        ad_id = str(ad.get("id", ""))
                        if ad_id and ad_id not in seen_ids:
                            seen_ids.add(ad_id)
                            all_ads.append(ad)
                except Exception:
                    pass

        await context.route("**/*", handle_route)

        # Load Creative Center page repeatedly — each load triggers CALLS_PER_LOAD API calls
        # which we redirect to sequential pages
        page = await context.new_page()
        page.on("response", on_resp)

        while True:
            prev_count = len(all_ads)
            await page.goto(nav_url, wait_until="networkidle", timeout=30000)
            await page.wait_for_timeout(1000)

            new_count = len(all_ads)
            pages_fetched = page_counter["n"]
            print(f"  Fetched through page {pages_fetched}: {new_count} unique ads (total available: {total_available})")

            # Stop conditions
            if new_count == prev_count:
                print("  No new ads — stopping")
                break
            if new_count >= max_ads:
                print(f"  Reached max_ads limit ({max_ads})")
                break
            if total_available and new_count >= total_available:
                print("  All available ads fetched")
                break

        await browser.close()

    return all_ads


if __name__ == "__main__":
    async def main():
        print("=== Germany, 30d (up to 100 ads) ===")
        germany = await fetch_all_ads(country_code="DE", period=30, max_ads=100)
        edtech_de = [a for a in germany if is_edtech(a)]
        print(f"Total: {len(germany)} | EdTech: {len(edtech_de)}")
        if edtech_de:
            a = edtech_de[0]
            print(f"  EdTech sample: '{a.get('ad_title','')[:70]}'")
            print(f"  industry: {a.get('industry_key')} | likes: {a.get('like')} | ctr: {a.get('ctr')}")

        from collections import Counter
        top_industries = Counter(a.get("industry_key", "") for a in germany).most_common(5)
        print("\nTop industries in Germany results:")
        for k, v in top_industries:
            print(f"  {k}: {v}")

        print("\n=== Worldwide, 30d (up to 60 ads) ===")
        worldwide = await fetch_all_ads(country_code="", period=30, max_ads=60)
        edtech_w = [a for a in worldwide if is_edtech(a)]
        print(f"Total: {len(worldwide)} | EdTech: {len(edtech_w)}")

    asyncio.run(main())
