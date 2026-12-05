"""State, evidence validation and deterministic comparison for LeaseMate."""
from __future__ import annotations
import hashlib
import json
import math
import re
import sqlite3
import threading
from functools import wraps
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4


def now():
    return datetime.now(timezone.utc).isoformat()


def normalized(text):
    return " ".join(str(text).split()).casefold()


def clean_prompt(text, address):
    return re.sub(r"<?@" + re.escape(address) + r">?\s*", "", text).strip()


def positive_money(value):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or not 0 < value < 1000000:
        raise ValueError("Rent/budget must be a positive finite number below 1000000")
    return round(value, 2)


def synchronized(method):
    @wraps(method)
    def wrapped(self, *args, **kwargs):
        with self.lock:
            return method(self, *args, **kwargs)
    return wrapped


class Store:
    def __init__(self, directory):
        self.root = Path(directory)
        self.root.mkdir(parents=True, exist_ok=True)
        self.lock = threading.RLock()
        self.db = sqlite3.connect(self.root / "leasemate.sqlite3", check_same_thread=False)
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.execute("CREATE TABLE IF NOT EXISTS cases (owner TEXT PRIMARY KEY, data TEXT NOT NULL)")
        self.db.execute("CREATE TABLE IF NOT EXISTS events (owner TEXT, time TEXT, tool TEXT, status TEXT, details TEXT)")
        self.db.commit()

    @synchronized
    def load(self, owner):
        row = self.db.execute("SELECT data FROM cases WHERE owner=?", (owner,)).fetchone()
        if row:
            return json.loads(row[0])
        return {"case_id": uuid4().hex[:12], "revision": 0, "updated": now(),
                "preferences": {"city": "San Jose", "max_rent": None, "visual": [], "lease": []},
                "listings": {}, "active_listing": None, "history": [], "seen_messages": [], "last_summary": ""}

    @synchronized
    def save(self, owner, case, changed=False):
        if changed:
            case["revision"] += 1
            case["last_summary"] = ""
        case["updated"] = now()
        self.db.execute("INSERT OR REPLACE INTO cases VALUES (?,?)", (owner, json.dumps(case)))
        self.db.commit()

    @synchronized
    def event(self, owner, tool, status, details):
        # Store results/identifiers, never API keys, signed URLs, file bytes or full prompts.
        self.db.execute("INSERT INTO events VALUES (?,?,?,?,?)", (owner, now(), tool, status, json.dumps(details)))
        self.db.commit()

    @synchronized
    def events(self, owner):
        rows = self.db.execute("SELECT time,tool,status,details FROM events WHERE owner=? ORDER BY rowid DESC LIMIT 20", (owner,)).fetchall()
        return [{"time": r[0], "tool": r[1], "status": r[2], "details": json.loads(r[3])} for r in rows]

    @synchronized
    def folder(self, owner):
        path = self.root / "uploads" / hashlib.sha256(owner.encode()).hexdigest()
        path.mkdir(parents=True, exist_ok=True)
        return path

    @synchronized
    def remember(self, owner, user, assistant):
        case = self.load(owner)
        # Bounded private chat memory. Never include it in public profile/status.
        case["history"] = (case.get("history", []) + [
            {"role": "user", "content": user[:600]},
            {"role": "assistant", "content": assistant[:1000]}])[-12:]
        self.save(owner, case)

    @synchronized
    def forget_chat(self, owner):
        case = self.load(owner)
        case["history"] = []
        self.save(owner, case)

    @synchronized
    def set_preferences(self, owner, changes):
        if not isinstance(changes, dict) or set(changes) - {"city", "max_rent", "visual", "lease"}:
            raise ValueError("Allowed preferences: city, max_rent, visual, lease")
        case = self.load(owner)
        updates = dict(changes)
        if "max_rent" in updates:
            updates["max_rent"] = None if updates["max_rent"] is None else positive_money(updates["max_rent"])
        if "city" in updates and (not isinstance(updates["city"], str) or not 1 <= len(updates["city"]) <= 100):
            raise ValueError("City must be 1–100 characters")
        for group in ("visual", "lease"):
            if group not in updates:
                continue
            if not isinstance(updates[group], list) or len(updates[group]) > 5:
                raise ValueError("At most five criteria per group")
            for criterion in updates[group]:
                if not isinstance(criterion, dict) or set(criterion) != {"text", "importance"}:
                    raise ValueError("Each criterion needs text and importance")
                if not isinstance(criterion["text"], str) or not 1 <= len(criterion["text"]) <= 200:
                    raise ValueError("Criterion must be 1–200 characters")
                if criterion["importance"] not in {"preferred", "required"}:
                    raise ValueError("Importance must be preferred or required")
        case["preferences"].update(updates)
        # Existing reports remain as source history, but only exact matching criteria
        # qualify as current evidence. A new preference is never inferred from old work.
        self.save(owner, case, changed=True)
        self.event(owner, "set_preferences", "complete", {"fields": list(updates), "revision": case["revision"]})
        return case["preferences"]

    @synchronized
    def add_listing(self, owner, title, city=None, monthly_rent=None, source_url=None, source="user"):
        if not isinstance(title, str) or not 1 <= len(title) <= 300:
            raise ValueError("Listing title must be 1–300 characters")
        if source_url is not None and (not isinstance(source_url, str) or not source_url.startswith("https://")):
            raise ValueError("Source URL must use HTTPS")
        if monthly_rent is not None:
            monthly_rent = positive_money(monthly_rent)
        case = self.load(owner)
        if len(case["listings"]) >= 12:
            raise ValueError("This case already contains twelve listings")
        listing_id = f"L{len(case['listings']) + 1}"
        case["listings"][listing_id] = {
            "id": listing_id, "title": title, "city": city, "monthly_rent": monthly_rent,
            "source": source, "source_url": source_url, "retrieved": now(),
            "photos": [], "lease": None, "scout": [], "trace": [], "warnings": []}
        case["active_listing"] = listing_id
        self.save(owner, case, changed=True)
        self.event(owner, "add_listing", "complete", {"listing_id": listing_id, "source": source})
        return case["listings"][listing_id]

    @synchronized
    def select(self, owner, listing_id):
        case = self.load(owner)
        if listing_id not in case["listings"]:
            raise ValueError("Unknown listing ID")
        case["active_listing"] = listing_id
        self.save(owner, case)
        return listing_id

    @synchronized
    def listing(self, owner, listing_id=None):
        case = self.load(owner)
        listing_id = listing_id or case["active_listing"]
        if listing_id not in case["listings"]:
            raise ValueError("Add/select a listing first, for example: /add Campus room | 1200 | San Jose")
        return case, case["listings"][listing_id]

    @synchronized
    def update_listing(self, owner, listing):
        case = self.load(owner)
        if listing["id"] not in case["listings"]:
            raise ValueError("Unknown listing")
        case["listings"][listing["id"]] = listing
        self.save(owner, case, changed=True)

    @synchronized
    def compare(self, owner):
        case = self.load(owner)
        prefs = case["preferences"]
        shortlist, excluded = [], []
        seen_properties=set()
        for listing in case["listings"].values():
            if listing.get("source_url") and listing.get("address"):
                from urllib.parse import urlparse
                property_key=(urlparse(listing["source_url"]).hostname,json.dumps(listing["address"],sort_keys=True),listing["monthly_rent"])
                if property_key in seen_properties:continue
                seen_properties.add(property_key)
            checks, reasons, bonus = [], [], 0
            for criterion in [*prefs["visual"], *prefs["lease"]]:
                candidates = [x for x in listing["scout"] + listing["trace"] if normalized(x.get("criterion")) == normalized(criterion["text"])]
                statuses = {x["status"] for x in candidates}
                status = next(iter(statuses)) if len(statuses) == 1 else "unknown"
                checks.append({**criterion, "status": status, "evidence": candidates,
                               "conflict": len(statuses) > 1})
                if criterion["importance"] == "required" and status == "not_met":
                    reasons.append(criterion["text"])
                if status == "met":
                    bonus += 1
            rent = listing["monthly_rent"]
            if prefs["max_rent"] is not None and rent is not None and rent > prefs["max_rent"]:
                reasons.append("Over budget")
            if listing["city"] and normalized(listing["city"]) != normalized(prefs["city"]):
                reasons.append("Different city")
            item = {"id": listing["id"], "title": listing["title"], "monthly_rent": rent,
                    "source": listing["source"], "source_url": listing["source_url"],
                    "checks": checks, "excluded_for": reasons,
                    "unknowns": [x["text"] for x in checks if x["status"] == "unknown"],
                    "budget_unverified": prefs["max_rent"] is not None and rent is None,
                    "city_unverified": not bool(listing["city"]), "matches": bonus,
                    "warnings": listing["warnings"]}
            (excluded if reasons else shortlist).append(item)
        shortlist.sort(key=lambda x: (-x["matches"], x["monthly_rent"] if x["monthly_rent"] is not None else math.inf))
        result = {"revision": case["revision"], "preferences": prefs, "shortlist": shortlist, "excluded": excluded,
                  "notice": "Unknown evidence is not a pass. Photo results concern appearance, not dimensions or safety. Listing availability is not verified."}
        self.event(owner, "compare_listings", "complete", {"included": len(shortlist), "excluded": len(excluded)})
        return result

    @synchronized
    def public_state(self, owner):
        case = self.load(owner)
        return {"case_id": case["case_id"], "revision": case["revision"], "preferences": case["preferences"],
                "active_listing": case["active_listing"],
                "listings": [{"id": x["id"], "title": x["title"], "monthly_rent": x["monthly_rent"],
                    "photos": len(x["photos"]), "lease_received": bool(x["lease"]), "warnings": x["warnings"]}
                    for x in case["listings"].values()], "events": self.events(owner)}


