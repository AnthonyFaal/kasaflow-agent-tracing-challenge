import json

import pytest

from kasaflow.privacy import safe_json, scrub, scrub_text


@pytest.mark.parametrize("raw,secret", [
    ("mail me at ama.mensah@example.com please", "ama.mensah@example.com"),
    ("call 0241234567 now", "0241234567"),
    ("call +233 24 123 4567 now", "+233 24 123 4567"),
    ("call 024-123-4567", "024-123-4567"),
    ("key gsk_abcdefghijklmnop1234 end", "gsk_abcdefghijklmnop1234"),
    ("Authorization: Bearer abc.def.ghi123456", "abc.def.ghi123456"),
    ("password=hunter2hunter2", "hunter2hunter2"),
    ("api_key: sk-ABCDEFGHIJ123456", "sk-ABCDEFGHIJ123456"),
    ("my card 4111 1111 1111 1111", "4111 1111 1111 1111"),
    ("Ghana Card GHA-123456789-0", "GHA-123456789-0"),
    ("digital address GA-123-4567", "GA-123-4567"),
    ("I live at House No. 12B, Madina", "12B"),
    ("plot 45 near the junction", "plot 45"),
    ("pin 5.60372, -0.18700 on map", "5.60372"),
    ("dsn https://0123456789abcdef0123456789abcdef@o123.ingest.sentry.io/456", "0123456789abcdef"),
])
def test_sensitive_values_are_removed(raw, secret):
    assert secret not in scrub_text(raw)


@pytest.mark.parametrize("text", [
    "How much to Madina?", "from Oyarifa to Pokuase", "GHS 35 on 2026-12-13", "Monday to Saturday, 07:00-20:00",
    "there is room for a small parcel", "Accra", "Medaase, mo yɛ adwuma bere bɛn?",
])
def test_useful_area_names_and_ordinary_text_survive(text):
    assert scrub_text(text) == text


def test_dict_keys_with_sensitive_names_are_masked_and_nested_values_scrubbed():
    cleaned = scrub({"phone": "0241234567", "pickup": "Osu", "meta": {"token": "abc", "note": "email a@b.co"}})
    assert cleaned["phone"] == "[REDACTED]" and cleaned["pickup"] == "Osu"
    assert cleaned["meta"]["token"] == "[REDACTED]" and "a@b.co" not in cleaned["meta"]["note"]


def test_safe_json_is_valid_json_and_redacted():
    out = safe_json([{"role": "user", "parts": [{"type": "text", "content": "email me kofi@example.com"}]}])
    assert "kofi@example.com" not in out and json.loads(out)[0]["role"] == "user"


def test_non_string_values_pass_through():
    assert scrub({"fee_ghs": 35, "ok": True, "none": None}) == {"fee_ghs": 35, "ok": True, "none": None}
