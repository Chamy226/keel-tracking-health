"""Write a 50-line e-commerce batch with five planted tracking bugs.

Run from the repo root:

    .venv/bin/python data/test_dataset.py
"""

from __future__ import annotations

import json
from pathlib import Path

DATA_DIR = Path(__file__).resolve().parent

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
  purchase_completed:
    required:
      user_id: string
      total_amount: number
      currency: string
  user_signed_up:
    required:
      user_id: string
      email: string
"""

# Line numbers in the written JSONL (1-based).
BUG_LINES = {
    8: "type_mismatch",
    16: "pii",
    24: "missing_property",
    32: "unknown_property",
    40: "unknown_event",
}

PRODUCTS = [f"sku_{number:03d}" for number in range(1, 13)]
CURRENCIES = ["USD", "EUR", "THB", "GBP"]
EVENT_CYCLE = [
    "product_viewed",
    "add_to_cart",
    "checkout_started",
    "purchase_completed",
    "user_signed_up",
]


def _valid_event(index: int) -> dict:
    """One clean event. Strings never contain @, and every required field is present."""
    user_id = f"user_{index + 1:02d}"
    product_id = PRODUCTS[index % len(PRODUCTS)]
    kind = EVENT_CYCLE[index % len(EVENT_CYCLE)]
    if kind == "product_viewed":
        properties = {"user_id": user_id, "product_id": product_id}
    elif kind == "add_to_cart":
        properties = {
            "user_id": user_id,
            "product_id": product_id,
            "quantity": (index % 3) + 1,
        }
    elif kind == "checkout_started":
        properties = {"user_id": user_id, "cart_value": 25 + (index % 8) * 10}
    elif kind == "purchase_completed":
        properties = {
            "user_id": user_id,
            "total_amount": round(19.5 + index, 2),
            "currency": CURRENCIES[index % len(CURRENCIES)],
        }
    else:
        properties = {"user_id": user_id, "email": "redacted"}
    return {"event": kind, "properties": properties}


def _bug_event(index: int, bug: str) -> dict:
    user_id = f"user_{index + 1:02d}"
    if bug == "type_mismatch":
        return {
            "event": "purchase_completed",
            "properties": {
                "user_id": user_id,
                "total_amount": "149.00",
                "currency": "USD",
            },
        }
    if bug == "pii":
        return {
            "event": "user_signed_up",
            "properties": {
                "user_id": user_id,
                "email": "lina.osei@gmail.com",
            },
        }
    if bug == "missing_property":
        return {
            "event": "checkout_started",
            "properties": {"user_id": user_id},
        }
    if bug == "unknown_property":
        return {
            "event": "add_to_cart",
            "properties": {
                "user_id": user_id,
                "product_id": "sku_004",
                "quantity": 1,
                "color": "navy",
            },
        }
    return {
        "event": "legacy_page_view",
        "properties": {"user_id": user_id, "path": "/home"},
    }


def build_events() -> list[dict]:
    events = []
    for index in range(50):
        bug = BUG_LINES.get(index + 1)
        events.append(_bug_event(index, bug) if bug else _valid_event(index))
    return events


def main() -> None:
    events = build_events()
    dictionary_path = DATA_DIR / "test_dictionary.yaml"
    events_path = DATA_DIR / "test_events.jsonl"
    dictionary_path.write_text(DICTIONARY)
    events_path.write_text(
        "\n".join(json.dumps(event, ensure_ascii=False) for event in events) + "\n"
    )
    print(f"wrote {dictionary_path.name} and {events_path.name} ({len(events)} events)")
    for line_number, bug in BUG_LINES.items():
        event = events[line_number - 1]
        print(f"  line {line_number}: {bug} ({event['event']})")


if __name__ == "__main__":
    main()