def validate_scout(report, photo_ids, criteria):
    if not isinstance(report, dict) or not isinstance(report.get("findings"), list):
        raise ValueError("Scout returned invalid JSON")
    allowed = {normalized(x["text"]): x["text"] for x in criteria}
    checked = []
    for finding in report["findings"]:
        if not isinstance(finding, dict) or normalized(finding.get("criterion")) not in allowed:
            raise ValueError("Scout returned an unrequested criterion")
        if finding.get("status") not in {"met", "not_met", "unknown"}:
            raise ValueError("Invalid Scout status")
        refs = finding.get("photo_ids")
        if not isinstance(refs, list) or not refs or any(x not in photo_ids for x in refs):
            raise ValueError("Scout cited an unavailable photo")
        if not isinstance(finding.get("observation"), str) or not isinstance(finding.get("uncertainty"), str):
            raise ValueError("Scout must provide observation and uncertainty")
        checked.append({"criterion": allowed[normalized(finding["criterion"])], "status": finding["status"],
                        "photo_ids": refs, "observation": finding["observation"], "uncertainty": finding["uncertainty"]})
    return checked


def validate_trace(report, pages, criteria):
    if not isinstance(report, dict) or not isinstance(report.get("findings"), list):
        raise ValueError("Trace returned invalid JSON")
    allowed = {normalized(x["text"]): x["text"] for x in criteria}
    sources = {p["page"]: normalized(p["text"]) for p in pages}
    checked, rejected = [], []
    for item in report["findings"]:
        if not isinstance(item, dict) or normalized(item.get("criterion")) not in allowed:
            rejected.append("Unrequested criterion")
            continue
        page, quote = item.get("page"), item.get("quote", "")
        status = item.get("status")
        if status not in {"met", "not_met", "unknown"}:
            rejected.append("Invalid status")
            continue
        if status == "unknown":
            checked.append({"criterion": allowed[normalized(item["criterion"])], "status": "unknown",
                            "page": None, "quote": "", "interpretation": str(item.get("interpretation", "No evidence found"))[:1200]})
            continue
        if isinstance(page, bool) or not isinstance(page, int) or page not in sources or not isinstance(quote, str) or len(normalized(quote)) < 12 or normalized(quote) not in sources[page]:
            rejected.append("Rejected unverified page/quotation")
            continue
        checked.append({"criterion": allowed[normalized(item["criterion"])], "status": status,
                        "page": page, "quote": quote, "interpretation": str(item.get("interpretation", ""))[:1200]})
    return checked, rejected


