"""SQLite data layer for the SumYum reservation system.

Plain SQL only (no ORM). The database is the source of truth for
availability: a partial UNIQUE index makes double-booking the same table
for the same date/time slot impossible at the storage layer, even if two
requests race. Cancelled reservations free the slot again because the
index only covers rows with status='confirmed'.
"""

from __future__ import annotations

import random
import sqlite3
from datetime import date, datetime

# Bookable start times, every 30 minutes from 11:00 to 22:30.
TIME_SLOTS = [f"{h:02d}:{m:02d}" for h in range(11, 23) for m in (0, 30)]

# 10 cities x 6 areas = 60 locations, seeded deterministically.
CITY_AREAS = {
    "Bengaluru": ["Indiranagar", "Koramangala", "Whitefield", "HSR Layout", "MG Road", "JP Nagar"],
    "Mumbai": ["Bandra West", "Andheri West", "Powai", "Lower Parel", "Malad West", "Colaba"],
    "Delhi": ["Connaught Place", "Hauz Khas", "Karol Bagh", "Rajouri Garden", "Lajpat Nagar", "Dwarka"],
    "Hyderabad": ["Banjara Hills", "Hitech City", "Kondapur", "Secunderabad", "Jubilee Hills", "Gachibowli"],
    "Chennai": ["Anna Nagar", "T Nagar", "Velachery", "Adyar", "Nungambakkam", "Porur"],
    "Pune": ["Koregaon Park", "Baner", "Hinjewadi", "Kothrud", "Viman Nagar", "Magarpatta"],
    "Kolkata": ["Park Street", "Salt Lake", "New Town", "Ballygunge", "Howrah", "Gariahat"],
    "Ahmedabad": ["SG Highway", "Vastrapur", "Maninagar", "Bodakdev", "Paldi", "Chandkheda"],
    "Jaipur": ["C Scheme", "Malviya Nagar", "Vaishali Nagar", "Raja Park", "Mansarovar", "Jagatpura"],
    "Kochi": ["Marine Drive", "Kakkanad", "Edappally", "Fort Kochi", "Kadavanthra", "Aluva"],
}

CUISINES = [
    "North Indian", "South Indian", "Italian", "Chinese", "Continental",
    "Mughlai", "Thai", "Mexican", "Japanese", "Mediterranean",
    "Bengali", "Pan-Asian",
]
PRICE_BANDS = ["budget", "mid", "premium"]  # approx. cost for two, see avg_cost_for_two
DIETARY_OPTIONS = ["vegetarian", "vegan", "jain", "gluten-free", "halal"]

SCHEMA = """
CREATE TABLE IF NOT EXISTS locations (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL UNIQUE,
    city TEXT NOT NULL,
    area TEXT NOT NULL,
    cuisine TEXT NOT NULL,
    seating_capacity INTEGER NOT NULL,
    price_band TEXT NOT NULL CHECK (price_band IN ('budget','mid','premium')),
    avg_cost_for_two INTEGER NOT NULL,
    rating REAL NOT NULL CHECK (rating BETWEEN 1 AND 5),
    dietary_options TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS tables (
    id INTEGER PRIMARY KEY,
    location_id INTEGER NOT NULL REFERENCES locations(id),
    label TEXT NOT NULL,
    seats INTEGER NOT NULL CHECK (seats > 0),
    UNIQUE (location_id, label)
);
CREATE TABLE IF NOT EXISTS reservations (
    id INTEGER PRIMARY KEY,
    code TEXT UNIQUE,
    location_id INTEGER NOT NULL REFERENCES locations(id),
    table_id INTEGER NOT NULL REFERENCES tables(id),
    reservation_date TEXT NOT NULL,
    time_slot TEXT NOT NULL,
    party_size INTEGER NOT NULL CHECK (party_size BETWEEN 1 AND 20),
    guest_name TEXT NOT NULL,
    guest_phone TEXT,
    status TEXT NOT NULL DEFAULT 'confirmed'
        CHECK (status IN ('confirmed','cancelled')),
    created_at TEXT NOT NULL
);
-- The anti-double-booking guarantee: one confirmed reservation per
-- table per date per slot, enforced by SQLite itself.
CREATE UNIQUE INDEX IF NOT EXISTS ux_reservations_active_slot
    ON reservations (table_id, reservation_date, time_slot)
    WHERE status = 'confirmed';
"""


class ReservationError(ValueError):
    """Raised for invalid or unfulfillable reservation requests."""


def connect(path: str = ":memory:") -> sqlite3.Connection:
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db(conn: sqlite3.Connection) -> None:
    conn.executescript(SCHEMA)
    if conn.execute("SELECT COUNT(*) FROM locations").fetchone()[0] == 0:
        seed(conn)
    conn.commit()


