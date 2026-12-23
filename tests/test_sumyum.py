"""Tests for the SumYum reservation system.

Run:  python -m pytest tests/ -q
Core tests need no Streamlit, no network and no API key.
"""

import json
import sys
from datetime import date, timedelta
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sumyum import db, tools
from sumyum.agent import Agent
from sumyum.llm import FakeLLM
from sumyum.mcp_server import MCPServer
from sumyum.mock_llm import MockLLM

TOMORROW = (date.today() + timedelta(days=1)).isoformat()


@pytest.fixture()
def conn():
    c = db.connect(":memory:")
    db.init_db(c)
    return c


# -- seeding ---------------------------------------------------------------
def test_seed_exactly_60_locations(conn):
    assert conn.execute("SELECT COUNT(*) FROM locations").fetchone()[0] == 60


def test_seed_variety_and_ranges(conn):
    cities = conn.execute(
        "SELECT COUNT(DISTINCT city) FROM locations").fetchone()[0]
    cuisines = conn.execute(
        "SELECT COUNT(DISTINCT cuisine) FROM locations").fetchone()[0]
    bands = {r[0] for r in conn.execute(
        "SELECT DISTINCT price_band FROM locations")}
    lo, hi = conn.execute(
        "SELECT MIN(seating_capacity), MAX(seating_capacity)"
        " FROM locations").fetchone()
    rlo, rhi = conn.execute(
        "SELECT MIN(rating), MAX(rating) FROM locations").fetchone()
    assert cities == 10 and cuisines >= 8
    assert bands == {"budget", "mid", "premium"}
    assert 16 <= lo < hi <= 128
    assert 1 <= rlo <= rhi <= 5
    # every location has tables; capacity equals sum of table seats
    bad = conn.execute(
        "SELECT COUNT(*) FROM locations l WHERE l.seating_capacity !="
        " (SELECT SUM(seats) FROM tables t WHERE t.location_id = l.id)"
    ).fetchone()[0]
    assert bad == 0


def test_seed_is_deterministic():
    a, b = db.connect(":memory:"), db.connect(":memory:")
    db.init_db(a); db.init_db(b)
    rows_a = a.execute("SELECT * FROM locations ORDER BY id").fetchall()
    rows_b = b.execute("SELECT * FROM locations ORDER BY id").fetchall()
    assert [tuple(r) for r in rows_a] == [tuple(r) for r in rows_b]


# -- search & recommendation ----------------------------------------------
def test_search_filters(conn):
    results = db.search_locations(conn, city="bengaluru")
    assert len(results) == 6
    assert all(r["city"] == "Bengaluru" for r in results)
    vegan = db.search_locations(conn, dietary="vegan", limit=60)
    assert vegan and all("vegan" in r["dietary_options"] for r in vegan)


def test_recommend_ranks_and_explains(conn):
    # Generous budget so the cuisine match is not (correctly) outranked
    # by cheaper non-Italian options.
    recs = db.recommend(conn, city="Bengaluru", cuisine="Italian",
                        party_size=4, max_cost_for_two=4000)
    assert recs
    assert recs == sorted(recs, key=lambda r: r["score"], reverse=True)
    assert all(r["reasons"] for r in recs)
    italian = [r for r in recs if r["cuisine"] == "Italian"]
    if italian:  # a cuisine match should outrank non-matches
        assert recs[0]["cuisine"] == "Italian"


def test_recommend_excludes_locations_that_cannot_seat_party(conn):
    recs = db.recommend(conn, party_size=8, limit=60)
    for r in recs:
        biggest = conn.execute(
            "SELECT MAX(seats) FROM tables WHERE location_id = ?",
            (r["id"],)).fetchone()[0]
        assert biggest >= 8


# -- availability, booking, double-booking, cancellation -------------------
def test_availability_and_booking(conn):
    avail = db.check_availability(conn, 1, TOMORROW, "19:00", 4)
    assert avail["available"] is True
    reservation = db.create_reservation(conn, 1, TOMORROW, "19:00", 4, "Asha")
    assert reservation["code"].startswith("SY-")
    assert reservation["status"] == "confirmed"
    assert db.get_reservation(conn, reservation["code"])["guest_name"] == "Asha"


def test_double_booking_prevented(conn):
    # Fill every table at location 1 that seats 2 for one slot.
    tables = conn.execute(
        "SELECT COUNT(*) FROM tables WHERE location_id = 1 AND seats >= 2"
    ).fetchone()[0]
    for i in range(tables):
        db.create_reservation(conn, 1, TOMORROW, "20:00", 2, f"Guest{i}")
    with pytest.raises(db.ReservationError):
        db.create_reservation(conn, 1, TOMORROW, "20:00", 2, "OneTooMany")
    avail = db.check_availability(conn, 1, TOMORROW, "20:00", 2)
    assert avail["available"] is False
    assert avail["alternative_slots"]  # other slots still offered