def render_comparison(result):
    lines = [f"LeaseMate comparison - revision {result['revision']}"]
    if not result["shortlist"]:
        lines.append("No current candidate meets the known filters. Unknowns still need verification.")
    for rank, item in enumerate(result["shortlist"], 1):
        rent = "monthly rent unknown" if item["monthly_rent"] is None else f"${item['monthly_rent']:,.2f}/month"
        lines.append(f"{rank}. {item['id']} - {item['title']}: {rent} [source: {item['source']}]")
        if item["source_url"]:
            lines.append(item["source_url"])
        for check in item["checks"]:
            lines.append(f"  {check['status'].upper()}: {check['text']}")
            for evidence in check["evidence"]:
                if evidence.get("photo_ids"):
                    lines.append(f"    Photos {', '.join(evidence['photo_ids'])}: {evidence['observation']} Uncertainty: {evidence['uncertainty']}")
                elif evidence.get("page"):
                    lines.append(f"    PDF page {evidence['page']}: {evidence['quote']} Interpretation: {evidence['interpretation']}")
        if item["budget_unverified"]:
            lines.append("  Budget fit UNKNOWN: source did not establish monthly rent.")
    for item in result["excluded"]:
        lines.append(f"Excluded {item['id']}: {', '.join(item['excluded_for'])}")
    lines.append(result["notice"])
    return "\n".join(lines)