def seed(conn: sqlite3.Connection) -> None:
    """Insert exactly 60 locations deterministically (seeded RNG)."""
    rng = random.Random(20261223)
    loc_id = 0
    for city, areas in CITY_AREAS.items():
        for area in areas:
            loc_id += 1
            cuisine = CUISINES[(loc_id * 7) % len(CUISINES)]
            price_band = PRICE_BANDS[loc_id % len(PRICE_BANDS)]
            base_cost = {"budget": 700, "mid": 1400, "premium": 2600}[price_band]
            avg_cost = base_cost + rng.choice([-200, -100, 0, 100, 200, 300])
            rating = round(rng.uniform(3.6, 4.9), 1)
            # Every location serves vegetarian; others vary deterministically.
            dietary = ["vegetarian"] + [
                d for d in DIETARY_OPTIONS[1:] if rng.random() < 0.45
            ]
            # Table mix varies by location size: 8-16 tables.
            n_tables = rng.choice([8, 10, 12, 14, 16])
            table_seats = [rng.choice([2, 2, 4, 4, 4, 6, 6, 8]) for _ in range(n_tables)]
            conn.execute(
                "INSERT INTO locations (id, name, city, area, cuisine,"
                " seating_capacity, price_band, avg_cost_for_two, rating,"
                " dietary_options) VALUES (?,?,?,?,?,?,?,?,?,?)",
                (loc_id, f"SumYum {area}", city, area, cuisine,
                 sum(table_seats), price_band, avg_cost, rating,
                 ",".join(dietary)),
            )
            conn.executemany(
                "INSERT INTO tables (location_id, label, seats) VALUES (?,?,?)",
                [(loc_id, f"T{i + 1}", seats) for i, seats in enumerate(table_seats)],
            )


def _location_dict(row: sqlite3.Row) -> dict:
    d = dict(row)
    d["dietary_options"] = d["dietary_options"].split(",") if d["dietary_options"] else []
    return d


def search_locations(conn, city=None, area=None, cuisine=None,
                     price_band=None, dietary=None, min_rating=None,
                     limit=10) -> list[dict]:
    """Filter locations; all filters optional, matching is case-insensitive."""
    clauses, params = [], []
    if city:
        clauses.append("LOWER(city) = LOWER(?)"); params.append(city)
    if area:
        clauses.append("LOWER(area) LIKE LOWER(?)"); params.append(f"%{area}%")
    if cuisine:
        clauses.append("LOWER(cuisine) LIKE LOWER(?)"); params.append(f"%{cuisine}%")
    if price_band:
        clauses.append("price_band = ?"); params.append(price_band.lower())
    if dietary:
        clauses.append("LOWER(dietary_options) LIKE LOWER(?)")
        params.append(f"%{dietary}%")
    if min_rating is not None:
        clauses.append("rating >= ?"); params.append(float(min_rating))
    where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    rows = conn.execute(
        f"SELECT * FROM locations {where} ORDER BY rating DESC LIMIT ?",
        (*params, int(limit)),
    ).fetchall()
    return [_location_dict(r) for r in rows]


def recommend(conn, city=None, area=None, cuisine=None, party_size=None,
              max_cost_for_two=None, dietary=None, limit=5) -> list[dict]:
    """Rank locations with an explainable score.

    Scoring is deliberately transparent (no ML): each point comes with a
    human-readable reason so the agent can explain *why* it suggested a
    place instead of presenting an opaque ranking.
    """
    candidates = search_locations(conn, city=city, dietary=dietary, limit=60)
    scored = []
    for loc in candidates:
        score, reasons = 0.0, []
        score += loc["rating"]  # 3.6-4.9 baseline quality signal
        reasons.append(f"rated {loc['rating']}/5")
        if cuisine and cuisine.lower() in loc["cuisine"].lower():
            score += 3.0; reasons.append(f"serves {loc['cuisine']}")
        if area and area.lower() in loc["area"].lower():
            score += 2.0; reasons.append(f"in {loc['area']}")
        if max_cost_for_two is not None:
            if loc["avg_cost_for_two"] <= max_cost_for_two:
                score += 2.0
                reasons.append(f"~₹{loc['avg_cost_for_two']} for two, within budget")
            else:
                score -= 3.0
                reasons.append(f"~₹{loc['avg_cost_for_two']} for two, over budget")
        if party_size is not None:
            biggest = conn.execute(
                "SELECT MAX(seats) FROM tables WHERE location_id = ?",
                (loc["id"],)).fetchone()[0]
            if biggest >= party_size:
                score += 1.5; reasons.append(f"has tables seating {party_size}+")
            else:
                continue  # cannot seat the party at one table at all
        if dietary and dietary.lower() in [d.lower() for d in loc["dietary_options"]]:
            score += 1.0; reasons.append(f"{dietary} options available")
        scored.append({**loc, "score": round(score, 2), "reasons": reasons})
    scored.sort(key=lambda d: d["score"], reverse=True)
    return scored[: int(limit)]


