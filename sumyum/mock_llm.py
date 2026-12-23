"""Offline mock fallback — DETERMINISTIC, NOT AN LLM.

Used only when no LLM_API_KEY is configured, so the demo and tests run
offline. It pattern-matches a small set of phrasings and emits the same
tool-call shape a real model would, which exercises the identical agent
loop, tools and database. It does NOT determine intent the way the live
LLM does, understands far less language, and its replies must always be
labelled as mock output (the Streamlit UI and README do this).

Supported phrasings (examples):
  "Recommend Italian in Bengaluru for 4 under 3000"
  "Search locations in Mumbai" / "Find vegan places in Pune"
  "Book location 12 on 2026-12-27 at 19:00 for 4 under name Asha"
  "Book location 12 tomorrow at 7pm for 4, name Asha"
  "Check availability at location 12 on 2026-12-27 at 19:00 for 4"
  "Cancel reservation SY-000001" / "Show reservation SY-000001"
"""

from __future__ import annotations

import json
import re
from datetime import date, timedelta

from .db import CITY_AREAS, CUISINES

MOCK_LABEL = "MOCK MODE (deterministic offline fallback, not an LLM)"


def _parse_date(text: str) -> str | None:
    m = re.search(r"\b(\d{4}-\d{2}-\d{2})\b", text)
    if m:
        return m.group(1)
    if "tomorrow" in text:
        return (date.today() + timedelta(days=1)).isoformat()
    if "today" in text:
        return date.today().isoformat()
    return None


def _parse_time(text: str) -> str | None:
    m = re.search(r"\b(\d{1,2}):(\d{2})\s*(am|pm)?\b", text)
    if m:
        hour, minute = int(m.group(1)), int(m.group(2))
        if m.group(3) == "pm" and hour < 12:
            hour += 12
        if m.group(3) == "am" and hour == 12:
            hour = 0
        return f"{hour:02d}:{minute:02d}"
    m = re.search(r"\b(\d{1,2})\s*(am|pm)\b", text)
    if m:
        hour = int(m.group(1))
        if m.group(2) == "pm" and hour < 12:
            hour += 12
        if m.group(2) == "am" and hour == 12:
            hour = 0
        return f"{hour:02d}:00"
    return None


def _parse_party(text: str) -> int | None:
    m = re.search(r"\bfor\s+(\d{1,2})\b", text) or \
        re.search(r"\b(\d{1,2})\s+(?:people|guests|persons)\b", text)
    return int(m.group(1)) if m else None


def _tool_call(name: str, arguments: dict) -> dict:
    return {"role": "assistant", "content": None,
            "tool_calls": [{"id": "mock_call_1", "name": name,
                            "arguments": arguments}]}


def _say(text: str) -> dict:
    return {"role": "assistant", "content": text, "tool_calls": []}


