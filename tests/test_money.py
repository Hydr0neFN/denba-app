"""Tests for franchise payout formulas, borders, and cash-flow reporting."""

import importlib
import os
import sqlite3
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

CSRF = {"X-Denba-Req": "1"}
ADMIN_USER = "tester"
ADMIN_PW = "synthetic-pw-1234"


def _int_tax(gross):
    return (gross * 10 + 50) // 100


def _int_health(gross):
    return (gross * 211 + 5000) // 10000


@pytest.fixture()
def app_ctx(tmp_path, monkeypatch):
    db_path = tmp_path / "denba_test.db"
    backup_dir = tmp_path / "backups"
    monkeypatch.setenv("DB_PATH", str(db_path))
    monkeypatch.setenv("BACKUP_DIR", str(backup_dir))
    monkeypatch.setenv("APP_USER", ADMIN_USER)
    monkeypatch.setenv("APP_PASSWORD", ADMIN_PW)
    monkeypatch.setenv("SECRET_KEY", "test-secret-key")

    if "server" in sys.modules:
        srv = importlib.reload(sys.modules["server"])
    else:
        import server as srv

    srv.app.config.update(TESTING=True, SESSION_COOKIE_SECURE=False)
    srv.LOGIN_FAILS.clear()
    return srv


@pytest.fixture()
def client(app_ctx):
    return app_ctx.app.test_client()


def login(client):
    r = client.post(
        "/api/login",
        json={"username": ADMIN_USER, "password": ADMIN_PW},
        headers=CSRF,
    )
    assert r.status_code == 200
    return r


def add_units(client, serials, model="Health", total=90000, date="2026-11-01"):
    """Create units via POST /api/purchase and return their ids in serial order."""
    r = client.post(
        "/api/purchase",
        json={
            "date": date,
            "model": model,
            "total": total,
            "serials": list(serials),
        },
        headers=CSRF,
    )
    assert r.status_code == 200, r.get_json()
    data = client.get("/api/data").get_json()
    by_serial = {u["serial"]: u["id"] for u in data["units"]}
    return [by_serial[s] for s in serials]


def post_sale(client, **payload):
    body = {
        "date": "2026-12-01",
        "customer": "Test Customer",
        "sale_type": "franchise",
        "agent": "AgentA",
        "deposit_date": "2026-12-01",
    }
    body.update(payload)
    return client.post("/api/sale", json=body, headers=CSRF)


def fetch_sales(app_ctx):
    con = sqlite3.connect(app_ctx.DB_PATH)
    con.row_factory = sqlite3.Row
    try:
        return [dict(r) for r in con.execute("SELECT * FROM sales ORDER BY id")]
    finally:
        con.close()


def test_readme_example_stored_row_and_agent_owing(app_ctx, client):
    """README example: 72000 price, 50400 deposit -> comm 21600, tax 2160, health 456, payable 69384."""
    login(client)
    uids = add_units(client, ["U-README-1"])
    r = post_sale(client, unit_ids=uids, total_price=72000, deposit=50400)
    assert r.status_code == 200, r.get_json()

    rows = fetch_sales(app_ctx)
    assert len(rows) == 1
    row = rows[0]
    assert row["price"] == 72000
    assert row["deposit"] == 50400
    assert row["commission"] == 21600
    assert row["tax"] == 2160
    assert row["health_fee"] == 456
    assert row["deposit"] + row["commission"] - row["tax"] - row["health_fee"] == 69384

    data = client.get("/api/data").get_json()
    owing = {o["agent"]: o for o in data["agent_owing"]}
    assert "AgentA" in owing
    assert owing["AgentA"]["n"] == 1
    assert owing["AgentA"]["deposit"] == 50400
    assert owing["AgentA"]["net_comm"] == 18984
    assert owing["AgentA"]["payable"] == 69384


@pytest.mark.parametrize(
    "gross, expected",
    [
        (21604, 2160),
        (21605, 2161),
        (21606, 2161),
    ],
)
def test_half_up_tax_borders(app_ctx, gross, expected):
    """Tax half-up rounds .4 down and .5/.6 up."""
    assert expected == _int_tax(gross)
    assert app_ctx.half_up(gross * app_ctx.WITHHOLD_RATE) == expected


@pytest.mark.parametrize(
    "gross, expected",
    [
        (5000, 106),
        (15000, 317),
        (25000, 528),
    ],
)
def test_half_up_health_borders(app_ctx, gross, expected):
    """Health fee half-up rounds 105.5, 316.5, and 527.5 up."""
    assert expected == _int_health(gross)
    assert app_ctx.half_up(gross * app_ctx.HEALTH_RATE) == expected


def test_half_up_sweep_matches_integer_formulas(app_ctx):
    """Sweep gross 0..200000 comparing server.half_up float calc to integer formulas."""
    mismatches = []
    for gross in range(200001):
        got_tax = app_ctx.half_up(gross * app_ctx.WITHHOLD_RATE)
        exp_tax = _int_tax(gross)
        if got_tax != exp_tax:
            mismatches.append(("tax", gross, got_tax, exp_tax))

        got_health = app_ctx.half_up(gross * app_ctx.HEALTH_RATE)
        exp_health = _int_health(gross)
        if got_health != exp_health:
            mismatches.append(("health", gross, got_health, exp_health))

    assert not mismatches, f"{len(mismatches)} mismatches, first 10: {mismatches[:10]}"


