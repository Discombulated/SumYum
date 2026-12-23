"""Conversation agent: LLM-driven tool calling with a confirmation gate.

Live path: the LLM reads the conversation, decides intent, and chooses
tools. Deterministic code here does exactly three things:
  1. validates/executes the tool calls the LLM chose (tools.dispatch),
  2. intercepts create_reservation and requires explicit user
     confirmation before anything is committed to the database,
  3. bounds the tool loop so a misbehaving model cannot spin forever.

There is no keyword/intent routing in this path. (The offline mock in
mock_llm.py is a separate, clearly-labelled deterministic fallback used
only when no LLM API key is configured.)
"""

from __future__ import annotations

import json
from datetime import date

from . import tools as tool_module

SYSTEM_PROMPT = """You are the SumYum reservation assistant for a restaurant \
chain with 60 locations across India. Today is {today}.

You help users find locations, get recommendations, check availability, and \
book, view or cancel reservations. Use the provided tools for every factual \
claim about locations, availability or reservations; never invent locations, \
ratings, prices or booking codes.

Rules:
- If the user has not given a detail needed to book (location, date, time, \
party size, name), ask for it. Never guess a date, time or party size.
- Dates must be YYYY-MM-DD, times HH:MM 24-hour between 11:00 and 22:30.
- When you have location, date, time, party size and name, call \
create_reservation; the system will ask the user to confirm before \
anything is booked. Never claim a booking is done until a tool result \
contains a reservation code.
- If a tool returns an error, explain it plainly and offer the alternatives \
the tool returned (for example other time slots).
- When recommending, mention the reasons the tool returned.
- Keep replies short and friendly. Prices are in INR (₹)."""


class Agent:
    def __init__(self, conn, llm, max_tool_rounds: int = 6):
        self.conn = conn
        self.llm = llm
        self.max_tool_rounds = max_tool_rounds
        self.messages: list[dict] = [
            {"role": "system",
             "content": SYSTEM_PROMPT.format(today=date.today().isoformat())}
        ]
        # Booking the LLM proposed but the user has not confirmed yet.
        self.pending_booking: dict | None = None

    # -- confirmation gate -------------------------------------------------
    def _is_affirmative(self, text: str) -> bool:
        # Validating a yes/no answer to our own confirmation question is
        # not intent routing: the LLM already chose the booking.
        return text.strip().lower().rstrip(".!") in {
            "yes", "y", "confirm", "confirmed", "book it", "go ahead",
            "yes please", "ok", "okay", "sure", "haan", "ha",
        }

    def _execute_pending(self) -> str:
        args = {**self.pending_booking, "confirmed": True}
        self.pending_booking = None
        result = tool_module.dispatch(self.conn, "create_reservation", args)
        self.messages.append(
            {"role": "tool", "tool_call_id": "confirmation",
             "name": "create_reservation", "content": json.dumps(result)})
        if "error" in result:
            reply = (f"Sorry, I couldn't complete that booking: "
                     f"{result['error']}")
        else:
            r = result["reservation"]
            reply = (f"Booked! {r['location_name']} ({r['area']}, {r['city']}) "
                     f"on {r['reservation_date']} at {r['time_slot']} for "
                     f"{r['party_size']} under {r['guest_name']}. "
                     f"Your reservation code is {r['code']}.")
        self.messages.append({"role": "assistant", "content": reply})
        return reply

    # -- main entry point --------------------------------------------------
    def chat(self, user_text: str) -> str:
        if self.pending_booking is not None:
            if self._is_affirmative(user_text):
                self.messages.append({"role": "user", "content": user_text})
                return self._execute_pending()
            # Anything else abandons the pending booking; the LLM re-reads
            # the conversation and decides what the user wants now.
            self.pending_booking = None

        self.messages.append({"role": "user", "content": user_text})
        for _ in range(self.max_tool_rounds):
            assistant = self.llm.complete(self.messages,
                                          tool_module.openai_tools())
            tool_calls = assistant.get("tool_calls") or []
            if not tool_calls:
                reply = assistant.get("content") or \
                    "Sorry, I didn't catch that. Could you rephrase?"
                self.messages.append({"role": "assistant", "content": reply})
                return reply

            self.messages.append({
                "role": "assistant", "content": assistant.get("content"),
                "tool_calls": [
                    {"id": c["id"], "type": "function",
                     "function": {"name": c["name"],
                                  "arguments": json.dumps(c["arguments"])}}
                    for c in tool_calls],
            })
            for call in tool_calls:
                if call["name"] == "create_reservation":
                    # Confirmation gate: the model can propose a booking but
                    # can never commit one, even if it sets confirmed=true.
                    # Only the user's explicit "yes" executes it.
                    required = ["location_id", "date", "time_slot",
                                "party_size", "guest_name"]
                    missing = [key for key in required
                               if call["arguments"].get(key) in (None, "")]
                    if missing:
                        self.messages.append(
                            {"role": "tool", "tool_call_id": call["id"],
                             "name": call["name"],
                             "content": json.dumps({
                                 "error": "missing_required_fields",
                                 "missing": missing,
                                 "instruction": "Ask the user for these details; do not propose a booking yet."
                             })})
                        continue
                    self.pending_booking = call["arguments"]
                    a = call["arguments"]
                    row = self.conn.execute(
                        "SELECT name, area, city FROM locations WHERE id = ?",
                        (a.get("location_id"),)).fetchone()
                    where = (f"{row['name']} ({row['area']}, {row['city']})"
                             if row else f"location #{a.get('location_id')}")
                    reply = (f"Just to confirm: book {where} "
                             f"on {a.get('date')} at "
                             f"{a.get('time_slot')} for {a.get('party_size')} "
                             f"under {a.get('guest_name')}? Reply 'yes' to "
                             f"confirm, or tell me what to change.")
                    self.messages.append(
                        {"role": "tool", "tool_call_id": call["id"],
                         "name": call["name"],
                         "content": json.dumps(
                             {"status": "awaiting_user_confirmation"})})
                    self.messages.append({"role": "assistant",
                                          "content": reply})
                    return reply
                result = tool_module.dispatch(self.conn, call["name"],
                                              call["arguments"])
                self.messages.append(
                    {"role": "tool", "tool_call_id": call["id"],
                     "name": call["name"], "content": json.dumps(result)})
        reply = ("I'm having trouble completing that. Could you try asking "
                 "in a simpler way?")
        self.messages.append({"role": "assistant", "content": reply})
        return reply
