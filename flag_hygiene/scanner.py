"""Find feature-flag names used in source code.

We look for calls to the common Flagsmith SDK methods with a literal string, e.g.
    flags.is_feature_enabled("new_checkout")        # Python
    flagsmith.hasFeature('dark_mode')               # JavaScript / TypeScript
    useFlags(["dark_mode", "new_checkout"])         # React
Flags whose names are built at runtime (variables, f-strings) cannot be detected.
"""

from __future__ import annotations

import os
import re
from collections import defaultdict
from dataclasses import dataclass

SDK_METHODS = [
    # Python SDK
    "is_feature_enabled", "get_feature_value", "get_flag",
    # JavaScript / TypeScript / React Native SDK
    "hasFeature", "getValue", "isFeatureEnabled", "getFeatureValue", "getFlag",
    # Java / Kotlin / .NET / Go / Ruby / PHP SDKs
    "IsFeatureEnabled", "GetFeatureValue", "is_feature_enabled?", "isFeatureEnabledByName",
]

_NAME = r"([A-Za-z0-9_.\-:]+)"
CALL_RE = re.compile(
    r"\b(?:" + "|".join(re.escape(m) for m in SDK_METHODS) + r")\s*\(\s*[\"'`]" + _NAME + r"[\"'`]"
)
USE_FLAGS_RE = re.compile(r"\buseFlags\s*\(\s*\[([^\]]*)\]")
STRING_RE = re.compile(r"[\"'`]" + _NAME + r"[\"'`]")

DEFAULT_EXTENSIONS = {
    ".py", ".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs", ".vue", ".svelte",
    ".go", ".java", ".kt", ".rb", ".php", ".cs", ".swift", ".dart", ".rs", ".ex", ".exs",
}
SKIP_DIRS = {
    ".git", "node_modules", ".venv", "venv", "env", "__pycache__", "dist", "build",
    ".next", ".nuxt", "vendor", "target", ".tox", ".mypy_cache", ".pytest_cache", "coverage",
}


@dataclass(frozen=True)
class Reference:
    path: str
    line: int


def scan_text(text: str, extra_patterns: list[re.Pattern] | None = None) -> list[tuple[str, int]]:
    """Return (flag_name, line_number) pairs found in a piece of source code."""
    found: list[tuple[str, int]] = []
    for lineno, line in enumerate(text.splitlines(), start=1):
        for m in CALL_RE.finditer(line):
            found.append((m.group(1), lineno))
        for m in USE_FLAGS_RE.finditer(line):
            for s in STRING_RE.finditer(m.group(1)):
                found.append((s.group(1), lineno))
        for pat in extra_patterns or []:
            for m in pat.finditer(line):
                found.append((m.group(1), lineno))
    return found


def scan_path(
    root: str,
    extensions: set[str] | None = None,
    extra_patterns: list[re.Pattern] | None = None,
) -> dict[str, list[Reference]]:
    """Walk a folder and map every flag name to the places it is used."""
    extensions = extensions or DEFAULT_EXTENSIONS
    refs: dict[str, list[Reference]] = defaultdict(list)
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
        for fn in filenames:
            if os.path.splitext(fn)[1] not in extensions:
                continue
            full = os.path.join(dirpath, fn)
            try:
                with open(full, encoding="utf-8", errors="ignore") as fh:
                    text = fh.read()
            except OSError:
                continue
            rel = os.path.relpath(full, root)
            for name, line in scan_text(text, extra_patterns):
                refs[name].append(Reference(rel, line))
    return dict(refs)