class MockLLM:
    """Deterministic stand-in with the same complete() interface as the
    real client. See module docstring for the honesty constraints."""

    def complete(self, messages, tools):
        last = messages[-1]
        if last["role"] == "tool":
            return _say(self._format_tool_result(last))
        text = (last.get("content") or "").lower()
        return self._respond(text, last.get("content") or "")

    # -- formatting tool results into a reply ------------------------------
    def _format_tool_result(self, message: dict) -> str:
        try:
            result = json.loads(message["content"])
        except (json.JSONDecodeError, TypeError):
            return str(message["content"])
        if "error" in result:
            return f"[{MOCK_LABEL}] Sorry: {result['error']}"
        if "recommendations" in result:
            if not result["recommendations"]:
                return f"[{MOCK_LABEL}] No locations matched. Try another city or cuisine."
            lines = [f"[{MOCK_LABEL}] Top recommendations:"]
            for r in result["recommendations"]:
                lines.append(
                    f"- #{r['id']} {r['name']} ({r['area']}, {r['city']}) — "
                    f"{r['cuisine']}, ~₹{r['avg_cost_for_two']} for two; "
                    + "; ".join(r["reasons"]))
            lines.append("Say e.g. 'Book location 12 tomorrow at 7pm for 4, name Asha'.")
            return "\n".join(lines)
        if "locations" in result:
            if not result["locations"]:
                return f"[{MOCK_LABEL}] No locations matched that search."
            lines = [f"[{MOCK_LABEL}] Found {result['count']} location(s):"]
            for loc in result["locations"]:
                lines.append(
                    f"- #{loc['id']} {loc['name']} ({loc['area']}, {loc['city']}) "
                    f"— {loc['cuisine']}, {loc['price_band']}, "
                    f"rated {loc['rating']}/5, seats {loc['seating_capacity']}")
            return "\n".join(lines)
        if "available" in result:
            if result["available"]:
                return (f"[{MOCK_LABEL}] Yes — {result['location_name']} has a "
                        f"table for {result['party_size']} on {result['date']} "
                        f"at {result['time_slot']}.")
            alts = ", ".join(result.get("alternative_slots", [])) or "none today"
            return (f"[{MOCK_LABEL}] No table for {result['party_size']} at "
                    f"{result['location_name']} on {result['date']} at "
                    f"{result['time_slot']}. Other slots that day: {alts}.")
        if "reservation" in result:
            r = result["reservation"]
            return (f"[{MOCK_LABEL}] Reservation {r['code']}: {r['location_name']} "
                    f"({r['area']}, {r['city']}) on {r['reservation_date']} at "
                    f"{r['time_slot']} for {r['party_size']} under "
                    f"{r['guest_name']} — status: {r['status']}.")
        return f"[{MOCK_LABEL}] {json.dumps(result)}"

    # -- pattern-matched "understanding" (mock only) -----------------------
    def _respond(self, text: str, original: str) -> dict:
        code = re.search(r"\b(SY-\d{6})\b", original, re.IGNORECASE)
        if code and "cancel" in text:
            return _tool_call("cancel_reservation",
                              {"code": code.group(1).upper()})
        if code:
            return _tool_call("get_reservation",
                              {"code": code.group(1).upper()})

        location = re.search(r"location\s*#?\s*(\d+)", text)
        if "book" in text or "reserve" in text:
            name = re.search(r"(?:under(?: the)? name|name[:\s]+)\s*([A-Za-z]+)",
                             original)
            args = {
                "location_id": int(location.group(1)) if location else None,
                "date": _parse_date(text),
                "time_slot": _parse_time(text),
                "party_size": _parse_party(text),
                "guest_name": name.group(1) if name else None,
                "confirmed": False,
            }
            missing = [k for k in ("location_id", "date", "time_slot",
                                   "party_size", "guest_name")
                       if args[k] is None]
            if missing:
                pretty = {"location_id": "which location (e.g. 'location 12')",
                          "date": "the date", "time_slot": "the time",
                          "party_size": "how many people",
                          "guest_name": "the name for the booking"}
                return _say(f"[{MOCK_LABEL}] I still need: "
                            + ", ".join(pretty[m] for m in missing) + ".")
            return _tool_call("create_reservation", args)

        if "availab" in text:
            args = {"location_id": int(location.group(1)) if location else None,
                    "date": _parse_date(text), "time_slot": _parse_time(text),
                    "party_size": _parse_party(text)}
            if any(v is None for v in args.values()):
                return _say(f"[{MOCK_LABEL}] Tell me the location number, "
                            "date, time and party size to check availability.")
            return _tool_call("check_availability", args)

        city = next((c for c in CITY_AREAS if c.lower() in text), None)
        cuisine = next((c for c in CUISINES if c.lower() in text), None)
        dietary = next((d for d in ("vegan", "jain", "gluten-free", "halal",
                                    "vegetarian") if d in text), None)
        budget = re.search(r"under\s*(?:₹|rs\.?)?\s*(\d{3,5})", text)

        if any(w in text for w in ("recommend", "suggest", "best", "where")):
            return _tool_call("recommend", {
                "city": city, "cuisine": cuisine,
                "party_size": _parse_party(text),
                "max_cost_for_two": int(budget.group(1)) if budget else None,
                "dietary": dietary, "limit": 5})
        if any(w in text for w in ("search", "find", "show", "list", "location")):
            return _tool_call("search_locations", {
                "city": city, "cuisine": cuisine, "dietary": dietary,
                "limit": 10})
        return _say(
            f"[{MOCK_LABEL}] I only understand a few phrasings offline. Try: "
            "'Recommend Italian in Bengaluru for 4 under 3000', 'Search "
            "locations in Mumbai', or 'Book location 12 tomorrow at 7pm "
            "for 4, name Asha'. Set LLM_API_KEY for the real LLM agent.")
