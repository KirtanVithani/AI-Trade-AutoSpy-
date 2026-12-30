"""Checks model output sentence by sentence against the evidence pack.

What this guarantees: every number shown either came from the pack by ID or equals a fact in
it, and every block cites evidence. What it cannot guarantee: that a cited fact truly supports
the argument built on it. The interface shows the citations so the reader can judge that.
"""
from __future__ import annotations

import json
import re

TOKEN = re.compile(r"[₹$]?\s?\[{1,2}(E\d+)\]{1,2}")
NUMBER = re.compile(r"(?<![\w.])[−-]?\d[\d,]*(?:\.\d+)?")
WORDS = {w: i for i, w in enumerate("two three four five six seven eight nine ten eleven twelve".split(), 2)}
WORD_NUM = re.compile(r"\b(" + "|".join(WORDS) + r")\b", re.I)
VAGUE_QUANT = re.compile(r"\b(twice|thrice|double[ds]?|tripled?|halved|half|quarter|dozen|hundreds?|thousands?|lakhs?|crores?|most of the time|majority)\b", re.I)
UNSEEN = re.compile(
    r"\b(news|earnings|quarterly results|institution(?:s|al)?|smart money|operators?|FIIs?|DIIs?|insiders?|order ?flow|order book|open interest|sentiment|"
    r"RBI|Fed|interest rates?|inflation|sector|support (?:level|zone)|resistance (?:level|zone)|short covering|stop hunt\w*|manipulat\w+|liquidity)\b", re.I)
FORECAST = re.compile(
    r"\b(will (?:likely |probably )?(?:rise|fall|go up|go down|rally|crash|recover|bounce|continue)|guarantee[ds]?|buy now|sell now|"
    r"(?:you should|recommend(?:ed)?(?: to)?|consider) (?:buy|sell|short|buying|selling|shorting)\b)", re.I)
# "14" in "RSI(14)" or "1-minute" describes the method, not a result.
METHOD = re.compile(r"\b\d+[- ](?:minute|min|bar|day|period)s?\b(?= (?:trend|chart|candle|EMA|SMA|timeframe|bar))|\b\d+[- ]?(?:EMA|SMA)\b|\b(?:EMA|SMA|RSI|ATR|ADX)\s?\(?\d+\)?|\b1R\b|#\d+\b")


def parse(text: str) -> dict | None:
    text = re.sub(r"<think>.*?</think>", "", text, flags=re.S).strip()
    a, b = text.find("{"), text.rfind("}")
    if a < 0 or b <= a:
        return None
    try:
        d = json.loads(text[a : b + 1])
    except ValueError:
        return None
    return d if isinstance(d, dict) else None


def _matches(raw: str, facts: list[dict]) -> bool:
    s = raw.replace(",", "").replace("−", "-").lstrip("-")
    try:
        v = float(s)
    except ValueError:
        return False
    places = len(s.partition(".")[2])
    for f in facts:
        if isinstance(f["value"], (int, float)) and not isinstance(f["value"], bool):
            if abs(round(abs(f["value"]), places) - v) < 1e-9:
                return True
        if any(n.replace(",", "") == s for n in re.findall(r"\d[\d,]*(?:\.\d+)?", f["display"])):
            return True
    return False


def check_sentence(s: str, by_id: dict[str, dict], allowed_text: str, cited: set[str] = frozenset()) -> tuple[str | None, str | None, set[str]]:
    """Returns (rendered sentence, None, ids) or (None, reason, ids)."""
    ids = set(TOKEN.findall(s))
    if bad := ids - by_id.keys():
        return None, f"refers to evidence that does not exist ({', '.join(sorted(bad))})", set()
    rest = METHOD.sub(" ", TOKEN.sub(" ", s))
    # A bare number must equal a fact this block cites. Matching the whole pack would let small
    # invented counts through by coincidence.
    facts = [by_id[i] for i in ids | (cited & by_id.keys())]
    for n in NUMBER.findall(rest):
        if not _matches(n, facts):
            return None, f"states a number that is not in its cited evidence ({n})", ids
    for w in WORD_NUM.findall(rest):
        if not _matches(str(WORDS[w.lower()]), facts):
            return None, f"states a number that is not in its cited evidence ({w})", ids
    if m := VAGUE_QUANT.search(rest):
        return None, f"makes an unverified quantity claim ({m.group(0)})", ids
    if (m := UNSEEN.search(rest)) and m.group(0).lower() not in allowed_text:
        return None, f"mentions something the data cannot show ({m.group(0)})", ids
    if m := FORECAST.search(rest):
        return None, f"gives a forecast or trade instruction ({m.group(0)})", ids
    out = TOKEN.sub(lambda m: (" " if m.group(0)[0] == " " else "") + by_id[m.group(1)]["display"], s)
    out = re.sub(r"([%Rx])\s?\1(?!\w)", r"\1", out)
    out = re.sub(r"(minutes?|hours|days|ATR|bps) \1\b", r"\1", out)
    return re.sub(r"\s+", " ", out).strip(), None, ids


def check_blocks(blocks, facts: list[dict], allowed_text: str = "") -> tuple[list[dict], list[dict]]:
    """blocks: [{title?, text, evidence?}]. Keeps verified sentences; drops the rest with a reason."""
    by_id = {f["id"]: f for f in facts}
    allowed = (allowed_text + " " + " ".join(f"{f['label']} {f['display']}" for f in facts)).lower()
    kept, rejected = [], []
    for b in blocks if isinstance(blocks, list) else []:
        if not isinstance(b, dict) or not isinstance(b.get("text"), str):
            continue
        cited = {e.strip("[]") for e in b.get("evidence") or [] if isinstance(e, str)} & by_id.keys()
        parts, used = [], set()
        for s in re.split(r"(?<=[.!?])\s+(?=[A-Z\[₹\"'])", b["text"].strip()):
            if not s:
                continue
            out, why, ids = check_sentence(s, by_id, allowed, cited)
            if out:
                parts.append(out)
                used |= ids
            else:
                rejected.append({"text": s, "reason": why})
        cited |= used
        title = b.get("title") if isinstance(b.get("title"), str) else None
        if title:
            t, why, _ = check_sentence(title, by_id, allowed, cited)
            title = t
            if why:
                rejected.append({"text": b["title"], "reason": why})
        if not parts:
            continue
        if not cited:
            rejected.append({"text": " ".join(parts), "reason": "cites no evidence"})
            continue
        kept.append({"title": title, "text": " ".join(parts), "evidence": sorted(cited, key=lambda e: int(e[1:])), "kind": b.get("kind") if b.get("kind") in ("mistake", "strength", "context", "action") else "context"})
    return kept, rejected
