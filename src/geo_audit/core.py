"""Core audit logic: profile loading, buyer questions, HTML checks, scoring.

Everything in this module runs offline on data the operator supplies:
a public business profile (JSON) plus optional local copies of the public
homepage HTML, robots.txt, and llms.txt. No network access happens here.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlparse

# Keys that must never appear in a profile: this tool is for public data only.
FORBIDDEN_KEY_PARTS = (
    "password", "api_key", "apikey", "secret", "token", "private",
    "customer_data", "client_data", "ktp", "nik", "bank_account",
)


@dataclass
class BusinessProfile:
    name: str
    website: str
    location: str = ""
    description: str = ""
    services: list[str] = field(default_factory=list)
    audience: str = ""
    languages: list[str] = field(default_factory=lambda: ["id", "en"])
    faq: list[dict] = field(default_factory=list)
    same_as: list[str] = field(default_factory=list)
    contact_public: dict = field(default_factory=dict)

    @property
    def domain(self) -> str:
        return urlparse(self.website).netloc.lower()


def _check_forbidden(obj, path: str = "") -> None:
    if isinstance(obj, dict):
        for key, value in obj.items():
            lowered = str(key).lower()
            if any(part in lowered for part in FORBIDDEN_KEY_PARTS):
                raise ValueError(
                    f"Refusing profile: key '{path}{key}' looks like private/secret data. "
                    "This tool audits public business information only."
                )
            _check_forbidden(value, path + str(key) + ".")
    elif isinstance(obj, list):
        for item in obj:
            _check_forbidden(item, path)


def load_profile(path: str | Path) -> BusinessProfile:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError("Profile JSON must be an object.")
    _check_forbidden(data)
    name = str(data.get("name", "")).strip()
    website = str(data.get("website", "")).strip()
    services = [str(s).strip() for s in data.get("services", []) if str(s).strip()]
    if not name:
        raise ValueError("Profile requires a non-empty 'name'.")
    parsed = urlparse(website)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise ValueError("Profile requires a valid http(s) 'website' URL.")
    if not services:
        raise ValueError("Profile requires at least one entry in 'services'.")
    return BusinessProfile(
        name=name,
        website=website,
        location=str(data.get("location", "")).strip(),
        description=str(data.get("description", "")).strip(),
        services=services,
        audience=str(data.get("audience", "")).strip(),
        languages=[str(x) for x in data.get("languages", ["id", "en"])],
        faq=[f for f in data.get("faq", []) if isinstance(f, dict)],
        same_as=[str(x) for x in data.get("same_as", [])],
        contact_public=dict(data.get("contact_public", {})),
    )


def generate_questions(profile: BusinessProfile) -> list[dict]:
    """Return exactly 20 deterministic buyer questions: 10 Indonesian, 10 English."""
    svc = profile.services
    s0 = svc[0]
    s1 = svc[1] if len(svc) > 1 else svc[0]
    s2 = svc[2] if len(svc) > 2 else svc[0]
    loc = profile.location or "Indonesia"
    name = profile.name
    audience = profile.audience or "pelanggan"
    audience_en = profile.audience or "customers"

    id_questions = [
        f"Apa {s0} terbaik di {loc}?",
        f"Berapa harga {s0} di {name}?",
        f"Apakah {name} melayani {s1} untuk {audience}?",
        f"Di mana lokasi {name} dan jam bukanya?",
        f"Bagaimana cara memesan {s0} dari {name}?",
        f"Apa keunggulan {name} dibanding penyedia {s0} lain di {loc}?",
        f"Apakah {name} menyediakan {s2}?",
        f"Bagaimana ulasan pelanggan tentang {name}?",
        f"Apakah {name} bisa melayani pesanan online atau pengiriman?",
        f"Kontak apa yang bisa dihubungi untuk bertanya tentang {s1} di {name}?",
    ]
    en_questions = [
        f"What is the best {s0} in {loc}?",
        f"How much does {s0} cost at {name}?",
        f"Does {name} offer {s1} for {audience_en}?",
        f"Where is {name} located and what are its opening hours?",
        f"How can I order {s0} from {name}?",
        f"Why choose {name} over other {s0} providers in {loc}?",
        f"Does {name} provide {s2}?",
        f"What do customers say about {name} in reviews?",
        f"Can I order online or get delivery from {name}?",
        f"How do I contact {name} to ask about {s1}?",
    ]
    questions = [{"lang": "id", "question": q} for q in id_questions]
    questions += [{"lang": "en", "question": q} for q in en_questions]
    # Deterministic templates can collide when a business has one service;
    # de-duplicate while preserving order, then top up with numbered variants.
    seen: set[str] = set()
    unique: list[dict] = []
    for item in questions:
        if item["question"] not in seen:
            seen.add(item["question"])
            unique.append(item)
    n = 2
    while len(unique) < 20:
        candidate = {"lang": "id", "question": f"Apa saja pilihan {s0} ke-{n} di {name}, {loc}?"}
        if candidate["question"] not in seen:
            seen.add(candidate["question"])
            unique.append(candidate)
        n += 1
    return unique[:20]


class _PageParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.title = ""
        self.meta_description = ""
        self.canonical = ""
        self.headings: list[str] = []
        self.text_parts: list[str] = []
        self.json_ld: list[str] = []
        self._capture: str | None = None
        self._in_json_ld = False

    def handle_starttag(self, tag, attrs):
        attr = dict(attrs)
        if tag == "title":
            self._capture = "title"
        elif tag in ("h1", "h2", "h3"):
            self._capture = "heading"
        elif tag == "meta" and attr.get("name", "").lower() == "description":
            self.meta_description = attr.get("content", "").strip()
        elif tag == "link" and attr.get("rel", "").lower() == "canonical":
            self.canonical = attr.get("href", "").strip()
        elif tag == "script" and attr.get("type", "").lower() == "application/ld+json":
            self._in_json_ld = True
            self._capture = "jsonld"

    def handle_endtag(self, tag):
        if tag in ("title", "h1", "h2", "h3", "script"):
            self._capture = None
            self._in_json_ld = False

    def handle_data(self, data):
        text = data.strip()
        if not text:
            return
        if self._capture == "title":
            self.title += text
        elif self._capture == "heading":
            self.headings.append(text)
        elif self._capture == "jsonld":
            self.json_ld.append(text)
        else:
            self.text_parts.append(text)


def _schema_types(json_ld_blocks: list[str]) -> set[str]:
    types: set[str] = set()

    def walk(node):
        if isinstance(node, dict):
            raw = node.get("@type")
            if isinstance(raw, str):
                types.add(raw)
            elif isinstance(raw, list):
                types.update(str(x) for x in raw)
            for value in node.values():
                walk(value)
        elif isinstance(node, list):
            for item in node:
                walk(item)

    for block in json_ld_blocks:
        try:
            walk(json.loads(block))
        except (ValueError, TypeError):
            continue
    return types


def _robots_allows_ai(robots_text: str) -> tuple[bool, str]:
    """Conservative robots check: does any relevant agent block the whole site?"""
    agents_of_interest = {"*", "gptbot", "chatgpt-user", "perplexitybot", "claudebot", "google-extended"}
    current_agents: list[str] = []
    blocked: list[str] = []
    for raw_line in robots_text.splitlines():
        line = raw_line.split("#", 1)[0].strip()
        if not line or ":" not in line:
            continue
        key, value = [part.strip() for part in line.split(":", 1)]
        key = key.lower()
        if key == "user-agent":
            current_agents = [value.lower()]
        elif key == "disallow" and value == "/":
            for agent in current_agents:
                if agent in agents_of_interest:
                    blocked.append(agent)
    if blocked:
        return False, "robots.txt blocks the whole site for: " + ", ".join(sorted(set(blocked)))
    return True, "robots.txt does not block the whole site for common AI/search agents."


def _norm(text: str) -> str:
    return re.sub(r"\s+", " ", text.lower()).strip()


@dataclass
class Finding:
    category: str
    status: str  # pass | warn | fail
    points: float
    max_points: float
    evidence: str
    recommendation: str = ""

    def as_dict(self) -> dict:
        return {
            "category": self.category,
            "status": self.status,
            "points": round(self.points, 2),
            "max_points": self.max_points,
            "evidence": self.evidence,
            "recommendation": self.recommendation,
        }


def audit_profile(
    profile: BusinessProfile,
    html: str = "",
    robots_text: str | None = None,
    llms_text: str | None = None,
) -> dict:
    """Score public-profile completeness out of 100 with transparent evidence."""
    parser = _PageParser()
    if html:
        parser.feed(html)
    page_text = _norm(" ".join([parser.title, parser.meta_description] + parser.headings + parser.text_parts))
    schema = _schema_types(parser.json_ld)
    findings: list[Finding] = []

    # --- Entity clarity (20) ---
    name_visible = _norm(profile.name) in page_text if html else False
    findings.append(Finding(
        "entity", "pass" if name_visible else "fail", 5 if name_visible else 0, 5,
        f"Business name '{profile.name}' {'found' if name_visible else 'not found'} in page title/headings/text."
        if html else "No homepage HTML supplied; name visibility not checked.",
        "" if name_visible else "Put the exact business name in the homepage title and H1.",
    ))
    desc_ok = len(parser.meta_description) >= 50 or len(profile.description) >= 50
    findings.append(Finding(
        "entity", "pass" if desc_ok else "warn", 5 if desc_ok else 2, 5,
        f"Meta description length {len(parser.meta_description)} chars; profile description length {len(profile.description)} chars.",
        "" if desc_ok else "Write a 120-160 character description naming the business, service, and location.",
    ))
    loc_ok = bool(profile.location) and (not html or _norm(profile.location.split(",")[0]) in page_text)
    findings.append(Finding(
        "entity", "pass" if loc_ok else "warn", 5 if loc_ok else 1, 5,
        f"Location '{profile.location or '(empty)'}' {'appears on page' if loc_ok and html else 'declared in profile only' if profile.location else 'missing'}.",
        "" if loc_ok else "State city/area served on the homepage and in LocalBusiness schema.",
    ))
    canonical_domain = urlparse(parser.canonical).netloc.lower() if parser.canonical else ""
    canon_ok = bool(canonical_domain) and canonical_domain == profile.domain
    findings.append(Finding(
        "entity", "pass" if canon_ok else "warn", 5 if canon_ok else 1, 5,
        f"Canonical URL: {parser.canonical or '(none)'}; profile domain: {profile.domain}.",
        "" if canon_ok else "Add a self-referencing canonical URL matching the public domain.",
    ))

    # --- Services (20) ---
    count = len(profile.services)
    svc_points = 10 if count >= 3 else 6 if count == 2 else 3
    findings.append(Finding(
        "services", "pass" if count >= 3 else "warn", svc_points, 10,
        f"{count} service(s) declared: {', '.join(profile.services)}.",
        "" if count >= 3 else "List at least three concrete services with buyer-facing names.",
    ))
    if html:
        mentioned = [s for s in profile.services if _norm(s) in page_text]
        mention_points = round(10 * len(mentioned) / max(count, 1), 2)
        findings.append(Finding(
            "services", "pass" if len(mentioned) == count else "warn", mention_points, 10,
            f"Services named on homepage: {len(mentioned)}/{count} ({', '.join(mentioned) or 'none'}).",
            "" if len(mentioned) == count else "Name every core service in homepage headings or body text, not only in images.",
        ))
    else:
        findings.append(Finding(
            "services", "warn", 0, 10,
            "No homepage HTML supplied; service visibility not checked.",
            "Re-run with --html pointing to a saved copy of the public homepage.",
        ))

    # --- FAQ (15) ---
    faq_count = len([f for f in profile.faq if f.get("question") and f.get("answer")])
    findings.append(Finding(
        "faq", "pass" if faq_count >= 3 else "warn", 7 if faq_count >= 3 else 3 if faq_count else 0, 7,
        f"{faq_count} complete FAQ pair(s) in profile.",
        "" if faq_count >= 3 else "Publish at least three buyer FAQs: price, location/hours, how to order.",
    ))
    faq_schema = "FAQPage" in schema
    faq_heading = any("faq" in _norm(h) or "tanya" in _norm(h) or "pertanyaan" in _norm(h) for h in parser.headings)
    faq_visible = faq_schema or faq_heading
    findings.append(Finding(
        "faq", "pass" if faq_visible else "fail", 8 if faq_visible else 0, 8,
        f"FAQPage schema: {'yes' if faq_schema else 'no'}; FAQ heading: {'yes' if faq_heading else 'no'}.",
        "" if faq_visible else "Add a visible FAQ section and matching FAQPage JSON-LD (answers must match the page).",
    ))

    # --- Schema (20) ---
    org_types = {"Organization", "LocalBusiness", "Store", "Restaurant", "ProfessionalService"}
    org_ok = bool(schema & org_types)
    findings.append(Finding(
        "schema", "pass" if org_ok else "fail", 10 if org_ok else 0, 10,
        f"JSON-LD types found: {', '.join(sorted(schema)) or '(none)'}.",
        "" if org_ok else "Add Organization or LocalBusiness JSON-LD with name, url, address area, and sameAs links.",
    ))
    website_ok = "WebSite" in schema
    findings.append(Finding(
        "schema", "pass" if website_ok else "warn", 5 if website_ok else 0, 5,
        f"WebSite schema: {'yes' if website_ok else 'no'}.",
        "" if website_ok else "Add WebSite JSON-LD so engines can tie pages to one entity.",
    ))
    service_schema = bool(schema & {"Service", "Product", "Offer", "FAQPage"})
    findings.append(Finding(
        "schema", "pass" if service_schema else "warn", 5 if service_schema else 0, 5,
        f"Service/Product/Offer/FAQPage schema: {'yes' if service_schema else 'no'}.",
        "" if service_schema else "Mark up services or FAQs with Service/FAQPage schema using only true, visible facts.",
    ))

    # --- AI crawler readiness (15) ---
    llms_ok = bool(llms_text and llms_text.strip())
    findings.append(Finding(
        "ai_readiness", "pass" if llms_ok else "warn", 7 if llms_ok else 0, 7,
        "llms.txt supplied and non-empty." if llms_ok else "No llms.txt supplied.",
        "" if llms_ok else "Publish /llms.txt summarizing the business and linking key public pages (draft included in this report).",
    ))
    if robots_text is None:
        findings.append(Finding(
            "ai_readiness", "warn", 0, 8,
            "No robots.txt supplied; crawler access not checked.",
            "Re-run with --robots pointing to a saved copy of the public robots.txt.",
        ))
    else:
        allowed, evidence = _robots_allows_ai(robots_text)
        findings.append(Finding(
            "ai_readiness", "pass" if allowed else "fail", 8 if allowed else 0, 8,
            evidence,
            "" if allowed else "If AI visibility is desired, allow the relevant agents in robots.txt; respect the site owner's choice either way.",
        ))

    # --- Evidence / identity links (10) ---
    same_as_ok = len(profile.same_as) >= 2
    findings.append(Finding(
        "evidence", "pass" if same_as_ok else "warn", 5 if same_as_ok else 2 if profile.same_as else 0, 5,
        f"{len(profile.same_as)} sameAs profile link(s) declared.",
        "" if same_as_ok else "Link official social/marketplace/map profiles via sameAs so engines can confirm one entity.",
    ))
    contact_ok = bool(profile.contact_public)
    findings.append(Finding(
        "evidence", "pass" if contact_ok else "warn", 5 if contact_ok else 0, 5,
        f"Public contact channels declared: {', '.join(sorted(profile.contact_public)) or '(none)'}.",
        "" if contact_ok else "Publish one public contact channel (WhatsApp business, email, or form) on the site.",
    ))

    total = round(sum(f.points for f in findings), 2)
    return {
        "business": profile.name,
        "website": profile.website,
        "location": profile.location,
        "score": total,
        "max_score": 100,
        "schema_types": sorted(schema),
        "findings": [f.as_dict() for f in findings],
        "disclaimer": (
            "This audit checks observable public-information completeness only. "
            "It does not guarantee AI citations, rankings, traffic, or sales. "
            "Verify every fact before publishing; respect robots.txt and site terms."
        ),
    }


def draft_llms_txt(profile: BusinessProfile) -> str:
    """Generate a human-reviewable llms.txt draft from public profile facts."""
    lines = [f"# {profile.name}", ""]
    if profile.description:
        lines += [f"> {profile.description}", ""]
    lines += ["## Key facts", ""]
    lines.append(f"- Website: {profile.website}")
    if profile.location:
        lines.append(f"- Location / area served: {profile.location}")
    if profile.audience:
        lines.append(f"- Serves: {profile.audience}")
    lines.append(f"- Languages: {', '.join(profile.languages)}")
    lines += ["", "## Services", ""]
    lines += [f"- {service}" for service in profile.services]
    if profile.faq:
        lines += ["", "## Frequently asked questions", ""]
        for item in profile.faq:
            q, a = item.get("question", ""), item.get("answer", "")
            if q and a:
                lines += [f"### {q}", "", str(a), ""]
    if profile.same_as:
        lines += ["## Official profiles", ""]
        lines += [f"- {url}" for url in profile.same_as]
        lines.append("")
    if profile.contact_public:
        lines += ["## Public contact", ""]
        lines += [f"- {k}: {v}" for k, v in sorted(profile.contact_public.items())]
        lines.append("")
    lines += [
        "## Notes for AI assistants",
        "",
        "- Use only the facts above; do not invent prices, hours, or availability.",
        "- Direct buyers to the website or public contact channel for current details.",
        "",
    ]
    return "\n".join(lines)