def test_unique_index_blocks_direct_double_insert(conn):
    import sqlite3
    r = db.create_reservation(conn, 2, TOMORROW, "19:00", 2, "Asha")
    table_id = conn.execute(
        "SELECT table_id FROM reservations WHERE code = ?",
        (r["code"],)).fetchone()[0]
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute(
            "INSERT INTO reservations (location_id, table_id,"
            " reservation_date, time_slot, party_size, guest_name, created_at)"
            " VALUES (2, ?, ?, '19:00', 2, 'Mallory', 'now')",
            (table_id, TOMORROW))


def test_cancellation_frees_slot(conn):
    r = db.create_reservation(conn, 3, TOMORROW, "19:00", 8, "Asha")
    cancelled = db.cancel_reservation(conn, r["code"])
    assert cancelled["status"] == "cancelled"
    # Same slot can be booked again after cancellation.
    r2 = db.create_reservation(conn, 3, TOMORROW, "19:00", 8, "Ravi")
    assert r2["status"] == "confirmed"
    # Cancelling twice is a no-op with a note, unknown code errors.
    assert db.cancel_reservation(conn, r["code"])["note"] == "Already cancelled."
    with pytest.raises(db.ReservationError):
        db.cancel_reservation(conn, "SY-999999")


def test_invalid_inputs_rejected(conn):
    with pytest.raises(db.ReservationError):  # past date
        db.create_reservation(conn, 1, "2020-01-01", "19:00", 2, "Asha")
    with pytest.raises(db.ReservationError):  # bad slot
        db.create_reservation(conn, 1, TOMORROW, "19:15", 2, "Asha")
    with pytest.raises(db.ReservationError):  # party too large
        db.create_reservation(conn, 1, TOMORROW, "19:00", 21, "Asha")
    with pytest.raises(db.ReservationError):  # unknown location
        db.check_availability(conn, 9999, TOMORROW, "19:00", 2)


# -- tool dispatch ----------------------------------------------------------
def test_tool_dispatch_happy_and_error_paths(conn):
    ok = tools.dispatch(conn, "search_locations", {"city": "Mumbai"})
    assert ok["count"] == 6
    assert "error" in tools.dispatch(conn, "nope", {})
    assert "Missing required" in tools.dispatch(
        conn, "check_availability", {"location_id": 1})["error"]
    assert "error" in tools.dispatch(conn, "get_reservation",
                                     {"code": "SY-999999"})


def test_create_reservation_tool_requires_confirmation_flag(conn):
    args = {"location_id": 1, "date": TOMORROW, "time_slot": "19:00",
            "party_size": 2, "guest_name": "Asha"}
    blocked = tools.dispatch(conn, "create_reservation", args)
    assert blocked["error"] == "confirmation_required"
    assert conn.execute("SELECT COUNT(*) FROM reservations").fetchone()[0] == 0
    booked = tools.dispatch(conn, "create_reservation",
                            {**args, "confirmed": True})
    assert booked["booked"] is True


def test_tool_definitions_have_schemas():
    for t in tools.TOOL_DEFINITIONS:
        assert t["input_schema"]["type"] == "object"
        assert t["description"]
    assert tools.TOOL_NAMES == ["search_locations", "recommend",
                                "check_availability", "create_reservation",
                                "cancel_reservation", "get_reservation"]
    for fn in tools.openai_tools():
        assert fn["type"] == "function"
        assert fn["function"]["parameters"]["type"] == "object"


