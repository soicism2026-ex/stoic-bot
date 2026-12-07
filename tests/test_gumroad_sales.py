"""Gumroad sales: aggregation, no-PII, quiet no-ops, HQ snapshot, workflow wiring."""
import datetime as dt
import json
import sys
from pathlib import Path

import pytest
import requests

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import gumroad_sales as gs  # noqa: E402
import hq_snapshot as hq  # noqa: E402

UTC = dt.timezone.utc
NOW = dt.datetime(2026, 12, 7, 19, 0, tzinfo=UTC)
TOKEN = "fake-token-123"

PRODUCTS = {"success": True, "products": [
    {"id": "abc", "name": "The Stoic Reset", "currency": "usd", "sales_count": 10, "sales_usd_cents": 5990},
    {"id": "def", "name": "Marcus Wallpapers", "currency": "usd", "sales_count": 2, "sales_usd_cents": 600},
]}


def sale(day, product="The Stoic Reset", price=599, **kw):
    return {"id": "PURCHASE-ID-1", "email": "buyer@example.com", "full_name": "Jane Buyer",
            "ip_country": "CA", "license_key": "AAAA-BBBB", "order_id": 99, "product_name": product,
            "price": price, "created_at": f"{day}T10:00:00Z", "referrer": "direct", **kw}


PAGE1 = {"success": True, "next_page_key": "k2", "sales": [
    sale("2026-12-06"), sale("2026-12-06", referrer="https://youtube.com/short-cta?x=1"),
    sale("2026-12-01", "Marcus Wallpapers", 300)]}
PAGE2 = {"success": True, "sales": [
    sale("2026-11-20"), sale("2026-12-05", refunded=True), sale("2026-12-07", url="https://a.co/l/cslosv?src=short-cta")]}


class Resp:
    def __init__(self, data, status=200):
        self.data, self.status_code = data, status

    def json(self):
        return self.data


def fake_get(calls):
    def _get(url, params=None, timeout=None):
        calls.append((url, dict(params or {})))
        if url.endswith("/products"):
            return Resp(PRODUCTS)
        return Resp(PAGE2 if (params or {}).get("page_key") == "k2" else PAGE1)
    return _get


def test_aggregation_and_pagination(monkeypatch):
    calls = []
    monkeypatch.setattr(gs.requests, "get", fake_get(calls))
    sales = gs.fetch_sales(TOKEN, "2026-11-02")
    assert len(sales) == 6 and sum(1 for u, _ in calls if u.endswith("/sales")) == 2
    assert calls[1][1]["page_key"] == "k2" and all(p["access_token"] == TOKEN for _, p in calls)
    out = gs.aggregate(PRODUCTS["products"], sales, None, NOW)
    j = out["products"]["The Stoic Reset"]
    assert j["lifetime"] == {"count": 10, "gross_cents": 5990}
    assert j["days"]["2026-12-06"] == {"count": 2, "gross_cents": 1198}
    assert "2026-12-05" not in j["days"]                     # refunded
    assert j["days"]["2026-12-07"]["count"] == 1
    assert out["products"]["Marcus Wallpapers"]["days"] == {"2026-12-01": {"count": 1, "gross_cents": 300}}
    assert out["shortCta"] == {"count": 2}
    assert out["totals"]["last7"] == {"count": 4, "gross_cents": 599 * 3 + 300}
    assert out["totals"]["last30"]["count"] == 5
    assert out["totals"]["lifetime"] == {"count": 12, "gross_cents": 6590}
    assert out["currency"] == "usd"


def test_old_history_is_kept():
    prev = {"products": {"The Stoic Reset": {"days": {"2026-09-01": {"count": 4, "gross_cents": 2396}}}}}
    out = gs.aggregate(PRODUCTS["products"], [], prev, NOW)
    assert out["products"]["The Stoic Reset"]["days"]["2026-09-01"]["count"] == 4


