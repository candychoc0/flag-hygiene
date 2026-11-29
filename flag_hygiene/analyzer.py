"""Compare the flags in your code with the flags in Flagsmith and classify problems."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from .flagsmith import Feature
from .scanner import Reference

ERROR, WARNING, INFO = "error", "warning", "info"
SEVERITY_ORDER = {INFO: 0, WARNING: 1, ERROR: 2}

# kind -> (severity, title, what to do)
KINDS = {
    "missing": (ERROR, "Used in code but missing in Flagsmith",
                "The SDK silently returns the default (off). Create the flag or fix the typo."),
    "rolled_out": (WARNING, "Fully rolled out (ON in every environment)",
                   "Remove the flag check and the old code path, then delete the flag."),
    "unused": (WARNING, "In Flagsmith but not used in code",
               "Dead configuration. Delete or archive the flag in Flagsmith."),
    "never_on": (INFO, "OFF in every environment",
                 "Not released anywhere. Ship it or remove it."),
    "stale": (INFO, "Not changed recently",
              "Nobody has touched this flag for a long time. Check whether it is still needed."),
}


@dataclass
class Finding:
    kind: str
    flag: str
    detail: str
    references: list[Reference]

    @property
    def severity(self) -> str:
        return KINDS[self.kind][0]


def analyze(
    code_refs: dict[str, list[Reference]],
    features: list[Feature],
    permanent_tag_ids: set[int] | None = None,
    stale_days: int = 30,
    ignore: set[str] | None = None,
    now: datetime | None = None,
) -> list[Finding]:
    permanent_tag_ids = permanent_tag_ids or set()
    ignore = ignore or set()
    now = now or datetime.now(timezone.utc)
    findings: list[Finding] = []

    by_name = {f.name: f for f in features}
    active = {f.name: f for f in features if not f.is_archived}

    # 1. In code, but not (or only archived) in Flagsmith
    for name, refs in sorted(code_refs.items()):
        if name in ignore:
            continue
        if name not in by_name:
            findings.append(Finding("missing", name, "No flag with this name exists.", refs))
        elif by_name[name].is_archived:
            findings.append(Finding("missing", name, "The flag is archived in Flagsmith.", refs))

    for name, feat in sorted(active.items()):
        if name in ignore or permanent_tag_ids.intersection(feat.tag_ids):
            continue  # kill switches / long-lived flags tagged as permanent are fine
        refs = code_refs.get(name, [])
        states = feat.states

        # 2. In Flagsmith, never referenced in code
        if not refs:
            findings.append(Finding("unused", name, "No reference found in the scanned code.", []))

        # 3. Fully rolled out
        if states and all(states.values()):
            if feat.num_segment_overrides:
                pass  # segment rules may still turn it off for some users
            else:
                envs = ", ".join(sorted(states))
                findings.append(Finding("rolled_out", name, f"ON in: {envs}.", refs))
        # 4. Off everywhere
        elif states and not any(states.values()):
            age = (now - feat.created_date).days if feat.created_date else 0
            if age >= stale_days:
                findings.append(Finding("never_on", name, f"OFF everywhere, created {age} days ago.", refs))

        # 5. Stale
        if feat.last_changed and now - feat.last_changed > timedelta(days=stale_days):
            days = (now - feat.last_changed).days
            findings.append(Finding("stale", name, f"Last changed {days} days ago (threshold {stale_days}).", refs))

    findings.sort(key=lambda f: (-SEVERITY_ORDER[f.severity], f.kind, f.flag))
    return findings


def health_score(findings: list[Finding], total_flags: int) -> int:
    """0-100: a quick 'how clean is this project' number for dashboards and PR comments."""
    if total_flags == 0 and not findings:
        return 100
    penalty = sum({ERROR: 15, WARNING: 7, INFO: 2}[f.severity] for f in findings)
    return max(0, 100 - penalty)
