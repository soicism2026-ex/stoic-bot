"""Gumroad sales for the HQ's Channel tab (owner 2026-12-07, Go on the idea card
"Journal and wallpaper sales in the HQ").

Pulls the last 35 days of sales and the lifetime product totals from the Gumroad
API v2 and saves ONLY aggregates to data/sales.json. The repository is public:
no buyer emails, names, purchase/order ids, IPs, addresses, license keys or
referrer URLs are ever read into the saved file. The one referrer-derived number
is `shortCta.count`, the sales whose referrer or URL contains "short-cta" (the
journal pitch's tracking link).

Shape of data/sales.json:
  {"updated": "2026-12-07T19:00:00Z",
   "currency": "usd",
   "products": {"<product name>": {
        "lifetime": {"count": 12, "gross_cents": 7188},
        "days": {"2026-12-06": {"count": 2, "gross_cents": 1198}}}},
   "shortCta": {"count": 3},        # sales in the window whose referrer/URL has "short-cta"
   "totals": {"last7": {"count", "gross_cents"}, "last30": {...}, "lifetime": {...}}}
`days` only lists days with sales; refunded and chargebacked sales are left out.
Days older than the 35-day window are kept from the previous file (never re-read).

No GUMROAD_ACCESS_TOKEN: one line, exit 0, file untouched. Any API error: one
line, exit 0, last good file kept. A sales outage must never fail a workflow.
The token is never printed.
"""
import datetime as dt
import json
import os
import sys
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "data" / "sales.json"
API = "https://api.gumroad.com/v2"
WINDOW_DAYS = 35
MAX_PAGES = 50
CTA_MARK = "short-cta"


class GumroadError(Exception):
    pass


def _get(path: str, token: str, params: dict | None = None) -> dict:
    p = dict(params or {})
    p["access_token"] = token
    try:
        r = requests.get(f"{API}{path}", params=p, timeout=30)
        data = r.json()
    except (requests.RequestException, ValueError) as e:
        raise GumroadError(type(e).__name__) from None   # never echo the URL (it carries the token)
    if r.status_code != 200 or not data.get("success", False):
        raise GumroadError(f"HTTP {r.status_code}")
    return data


def fetch_products(token: str) -> list[dict]:
    return _get("/products", token).get("products") or []


def fetch_sales(token: str, after: str) -> list[dict]:
    sales, key = [], None
    for _ in range(MAX_PAGES):
        params = {"after": after}
        if key:
            params["page_key"] = key
        data = _get("/sales", token, params)
        sales += data.get("sales") or []
        key = data.get("next_page_key")
        if not key:
            return sales
    raise GumroadError("too many pages")


def _sum(rows) -> dict:
    rows = list(rows)
    return {"count": sum(r["count"] for r in rows), "gross_cents": sum(r["gross_cents"] for r in rows)}


def totals(products: dict, today: dt.date) -> dict:
    def window(n):
        lo = (today - dt.timedelta(days=n - 1)).isoformat()
        return _sum(v for p in products.values() for d, v in p["days"].items() if d >= lo)
    return {"last7": window(7), "last30": window(30), "lifetime": _sum(p["lifetime"] for p in products.values())}


def aggregate(products_raw: list[dict], sales_raw: list[dict], previous: dict | None,
              now: dt.datetime) -> dict:
    today = now.date()
    start = (today - dt.timedelta(days=WINDOW_DAYS)).isoformat()
    products: dict = {}
    currency = None
    for p in products_raw:
        name = str(p.get("name") or "").strip()
        if not name:
            continue
        currency = currency or str(p.get("currency") or "").lower() or None
        old = ((previous or {}).get("products") or {}).get(name, {}).get("days", {})
        products[name] = {
            "lifetime": {"count": int(p.get("sales_count") or 0), "gross_cents": int(p.get("sales_usd_cents") or 0)},
            "days": {d: v for d, v in old.items() if d < start},      # keep the history we already hold
        }
    cta = 0
    fresh: dict = {}
    for s in sales_raw:
        if s.get("refunded") or s.get("chargebacked") or s.get("disputed"):
            continue
        name = str(s.get("product_name") or "").strip()
        day = str(s.get("created_at") or "")[:10]
        if name not in products or day < start:
            continue
        try:
            cents = int(s.get("price") or 0)
        except (TypeError, ValueError):
            cents = 0
        cell = fresh.setdefault((name, day), {"count": 0, "gross_cents": 0})
        cell["count"] += 1
        cell["gross_cents"] += cents
        if CTA_MARK in f"{s.get('referrer') or ''} {s.get('url') or ''}".lower():
            cta += 1
    for (name, day), v in fresh.items():
        products[name]["days"][day] = v
    for p in products.values():
        p["days"] = dict(sorted(p["days"].items()))
    return {
        "updated": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "currency": currency or (previous or {}).get("currency") or "usd",
        "products": products,
        "shortCta": {"count": cta},
        "totals": totals(products, today),
    }


def main() -> int:
    token = os.environ.get("GUMROAD_ACCESS_TOKEN", "").strip()
    if not token:
        print("no Gumroad token yet")
        return 0
    now = dt.datetime.now(dt.timezone.utc)
    try:
        products = fetch_products(token)
        sales = fetch_sales(token, (now.date() - dt.timedelta(days=WINDOW_DAYS)).isoformat())
    except GumroadError as e:
        print(f"Gumroad unavailable ({e}); keeping the last sales file")
        return 0
    try:
        previous = json.loads(OUT.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        previous = None
    result = aggregate(products, sales, previous, now)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(f"sales: {result['totals']['last7']['count']} in 7 days, {result['totals']['lifetime']['count']} lifetime")
    return 0


if __name__ == "__main__":
    sys.exit(main())