@pytest.mark.parametrize(
    "gross, tax, health",
    [
        (5005, 501, 106),  # tax 500.5
        (15000, 1500, 317),  # health fee 316.5
    ],
)
def test_sale_rounds_half_up(app_ctx, client, gross, tax, health):
    """A stored sale rounds .5 up; Python's round() would give 500 and 316."""
    login(client)
    uids = add_units(client, ["U-HALF-1"])

    r = post_sale(client, unit_ids=uids, total_price=gross + 5000, deposit=5000)
    assert r.status_code == 200, r.get_json()
    row = fetch_sales(app_ctx)[0]
    assert (row["commission"], row["tax"], row["health_fee"]) == (gross, tax, health)


def test_commission_floor_12_11_percent(app_ctx, client):
    """Base 100000: deposit 87890 (12.11%) accepted, 87891 rejected with nothing stored."""
    login(client)
    uids = add_units(client, ["U-FLOOR-1"])

    r_bad = post_sale(client, unit_ids=uids, total_price=100000, deposit=87891)
    assert r_bad.status_code == 400
    assert fetch_sales(app_ctx) == []

    r_ok = post_sale(client, unit_ids=uids, total_price=100000, deposit=87890)
    assert r_ok.status_code == 200, r_ok.get_json()
    rows = fetch_sales(app_ctx)
    assert len(rows) == 1
    assert rows[0]["deposit"] == 87890
    assert rows[0]["commission"] == 12110


def test_deposit_borders(app_ctx, client):
    """Deposit 0 accepted, deposit > price / missing / missing deposit_date return 400."""
    login(client)
    uids = add_units(client, ["U-DEP-1"])

    r_over = post_sale(client, unit_ids=uids, total_price=50000, deposit=50001)
    assert r_over.status_code == 400
    assert "保證金不可大於售價" in str(r_over.get_json())
    assert post_sale(client, unit_ids=uids, total_price=50000).status_code == 400
    assert (
        post_sale(client, unit_ids=uids, total_price=50000, deposit=10000, deposit_date="").status_code
        == 400
    )
    assert fetch_sales(app_ctx) == []

    r_ok = post_sale(client, unit_ids=uids, total_price=50000, deposit=0)
    assert r_ok.status_code == 200, r_ok.get_json()
    rows = fetch_sales(app_ctx)
    assert len(rows) == 1
    assert rows[0]["deposit"] == 0
    assert rows[0]["commission"] == 50000


def test_discount_withholds_on_list_price_commission(app_ctx, client):
    """Discounted sale still withholds tax and health fee on list_price - deposit."""
    login(client)
    uids = add_units(client, ["U-DISC-1", "U-DISC-EQ"])

    # list_price < total_price -> 400
    assert (
        post_sale(client, unit_ids=[uids[0]], list_price=69999, total_price=70000, deposit=50400).status_code
        == 400
    )
    assert fetch_sales(app_ctx) == []

    r = post_sale(client, unit_ids=[uids[0]], list_price=72000, total_price=70000, deposit=50400)
    assert r.status_code == 200, r.get_json()
    row = fetch_sales(app_ctx)[0]
    assert row["list_price"] == 72000
    assert row["price"] == 70000
    assert row["deposit"] == 50400
    assert row["commission"] == 19600
    assert row["tax"] == 2160
    assert row["health_fee"] == 456
    assert row["deposit"] + row["commission"] - row["tax"] - row["health_fee"] == 67384

    # list_price == total_price is normalized to 0
    r_eq = post_sale(client, unit_ids=[uids[1]], list_price=72000, total_price=72000, deposit=50400)
    assert r_eq.status_code == 200, r_eq.get_json()
    row_eq = fetch_sales(app_ctx)[1]
    assert row_eq["list_price"] == 0


def test_discount_too_large_border(app_ctx, client):
    """list_price 72000, deposit 50400 -> tax+health 2616; 53016 accepted, 53015 rejected."""
    login(client)
    uids = add_units(client, ["U-DTOO-1"])

    r_bad = post_sale(client, unit_ids=uids, list_price=72000, total_price=53015, deposit=50400)
    assert r_bad.status_code == 400
    assert fetch_sales(app_ctx) == []

    r_ok = post_sale(client, unit_ids=uids, list_price=72000, total_price=53016, deposit=50400)
    assert r_ok.status_code == 200, r_ok.get_json()
    row = fetch_sales(app_ctx)[0]
    assert row["commission"] == 2616
    assert row["tax"] == 2160
    assert row["health_fee"] == 456


