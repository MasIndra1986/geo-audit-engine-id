"""Markdown report rendering."""

from __future__ import annotations

STATUS_MARK = {"pass": "PASS", "warn": "WARN", "fail": "FAIL"}


def render_markdown(audit: dict, questions: list[dict], evidence: list[dict], provider_name: str) -> str:
    lines = [
        f"# GEO Audit — {audit['business']}",
        "",
        f"- Website: {audit['website']}",
        f"- Location: {audit['location'] or '(not declared)'}",
        f"- **Completeness score: {audit['score']}/{audit['max_score']}**",
        f"- Schema types found: {', '.join(audit['schema_types']) or '(none)'}",
        f"- Evidence provider: {provider_name}",
        "",
        "> " + audit["disclaimer"],
        "",
        "## Findings",
        "",
        "| Category | Status | Points | Evidence | Recommendation |",
        "|---|---|---|---|---|",
    ]
    for f in audit["findings"]:
        finding_evidence = f["evidence"].replace("|", "\\|")
        recommendation = (f["recommendation"] or "—").replace("|", "\\|")
        lines.append(
            f"| {f['category']} | {STATUS_MARK.get(f['status'], f['status'])} "
            f"| {f['points']}/{f['max_points']} | {finding_evidence} | {recommendation} |"
        )
    lines += ["", "## Buyer questions (20: Indonesian + English)", ""]
    for i, item in enumerate(questions, 1):
        lines.append(f"{i}. [{item['lang']}] {item['question']}")
    lines += ["", "## Search evidence", ""]
    if not evidence:
        lines.append("No evidence collected (provider: none, or zero evidence queries).")
    for block in evidence:
        lines.append(f"### {block['question']}")
        lines.append("")
        if not block["results"]:
            lines.append("- No results returned.")
        for result in block["results"]:
            date = f" ({result['published_date']})" if result.get("published_date") else ""
            lines.append(f"- [{result['title'] or result['url']}]({result['url']}){date}")
            if result.get("snippet"):
                lines.append(f"  - {result['snippet'][:300]}")
        lines.append("")
    lines += [
        "## Next steps (human review required)",
        "",
        "1. Fix FAIL items first, then WARN items, using only true and visible facts.",
        "2. Publish the reviewed llms.txt draft at `/llms.txt`.",
        "3. Re-run this audit after changes and compare scores; keep dated evidence.",
        "4. Never buy citations, fake reviews, or guaranteed-ranking services.",
        "",
    ]
    return "\n".join(lines)