def test_saved_file_has_no_pii(monkeypatch, tmp_path):
    monkeypatch.setattr(gs.requests, "get", fake_get([]))
    monkeypatch.setattr(gs, "OUT", tmp_path / "sales.json")
    monkeypatch.setenv("GUMROAD_ACCESS_TOKEN", TOKEN)
    assert gs.main() == 0
    text = (tmp_path / "sales.json").read_text()
    for bad in ["@", "PURCHASE-ID", "buyer", "Jane", "AAAA-BBBB", "youtube.com", "http", TOKEN, "abc", "order_id"]:
        assert bad not in text, bad
    def keys(o):
        if isinstance(o, dict):
            for k, v in o.items():
                yield k
                yield from keys(v)
    assert not {"email", "full_name", "id", "purchase_id", "license_key", "ip_country"} & set(keys(json.loads(text)))


def test_no_token_is_a_quiet_noop(monkeypatch, tmp_path, capsys):
    monkeypatch.delenv("GUMROAD_ACCESS_TOKEN", raising=False)
    monkeypatch.setattr(gs, "OUT", tmp_path / "sales.json")
    monkeypatch.setattr(gs.requests, "get", lambda *a, **k: pytest.fail("must not call the API"))
    assert gs.main() == 0
    assert not (tmp_path / "sales.json").exists()
    assert capsys.readouterr().out.strip() == "no Gumroad token yet"


@pytest.mark.parametrize("failure", ["status", "network", "notjson"])
def test_api_error_keeps_last_file(monkeypatch, tmp_path, capsys, failure):
    out = tmp_path / "sales.json"
    out.write_text('{"keep": "me"}')
    monkeypatch.setattr(gs, "OUT", out)
    monkeypatch.setenv("GUMROAD_ACCESS_TOKEN", TOKEN)

    def boom(url, params=None, timeout=None):
        if failure == "network":
            raise requests.ConnectionError(f"{url}?access_token={TOKEN}")
        if failure == "notjson":
            r = Resp(None); r.json = lambda: (_ for _ in ()).throw(ValueError("x")); return r
        return Resp({"success": False}, 401)
    monkeypatch.setattr(gs.requests, "get", boom)
    assert gs.main() == 0
    assert out.read_text() == '{"keep": "me"}'
    printed = capsys.readouterr().out
    assert len(printed.strip().splitlines()) == 1 and TOKEN not in printed


def test_snapshot_sales_block(monkeypatch, tmp_path):
    data = gs.aggregate(PRODUCTS["products"], PAGE1["sales"] + PAGE2["sales"], None, NOW)
    (tmp_path / "sales.json").write_text(json.dumps(data))
    monkeypatch.setattr(hq, "DATA", tmp_path)
    s = hq.sales(NOW)
    assert s["lifetime"] == {"count": 12, "cents": 6590}
    assert s["last7"]["count"] == 4 and s["last30"]["count"] == 5
    assert [p["name"] for p in s["products"]] == ["Marcus Wallpapers", "The Stoic Reset"]
    assert s["shortCta"] == 2


def test_snapshot_sales_waiting(monkeypatch, tmp_path):
    monkeypatch.setattr(hq, "DATA", tmp_path)
    assert hq.sales(NOW) == {"waiting": "Add your Gumroad key to GitHub to see sales here"}
    (tmp_path / "sales.json").write_text("garbage")
    assert "waiting" in hq.sales(NOW)


def test_snapshot_wires_sales_and_page_draws_it():
    assert '"sales": sales(now)' in (ROOT / "scripts" / "hq_snapshot.py").read_text()
    html = (ROOT / "hq" / "forged-hq.html").read_text()
    assert 'id="sales"' in html and "drawSales()" in html


def test_workflow_step_has_the_secret_and_commits_the_file():
    text = (ROOT / ".github" / "workflows" / "pull-analytics.yml").read_text()
    assert "GUMROAD_ACCESS_TOKEN: ${{ secrets.GUMROAD_ACCESS_TOKEN }}" in text
    assert "python scripts/gumroad_sales.py" in text
    assert "data/sales.json" in text
