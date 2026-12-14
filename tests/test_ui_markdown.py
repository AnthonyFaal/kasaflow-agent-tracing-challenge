"""Tests for the browser-side Markdown parser, run under Node (skipped if Node is absent)."""

import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

PAGE = Path(__file__).resolve().parent.parent / "kasaflow" / "static" / "index.html"
node = pytest.mark.skipif(not shutil.which("node"), reason="Node.js not installed")

DRAFT_REPLY = """Here’s your demo delivery draft:

- **Pickup:** Osu  
- **Destination:** Madina  
- **Parcel:** small parcel of books  

**Draft ID:** KF‑18784D00  
*Note: This is only a draft. No rider has been assigned, nothing has been booked, and no payment has been taken.*"""


def parse(text: str):
    source = PAGE.read_text(encoding="utf-8")
    block = re.search(r"/\*MD-START\*/(.*?)/\*MD-END\*/", source, re.S).group(1)
    script = block + f"\nconsole.log(JSON.stringify(parseMarkdown({json.dumps(text)})));"
    out = subprocess.run(["node", "-e", script], capture_output=True, text=True, check=True)
    return json.loads(out.stdout)


@node
def test_draft_reply_becomes_a_list_and_emphasis_not_raw_asterisks():
    blocks = parse(DRAFT_REPLY)
    assert [b["type"] for b in blocks] == ["p", "ul", "p"]
    items = blocks[1]["items"]
    assert [i[0] for i in items] == [{"t": "b", "v": "Pickup:"}, {"t": "b", "v": "Destination:"}, {"t": "b", "v": "Parcel:"}]
    assert items[0][1]["v"].strip() == "Osu"
    last = blocks[2]["lines"]
    assert last[0][0] == {"t": "b", "v": "Draft ID:"}
    assert last[1][0]["t"] == "i" and "No rider has been assigned" in last[1][0]["v"]
    assert "*" not in json.dumps(blocks)


@node
def test_tables_and_ordered_lists_are_parsed():
    blocks = parse("| Area | Fee |\n|---|---|\n| Madina | GHS 35 |\n\n1. First\n2. Second")
    assert blocks[0]["type"] == "table" and len(blocks[0]["rows"]) == 1
    assert blocks[0]["head"][0][0]["v"] == "Area" and blocks[0]["rows"][0][1][0]["v"] == "GHS 35"
    assert blocks[1]["type"] == "ol" and len(blocks[1]["items"]) == 2


@node
def test_html_in_model_output_stays_inert_text():
    blocks = parse("<img src=x onerror=alert(1)> and **bold**")
    tokens = blocks[0]["lines"][0]
    assert tokens[0]["t"] == "text" and "<img" in tokens[0]["v"]  # kept as literal text, rendered via textContent


def test_page_never_uses_innerhtml_with_model_data():
    assert "innerHTML" not in PAGE.read_text(encoding="utf-8")