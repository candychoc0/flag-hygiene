"""Command line entry point:  flag-hygiene scan --path . --project 1"""

from __future__ import annotations

import argparse
import os
import re
import sys

from . import __version__
from .analyzer import SEVERITY_ORDER, analyze, health_score
from .flagsmith import FlagsmithClient, FlagsmithError
from .report import RENDERERS
from .scanner import scan_path


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="flag-hygiene",
        description="Find dead, missing and fully-rolled-out feature flags by comparing "
        "your code with a (self-hosted) Flagsmith project.",
    )
    p.add_argument("--version", action="version", version=f"flag-hygiene {__version__}")
    sub = p.add_subparsers(dest="command", required=True)

    s = sub.add_parser("scan", help="scan code and compare it with Flagsmith")
    s.add_argument("--path", default=".", help="folder to scan (default: current folder)")
    s.add_argument("--api-url", default=os.environ.get("FLAGSMITH_API_URL", "http://localhost:8000"),
                   help="Flagsmith URL (env FLAGSMITH_API_URL, default http://localhost:8000)")
    s.add_argument("--api-key", default=os.environ.get("FLAGSMITH_API_KEY"),
                   help="Organisation API key (env FLAGSMITH_API_KEY)")
    s.add_argument("--project", type=int, default=os.environ.get("FLAGSMITH_PROJECT_ID"),
                   help="Flagsmith project id (env FLAGSMITH_PROJECT_ID)")
    s.add_argument("--stale-days", type=int, default=int(os.environ.get("FLAG_HYGIENE_STALE_DAYS", 30)),
                   help="days without change before a flag counts as stale (default 30)")
    s.add_argument("--format", choices=sorted(RENDERERS), default="text")
    s.add_argument("--output", help="write the report to this file instead of the screen")
    s.add_argument("--fail-on", choices=["error", "warning", "info", "never"], default="error",
                   help="exit with code 1 if a finding of this severity or worse exists (default: error)")
    s.add_argument("--ignore", action="append", default=[], metavar="FLAG",
                   help="flag name to ignore (repeatable)")
    s.add_argument("--permanent-tag", action="append", default=["permanent"], metavar="LABEL",
                   help="tag label marking long-lived flags to skip (default: permanent)")
    s.add_argument("--pattern", action="append", default=[], metavar="REGEX",
                   help="extra regex with one group capturing the flag name, e.g. 'myFlag\\(\"([\\w-]+)\"'")
    return p


def run_scan(args: argparse.Namespace) -> int:
    if not args.api_key:
        print("error: missing API key. Pass --api-key or set FLAGSMITH_API_KEY.", file=sys.stderr)
        return 2
    if not args.project:
        print("error: missing project id. Pass --project or set FLAGSMITH_PROJECT_ID.", file=sys.stderr)
        return 2

    patterns = [re.compile(p) for p in args.pattern]
    code_refs = scan_path(args.path, extra_patterns=patterns)

    client = FlagsmithClient(args.api_url, args.api_key)
    try:
        features = client.features(int(args.project))
        permanent = client.permanent_tag_ids(int(args.project), {t.lower() for t in args.permanent_tag})
    except FlagsmithError as e:
        print(f"error: {e}", file=sys.stderr)
        return 2

    findings = analyze(code_refs, features, permanent, args.stale_days, set(args.ignore))
    score = health_score(findings, len(features))
    report = RENDERERS[args.format](findings, score, len(features), len(code_refs))

    if args.output:
        with open(args.output, "w", encoding="utf-8") as fh:
            fh.write(report)
        print(f"Report written to {args.output} (score {score}/100, {len(findings)} findings)")
    else:
        sys.stdout.write(report)

    if args.fail_on == "never":
        return 0
    threshold = SEVERITY_ORDER[args.fail_on]
    return 1 if any(SEVERITY_ORDER[f.severity] >= threshold for f in findings) else 0


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.command == "scan":
        return run_scan(args)
    return 2


if __name__ == "__main__":
    sys.exit(main())
