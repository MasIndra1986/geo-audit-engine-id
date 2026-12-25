"""Command-line interface: `geo-audit audit|questions|llms`."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .core import audit_profile, draft_llms_txt, generate_questions, load_profile
from .providers import get_provider
from .report import render_markdown

MAX_EVIDENCE_QUERIES = 20


def _read_optional(path: str | None) -> str | None:
    if not path:
        return None
    return Path(path).read_text(encoding="utf-8", errors="replace")


def cmd_audit(args: argparse.Namespace) -> int:
    profile = load_profile(args.profile)
    html = _read_optional(args.html) or ""
    robots = _read_optional(args.robots)
    llms = _read_optional(args.llms)
    audit = audit_profile(profile, html=html, robots_text=robots, llms_text=llms)
    questions = generate_questions(profile)

    provider = get_provider(args.provider, website=profile.website)
    evidence: list[dict] = []
    if provider is not None:
        count = max(0, min(args.evidence_queries, MAX_EVIDENCE_QUERIES))
        for item in questions[:count]:
            results = provider.search(item["question"], num_results=args.num_results)
            evidence.append(
                {"lang": item["lang"], "question": item["question"],
                 "results": [r.as_dict() for r in results]}
            )

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    payload = {
        "audit": audit,
        "questions": questions,
        "evidence": evidence,
        "evidence_provider": provider.name if provider else "none",
    }
    (out_dir / "report.json").write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    (out_dir / "report.md").write_text(
        render_markdown(audit, questions, evidence, provider.name if provider else "none"),
        encoding="utf-8",
    )
    (out_dir / "llms.txt").write_text(draft_llms_txt(profile), encoding="utf-8")
    print(f"Score: {audit['score']}/{audit['max_score']}  ({profile.name})")
    print(f"Wrote {out_dir / 'report.md'}, {out_dir / 'report.json'}, {out_dir / 'llms.txt'}")
    if provider is not None and provider.name == "fixture":
        print("Note: evidence is synthetic fixture data. Use --provider exa with your own EXA_API_KEY for live evidence.")
    return 0


def cmd_questions(args: argparse.Namespace) -> int:
    profile = load_profile(args.profile)
    for i, item in enumerate(generate_questions(profile), 1):
        print(f"{i:2d}. [{item['lang']}] {item['question']}")
    return 0


def cmd_llms(args: argparse.Namespace) -> int:
    profile = load_profile(args.profile)
    text = draft_llms_txt(profile)
    if args.out:
        Path(args.out).write_text(text, encoding="utf-8")
        print(f"Wrote {args.out} (review every fact before publishing).")
    else:
        print(text)
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="geo-audit",
        description="Evidence-first GEO audit for Indonesian SMEs. Public data only; no ranking promises.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_audit = sub.add_parser("audit", help="Run a full audit and write report.md/report.json/llms.txt")
    p_audit.add_argument("--profile", required=True, help="Public business profile JSON")
    p_audit.add_argument("--html", help="Saved copy of the public homepage HTML (offline check)")
    p_audit.add_argument("--robots", help="Saved copy of the public robots.txt")
    p_audit.add_argument("--llms", help="Existing llms.txt, if the site already publishes one")
    p_audit.add_argument("--provider", choices=["fixture", "exa", "none"], default="fixture",
                         help="Evidence search provider (default: fixture, offline). 'exa' needs EXA_API_KEY and may use your credits.")
    p_audit.add_argument("--evidence-queries", type=int, default=4,
                         help="How many buyer questions to collect evidence for (0-20, default 4 to limit credit use)")
    p_audit.add_argument("--num-results", type=int, default=5)
    p_audit.add_argument("--out-dir", default="out")
    p_audit.set_defaults(func=cmd_audit)

    p_q = sub.add_parser("questions", help="Print the 20 deterministic buyer questions (ID + EN)")
    p_q.add_argument("--profile", required=True)
    p_q.set_defaults(func=cmd_questions)

    p_l = sub.add_parser("llms", help="Print or write a human-reviewable llms.txt draft")
    p_l.add_argument("--profile", required=True)
    p_l.add_argument("--out", help="Write to this path instead of stdout")
    p_l.set_defaults(func=cmd_llms)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return args.func(args)
    except (ValueError, FileNotFoundError, json.JSONDecodeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
