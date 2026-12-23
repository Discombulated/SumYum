"""Scripted-conversation eval for the SumYum agent.

Runs fixed conversations against the deterministic MOCK (offline) and
scores each turn on expected substrings / database state. This measures
the tool layer, confirmation gate and mock parsing — it does NOT measure
live LLM quality. For live evaluation, point LLM_* env vars at a real
model and replace MockLLM with OpenAICompatibleClient below; the cases
and scoring stay the same.

Run:  python eval/run_eval.py     (exit code 0 only if all cases pass)
"""

import sys
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sumyum import db
from sumyum.agent import Agent
from sumyum.mock_llm import MockLLM

TOMORROW = (date.today() + timedelta(days=1)).isoformat()


def fresh_agent():
    conn = db.connect(":memory:")
    db.init_db(conn)
    return conn, Agent(conn, MockLLM())


CASES = []


def case(name):
    def deco(fn):
        CASES.append((name, fn))
        return fn
    return deco


@case("recommendation returns ranked, explained options")
def _():
    _, agent = fresh_agent()
    reply = agent.chat("Recommend Italian in Bengaluru for 4 under 2000")
    return "recommendations" in reply.lower() and "#" in reply


@case("search by city")
def _():
    _, agent = fresh_agent()
    reply = agent.chat("Search locations in Mumbai")
    return "Mumbai" in reply and "Found 6" in reply


@case("booking requires confirmation, then commits with a code")
def _():
    conn, agent = fresh_agent()
    reply = agent.chat(f"Book location 1 on {TOMORROW} at 19:00 for 4, name Asha")
    before = conn.execute("SELECT COUNT(*) FROM reservations").fetchone()[0]
    reply2 = agent.chat("yes")
    after = conn.execute("SELECT COUNT(*) FROM reservations").fetchone()[0]
    return "confirm" in reply.lower() and before == 0 and after == 1 \
        and "SY-" in reply2


@case("missing details -> abstains and asks, books nothing")
def _():
    conn, agent = fresh_agent()
    reply = agent.chat("Book a table")
    return "still need" in reply and \
        conn.execute("SELECT COUNT(*) FROM reservations").fetchone()[0] == 0


@case("availability check")
def _():
    _, agent = fresh_agent()
    reply = agent.chat(
        f"Check availability at location 1 on {TOMORROW} at 19:00 for 4")
    return "has a table" in reply


@case("cancel frees the reservation")
def _():
    conn, agent = fresh_agent()
    agent.chat(f"Book location 1 on {TOMORROW} at 19:00 for 4, name Asha")
    agent.chat("yes")
    code = conn.execute("SELECT code FROM reservations").fetchone()[0]
    reply = agent.chat(f"Cancel reservation {code}")
    status = conn.execute("SELECT status FROM reservations").fetchone()[0]
    return "cancelled" in reply and status == "cancelled"


@case("unknown reservation code errors gracefully")
def _():
    _, agent = fresh_agent()
    reply = agent.chat("Show reservation SY-999999")
    return "No reservation found" in reply


@case("mock output is labelled as mock")
def _():
    _, agent = fresh_agent()
    return "MOCK MODE" in agent.chat("Search locations in Delhi")


def main() -> int:
    passed = 0
    for name, fn in CASES:
        try:
            ok = bool(fn())
        except Exception as exc:  # report, don't crash the whole eval
            ok, name = False, f"{name} (raised {exc!r})"
        print(f"{'PASS' if ok else 'FAIL'}  {name}")
        passed += ok
    print(f"\n{passed}/{len(CASES)} eval cases passed (mock mode).")
    return 0 if passed == len(CASES) else 1


if __name__ == "__main__":
    raise SystemExit(main())
