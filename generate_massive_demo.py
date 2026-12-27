"""Write a 10,000-event batch with exactly 50 planted tracking bugs.

    python generate_massive_demo.py
"""

from __future__ import annotations

import json
import random
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DATA_DIR = ROOT / "data"
EVENT_COUNT = 10_000
BUGS_PER_KIND = 10

DICTIONARY = """\
events:
  product_viewed:
    required:
      user_id: string
      product_id: string
  add_to_cart:
    required:
      user_id: string
      product_id: string
      quantity: number
  checkout_started:
    required:
      user_id: string
      cart_value: number
  purchase:
    required:
      user_id: string
      amount: number
      currency: string
      email: string
"""

EVENTS = ("product_viewed", "add_to_cart", "checkout_started", "purchase")
CURRENCIES = ("USD", "EUR", "THB", "GBP")


def _user_id(index: int) -> str:
    return f"{index:08d}-4a2e-4b7c-8d10-{(index * 17) % 10**12:012d}"


def _valid(index: int, kind: str) -> dict:
    user_id = _user_id(index)
    if kind == "product_viewed":
        properties = {"user_id": user_id, "product_id": f"sku_{index % 240:03d}"}
    elif kind == "add_to_cart":
        properties = {
            "user_id": user_id,
            "product_id": f"sku_{index % 240:03d}",
            "quantity": (index % 4) + 1,
        }
    elif kind == "checkout_started":
        properties = {"user_id": user_id, "cart_value": 20 + (index % 90)}
    else:
        properties = {
            "user_id": user_id,
            "amount": round(12 + (index % 80) + 0.5, 2),
            "currency": CURRENCIES[index % len(CURRENCIES)],
            "email": "redacted",
        }
    return {"event": kind, "properties": properties}


def _bug(index: int, kind: str) -> dict:
    user_id = _user_id(index)
    if kind == "missing_property":
        return {
            "event": "purchase",
            "properties": {
                "user_id": user_id,
                "currency": "USD",
                "email": "redacted",
            },
        }
    if kind == "type_mismatch":
        return {
            "event": "purchase",
            "properties": {
                "user_id": user_id,
                "amount": "49.00",
                "currency": "USD",
                "email": "redacted",
            },
        }
    if kind == "pii":
        return {
            "event": "purchase",
            "properties": {
                "user_id": user_id,
                "amount": 49,
                "currency": "USD",
                "email": f"buyer{index}@example.com",
            },
        }
    if kind == "unexpected_property":
        return {
            "event": "add_to_cart",
            "properties": {
                "user_id": user_id,
                "product_id": f"sku_{index % 240:03d}",
                "quantity": 1,
                "color": "navy",
            },
        }
    return {
        "event": "legacy_page_view",
        "properties": {"user_id": user_id, "path": "/home"},
    }


def build_events() -> list[dict]:
    picker = random.Random(226)
    bug_lines = picker.sample(range(EVENT_COUNT), BUGS_PER_KIND * 5)
    kinds = (
        ["missing_property"] * BUGS_PER_KIND
        + ["type_mismatch"] * BUGS_PER_KIND
        + ["pii"] * BUGS_PER_KIND
        + ["unexpected_property"] * BUGS_PER_KIND
        + ["unknown_event"] * BUGS_PER_KIND
    )
    planted = dict(zip(bug_lines, kinds))
    events = []
    for index in range(EVENT_COUNT):
        bug = planted.get(index)
        if bug:
            events.append(_bug(index, bug))
        else:
            events.append(_valid(index, EVENTS[index % len(EVENTS)]))
    return events


def main() -> None:
    events = build_events()
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    dictionary_path = DATA_DIR / "massive_dictionary.yaml"
    events_path = DATA_DIR / "massive_events.jsonl"
    dictionary_path.write_text(DICTIONARY)
    events_path.write_text("\n".join(json.dumps(event) for event in events) + "\n")
    print(f"wrote {events_path.name} ({len(events)} events) and {dictionary_path.name}")
    print(f"planted {BUGS_PER_KIND * 5} bugs, 10 of each kind")


if __name__ == "__main__":
    main()
