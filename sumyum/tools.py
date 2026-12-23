"""Tool definitions and dispatch, built from scratch (no LangChain).

The same JSON-Schema definitions are used three ways:
  1. sent to the LLM as OpenAI-compatible `tools` in live mode,
  2. returned by the MCP-compatible server's `tools/list`,
  3. dispatched here after argument validation.

Deterministic code in this module only *validates* arguments and executes
the tool the LLM chose. It never decides user intent.
"""

from __future__ import annotations

from . import db

TOOL_DEFINITIONS = [
    {
        "name": "search_locations",
        "description": "Search SumYum locations by city, area, cuisine, "
                       "price band, dietary option or minimum rating.",
        "input_schema": {
            "type": "object",
            "properties": {
                "city": {"type": "string", "description": "e.g. Bengaluru"},
                "area": {"type": "string", "description": "e.g. Indiranagar"},
                "cuisine": {"type": "string", "description": "e.g. Italian"},
                "price_band": {"type": "string",
                               "enum": ["budget", "mid", "premium"]},
                "dietary": {"type": "string",
                            "description": "vegetarian, vegan, jain, "
                                           "gluten-free or halal"},
                "min_rating": {"type": "number"},
                "limit": {"type": "integer", "default": 10},
            },
        },
    },
    {
        "name": "recommend",
        "description": "Recommend locations ranked by cuisine/area match, "
                       "budget, rating and whether they can seat the party. "
                       "Each result includes human-readable reasons.",
        "input_schema": {
            "type": "object",
            "properties": {
                "city": {"type": "string"},
                "area": {"type": "string"},
                "cuisine": {"type": "string"},
                "party_size": {"type": "integer"},
                "max_cost_for_two": {"type": "integer",
                                     "description": "Budget in INR for two"},
                "dietary": {"type": "string"},
                "limit": {"type": "integer", "default": 5},
            },
        },
    },
    {
        "name": "check_availability",
        "description": "Check whether a location has a free table for a "
                       "party on a date (YYYY-MM-DD) at a time slot "
                       "(HH:MM 24h, 11:00-22:30 every 30 min).",
        "input_schema": {
            "type": "object",
            "properties": {
                "location_id": {"type": "integer"},
                "date": {"type": "string", "description": "YYYY-MM-DD"},
                "time_slot": {"type": "string", "description": "HH:MM 24h"},
                "party_size": {"type": "integer"},
            },
            "required": ["location_id", "date", "time_slot", "party_size"],
        },
    },
    {
        "name": "create_reservation",
        "description": "Create a reservation. Only call after the user has "
                       "explicitly confirmed the location, date, time, "
                       "party size and name; the server rejects calls "
                       "without confirmed=true.",
        "input_schema": {
            "type": "object",
            "properties": {
                "location_id": {"type": "integer"},
                "date": {"type": "string", "description": "YYYY-MM-DD"},
                "time_slot": {"type": "string", "description": "HH:MM 24h"},
                "party_size": {"type": "integer"},
                "guest_name": {"type": "string"},
                "guest_phone": {"type": "string"},
                "confirmed": {"type": "boolean",
                              "description": "true only after explicit "
                                             "user confirmation"},
            },
            "required": ["location_id", "date", "time_slot", "party_size",
                         "guest_name", "confirmed"],
        },
    },
    {
        "name": "cancel_reservation",
        "description": "Cancel a reservation by its code (e.g. SY-000001).",
        "input_schema": {
            "type": "object",
            "properties": {"code": {"type": "string"}},
            "required": ["code"],
        },
    },
    {
        "name": "get_reservation",
        "description": "Look up a reservation by its code (e.g. SY-000001).",
        "input_schema": {
            "type": "object",
            "properties": {"code": {"type": "string"}},
            "required": ["code"],
        },
    },
]

TOOL_NAMES = [t["name"] for t in TOOL_DEFINITIONS]


def openai_tools() -> list[dict]:
    """Convert definitions to the OpenAI-compatible function-calling shape."""
    return [
        {"type": "function",
         "function": {"name": t["name"], "description": t["description"],
                      "parameters": t["input_schema"]}}
        for t in TOOL_DEFINITIONS
    ]


def _require(args: dict, fields: list[str]) -> str | None:
    missing = [f for f in fields if args.get(f) in (None, "")]
    if missing:
        return (f"Missing required argument(s): {', '.join(missing)}. "
                "Ask the user for the missing detail instead of guessing.")
    return None


def dispatch(conn, name: str, args: dict) -> dict:
    """Execute one tool call. Always returns a JSON-serialisable dict;
    errors come back as {"error": ...} so the LLM can recover by asking
    the user, rather than crashing the conversation."""
    if not isinstance(args, dict):
        return {"error": "Tool arguments must be a JSON object."}
    try:
        if name == "search_locations":
            results = db.search_locations(
                conn, city=args.get("city"), area=args.get("area"),
                cuisine=args.get("cuisine"), price_band=args.get("price_band"),
                dietary=args.get("dietary"), min_rating=args.get("min_rating"),
                limit=args.get("limit", 10))
            return {"count": len(results), "locations": results}

        if name == "recommend":
            results = db.recommend(
                conn, city=args.get("city"), area=args.get("area"),
                cuisine=args.get("cuisine"), party_size=args.get("party_size"),
                max_cost_for_two=args.get("max_cost_for_two"),
                dietary=args.get("dietary"), limit=args.get("limit", 5))
            return {"count": len(results), "recommendations": results}

        if name == "check_availability":
            if err := _require(args, ["location_id", "date", "time_slot",
                                      "party_size"]):
                return {"error": err}
            return db.check_availability(
                conn, int(args["location_id"]), args["date"],
                args["time_slot"], int(args["party_size"]))

        if name == "create_reservation":
            if err := _require(args, ["location_id", "date", "time_slot",
                                      "party_size", "guest_name"]):
                return {"error": err}
            if args.get("confirmed") is not True:
                return {"error": "confirmation_required",
                        "detail": "Summarise the booking and get explicit "
                                  "user confirmation before booking."}
            reservation = db.create_reservation(
                conn, int(args["location_id"]), args["date"], args["time_slot"],
                int(args["party_size"]), args["guest_name"],
                args.get("guest_phone"))
            return {"booked": True, "reservation": reservation}

        if name == "cancel_reservation":
            if err := _require(args, ["code"]):
                return {"error": err}
            return {"cancelled": True,
                    "reservation": db.cancel_reservation(conn, args["code"])}

        if name == "get_reservation":
            if err := _require(args, ["code"]):
                return {"error": err}
            return {"reservation": db.get_reservation(conn, args["code"])}

        return {"error": f"Unknown tool {name!r}. Available: {TOOL_NAMES}"}
    except db.ReservationError as exc:
        return {"error": str(exc)}
    except (TypeError, ValueError) as exc:
        return {"error": f"Invalid argument: {exc}"}