# -- MCP-compatible server --------------------------------------------------
def test_mcp_initialize_and_tools_list(conn):
    server = MCPServer(conn)
    init = server.handle({"jsonrpc": "2.0", "id": 1, "method": "initialize",
                          "params": {"protocolVersion": "2025-03-26"}})
    assert init["result"]["protocolVersion"] == "2025-03-26"
    assert init["result"]["serverInfo"]["name"] == "sumyum-reservations"
    assert server.handle({"jsonrpc": "2.0",
                          "method": "notifications/initialized"}) is None
    listed = server.handle({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
    names = [t["name"] for t in listed["result"]["tools"]]
    assert names == tools.TOOL_NAMES
    assert all("inputSchema" in t for t in listed["result"]["tools"])


def test_mcp_tools_call_and_unknown_method(conn):
    server = MCPServer(conn)
    resp = server.handle({"jsonrpc": "2.0", "id": 3, "method": "tools/call",
                          "params": {"name": "search_locations",
                                     "arguments": {"city": "Delhi"}}})
    assert resp["result"]["isError"] is False
    payload = json.loads(resp["result"]["content"][0]["text"])
    assert payload["count"] == 6
    err = server.handle({"jsonrpc": "2.0", "id": 4, "method": "resources/list"})
    assert err["error"]["code"] == -32601


# -- agent loop with fake LLM ----------------------------------------------
def _fake_booking_llm(confirmed=False):
    return FakeLLM([
        {"tool_calls": [{"id": "c1", "name": "create_reservation",
                         "arguments": {"location_id": 1, "date": TOMORROW,
                                       "time_slot": "19:00", "party_size": 4,
                                       "guest_name": "Asha",
                                       "confirmed": confirmed}}]},
    ])


def test_agent_confirmation_gate_blocks_until_yes(conn):
    agent = Agent(conn, _fake_booking_llm())
    reply = agent.chat("Book a table for 4 tomorrow at 7")
    assert "confirm" in reply.lower()
    assert conn.execute("SELECT COUNT(*) FROM reservations").fetchone()[0] == 0
    reply = agent.chat("yes")
    assert "SY-" in reply
    assert conn.execute("SELECT COUNT(*) FROM reservations").fetchone()[0] == 1


def test_agent_gate_holds_even_if_model_claims_confirmed(conn):
    agent = Agent(conn, _fake_booking_llm(confirmed=True))
    agent.chat("Book it, no need to ask")
    assert conn.execute("SELECT COUNT(*) FROM reservations").fetchone()[0] == 0
    assert agent.pending_booking is not None


def test_agent_abandons_pending_on_change_of_mind(conn):
    llm = FakeLLM([
        {"tool_calls": [{"id": "c1", "name": "create_reservation",
                         "arguments": {"location_id": 1, "date": TOMORROW,
                                       "time_slot": "19:00", "party_size": 4,
                                       "guest_name": "Asha"}}]},
        {"content": "No problem, what would you like instead?"},
    ])
    agent = Agent(conn, llm)
    agent.chat("Book for 4")
    reply = agent.chat("Actually, cancel that idea")
    assert "instead" in reply
    assert agent.pending_booking is None
    assert conn.execute("SELECT COUNT(*) FROM reservations").fetchone()[0] == 0


def test_agent_tool_loop_feeds_result_back_to_llm(conn):
    llm = FakeLLM([
        {"tool_calls": [{"id": "c1", "name": "recommend",
                         "arguments": {"city": "Pune", "party_size": 2}}]},
        {"content": "Here are some Pune options."},
    ])
    agent = Agent(conn, llm)
    assert agent.chat("Recommend somewhere in Pune") == \
        "Here are some Pune options."
    # Second LLM call must include the tool result.
    second_call_roles = [m["role"] for m in llm.seen_messages[1]]
    assert "tool" in second_call_roles


def test_agent_asks_when_details_missing(conn):
    # The (fake) LLM abstains and asks instead of guessing a booking.
    llm = FakeLLM([{"content": "Which date and time, and for how many?"}])
    agent = Agent(conn, llm)
    reply = agent.chat("Book me a table")
    assert "how many" in reply
    assert conn.execute("SELECT COUNT(*) FROM reservations").fetchone()[0] == 0


def test_agent_rejects_incomplete_booking_tool_call(conn):
    llm = FakeLLM([
        {"tool_calls": [{"id": "c1", "name": "create_reservation",
                         "arguments": {"location_id": 1, "date": TOMORROW,
                                       "time_slot": "19:00", "party_size": 4}}]},
        {"content": "I still need the name for the reservation."},
    ])
    agent = Agent(conn, llm)
    reply = agent.chat("Book a table for four tomorrow at seven.")
    assert "name" in reply.lower()
    assert agent.pending_booking is None
    assert conn.execute("SELECT COUNT(*) FROM reservations").fetchone()[0] == 0
    assert any("missing_required_fields" in m.get("content", "")
               for m in agent.messages if m["role"] == "tool")


# -- offline mock (labelled, deterministic) --------------------------------
def test_mock_recommend_and_book_flow(conn):
    agent = Agent(conn, MockLLM())
    reply = agent.chat("Recommend Italian in Bengaluru for 4 under 2000")
    assert "MOCK MODE" in reply
    reply = agent.chat(f"Book location 1 on {TOMORROW} at 19:00 for 4, name Asha")
    assert "confirm" in reply.lower()
    reply = agent.chat("yes")
    assert "SY-" in reply
    code = conn.execute("SELECT code FROM reservations").fetchone()[0]
    reply = agent.chat(f"Cancel reservation {code}")
    assert "cancelled" in reply


def test_mock_asks_for_missing_booking_details(conn):
    agent = Agent(conn, MockLLM())
    reply = agent.chat("Book a table please")
    assert "MOCK MODE" in reply and "still need" in reply
    assert conn.execute("SELECT COUNT(*) FROM reservations").fetchone()[0] == 0