@pytest.mark.parametrize("tax_val, health_val", [(1234, 567), (0, 0)])
def test_hand_override_tax_and_health(app_ctx, client, tax_val, health_val):
    """Explicit tax and health_fee values (including 0) are stored as sent."""
    login(client)
    uids = add_units(client, [f"U-OVR-{tax_val}-{health_val}"])
    r = post_sale(
        client,
        unit_ids=uids,
        total_price=72000,
        deposit=50400,
        tax=tax_val,
        health_fee=health_val,
    )
    assert r.status_code == 200, r.get_json()
    row = fetch_sales(app_ctx)[0]
    assert row["tax"] == tax_val
    assert row["health_fee"] == health_val


def test_multi_unit_sale_money_on_first_row_only(app_ctx, client):
    """3-unit sale splits price to sum to 100000 and keeps franchise money on first row only."""
    login(client)
    uids = add_units(client, ["U-MULTI-1", "U-MULTI-2", "U-MULTI-3"])
    r = post_sale(client, unit_ids=uids, total_price=100000, deposit=70000)
    assert r.status_code == 200, r.get_json()

    rows = fetch_sales(app_ctx)
    assert len(rows) == 3
    assert sum(row["price"] for row in rows) == 100000
    assert len({row["group_id"] for row in rows}) == 1

    first = rows[0]
    assert first["deposit"] == 70000
    assert first["commission"] == 30000
    assert first["tax"] == _int_tax(30000)
    assert first["health_fee"] == _int_health(30000)

    for sib in rows[1:]:
        assert sib["list_price"] == 0
        assert sib["deposit"] == 0
        assert sib["deposit_date"] == ""
        assert sib["commission"] == 0
        assert sib["tax"] == 0
        assert sib["health_fee"] == 0
        assert sib["settle_date"] == ""


def test_normal_sale_zeroes_franchise_money_fields(app_ctx, client):
    """Normal sale forces all franchise money fields to 0 even if sent in request."""
    login(client)
    uids = add_units(client, ["U-NORM-1"])
    r = post_sale(
        client,
        unit_ids=uids,
        sale_type="normal",
        total_price=72000,
        list_price=80000,
        deposit=50400,
        tax=2160,
        health_fee=456,
    )
    assert r.status_code == 200, r.get_json()

    row = fetch_sales(app_ctx)[0]
    assert row["sale_type"] == "normal"
    assert row["agent"] == ""
    assert row["list_price"] == 0
    assert row["deposit"] == 0
    assert row["deposit_date"] == ""
    assert row["commission"] == 0
    assert row["tax"] == 0
    assert row["health_fee"] == 0
    assert row["settle_date"] == ""


def test_edit_franchise_sale_rejects_floor_and_discount_violations(app_ctx, client):
    """PATCH /api/sale/<id> enforces floor 12.11% and tax+health<=commission without mutating."""
    login(client)
    uids = add_units(client, ["U-EDIT-1"])
    assert post_sale(client, unit_ids=uids, total_price=72000, deposit=50400).status_code == 200
    before = fetch_sales(app_ctx)[0]
    sid = before["id"]

    # Floor violation: deposit 63289 -> commission 8711 (< 72000 * 12.11% = 8719.2)
    r_floor = client.patch(
        f"/api/sale/{sid}",
        json={"deposit": 63289, "commission": 8711},
        headers=CSRF,
    )
    assert r_floor.status_code == 400
    assert fetch_sales(app_ctx)[0] == before

    # Discount too large: tax+health (2616) > commission (2615)
    r_disc = client.patch(
        f"/api/sale/{sid}",
        json={"list_price": 72000, "price": 53015, "commission": 2615},
        headers=CSRF,
    )
    assert r_disc.status_code == 400
    assert fetch_sales(app_ctx)[0] == before


@pytest.mark.parametrize(
    "date_s, expected",
    [
        ("2026-12-31", "2027-01-15"),
        ("2026-01-31", "2026-02-15"),
    ],
)
def test_next_month_15(app_ctx, date_s, expected):
    """next_month_15 rolls December to January of next year and handles month-end."""
    assert app_ctx.next_month_15(date_s) == expected


def test_monthly_cash_flow_after_settle_readme_example(app_ctx, client):
    """Settling the README example records dep_out 50400, comm_net 18984, tax 2160, health 456."""
    login(client)
    uids = add_units(client, ["U-FLOW-1"])
    r = post_sale(
        client,
        unit_ids=uids,
        date="2026-12-01",
        deposit_date="2026-12-01",
        total_price=72000,
        deposit=50400,
    )
    assert r.status_code == 200, r.get_json()
    gid = fetch_sales(app_ctx)[0]["group_id"]

    r_settle = client.post(
        f"/api/sale-group/{gid}/settle",
        json={"settle_date": "2027-01-15"},
        headers=CSRF,
    )
    assert r_settle.status_code == 200, r_settle.get_json()

    data = client.get("/api/data").get_json()
    flow = {row["ym"]: row for row in data["franchise_flow"]}
    assert flow["2026-12"]["dep_in"] == 50400
    assert flow["2027-01"]["dep_out"] == 50400
    assert flow["2027-01"]["comm_net"] == 18984
    assert flow["2027-01"]["tax"] == 2160
    assert flow["2027-01"]["health"] == 456
    assert data["agent_owing"] == []