def _validate_slot(reservation_date: str, time_slot: str) -> None:
    try:
        d = date.fromisoformat(reservation_date)
    except (ValueError, TypeError):
        raise ReservationError(
            f"Invalid date {reservation_date!r}; use YYYY-MM-DD.")
    if d < date.today():
        raise ReservationError(f"Date {reservation_date} is in the past.")
    if time_slot not in TIME_SLOTS:
        raise ReservationError(
            f"Invalid time slot {time_slot!r}; bookable slots run "
            f"{TIME_SLOTS[0]}-{TIME_SLOTS[-1]} every 30 minutes (HH:MM, 24h).")


def _free_tables(conn, location_id, reservation_date, time_slot, party_size):
    return conn.execute(
        "SELECT t.* FROM tables t WHERE t.location_id = ? AND t.seats >= ?"
        " AND NOT EXISTS (SELECT 1 FROM reservations r WHERE r.table_id = t.id"
        "   AND r.reservation_date = ? AND r.time_slot = ?"
        "   AND r.status = 'confirmed')"
        " ORDER BY t.seats ASC, t.id ASC",
        (location_id, party_size, reservation_date, time_slot)).fetchall()


def check_availability(conn, location_id, reservation_date, time_slot,
                       party_size) -> dict:
    _validate_slot(reservation_date, time_slot)
    loc = conn.execute("SELECT * FROM locations WHERE id = ?",
                       (location_id,)).fetchone()
    if loc is None:
        raise ReservationError(f"No location with id {location_id}.")
    free = _free_tables(conn, location_id, reservation_date, time_slot, party_size)
    result = {
        "location_id": location_id, "location_name": loc["name"],
        "city": loc["city"], "area": loc["area"],
        "date": reservation_date, "time_slot": time_slot,
        "party_size": party_size, "available": bool(free),
        "free_tables_fitting_party": len(free),
    }
    if not free:
        # Offer nearby slots the same day so the agent can propose alternatives.
        result["alternative_slots"] = [
            s for s in TIME_SLOTS
            if s != time_slot
            and _free_tables(conn, location_id, reservation_date, s, party_size)
        ][:6]
    return result


def create_reservation(conn, location_id, reservation_date, time_slot,
                       party_size, guest_name, guest_phone=None) -> dict:
    """Book the smallest free table that fits the party.

    Raises ReservationError if nothing fits; sqlite3.IntegrityError from the
    UNIQUE index is translated into the same error (race-safe double-book
    protection).
    """
    _validate_slot(reservation_date, time_slot)
    if not (1 <= int(party_size) <= 20):
        raise ReservationError("Party size must be between 1 and 20.")
    if not guest_name or not str(guest_name).strip():
        raise ReservationError("A guest name is required to book.")
    loc = conn.execute("SELECT * FROM locations WHERE id = ?",
                       (location_id,)).fetchone()
    if loc is None:
        raise ReservationError(f"No location with id {location_id}.")
    free = _free_tables(conn, location_id, reservation_date, time_slot, party_size)
    if not free:
        raise ReservationError(
            f"No table for {party_size} at {loc['name']} on "
            f"{reservation_date} at {time_slot}. Try another slot or location.")
    table = free[0]
    try:
        cur = conn.execute(
            "INSERT INTO reservations (location_id, table_id, reservation_date,"
            " time_slot, party_size, guest_name, guest_phone, created_at)"
            " VALUES (?,?,?,?,?,?,?,?)",
            (location_id, table["id"], reservation_date, time_slot, party_size,
             str(guest_name).strip(), guest_phone,
             datetime.now().isoformat(timespec="seconds")))
    except sqlite3.IntegrityError:
        conn.rollback()
        raise ReservationError(
            "That table was just booked for this slot; please pick another time.")
    code = f"SY-{cur.lastrowid:06d}"
    conn.execute("UPDATE reservations SET code = ? WHERE id = ?",
                 (code, cur.lastrowid))
    conn.commit()
    return get_reservation(conn, code)


def get_reservation(conn, code) -> dict:
    row = conn.execute(
        "SELECT r.code, r.reservation_date, r.time_slot, r.party_size,"
        " r.guest_name, r.status, l.id AS location_id, l.name AS location_name,"
        " l.city, l.area, l.cuisine, t.label AS table_label"
        " FROM reservations r JOIN locations l ON l.id = r.location_id"
        " JOIN tables t ON t.id = r.table_id WHERE r.code = ?",
        (code,)).fetchone()
    if row is None:
        raise ReservationError(f"No reservation found with code {code!r}.")
    return dict(row)


def cancel_reservation(conn, code) -> dict:
    existing = get_reservation(conn, code)  # raises if unknown
    if existing["status"] == "cancelled":
        return {**existing, "note": "Already cancelled."}
    conn.execute("UPDATE reservations SET status = 'cancelled' WHERE code = ?",
                 (code,))
    conn.commit()
    return get_reservation(conn, code)
