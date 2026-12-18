"""Check seat mandates stay generic (no task detail).

Flags endpoint paths, HTTP status codes, code-style field names,
superlatives, and missing required sections. Standard library only.
"""

import re
import sys

SECTIONS = ["## Owns", "## Picks up work", "## Passes work on", "## Says no when"]
PATTERNS = [
    ("endpoint path", re.compile(r"/v\d+/[\w{}/-]+")),
    ("status code", re.compile(r"\bHTTP [45]\d\d\b|\b[45]\d\d error\b")),
    ("field name", re.compile(r"`[a-z]+_[a-z_]+`")),
    ("superlative", re.compile(
        r"\b(best|fastest|slowest|biggest|smallest|cheapest|worst|"
        r"largest|highest|lowest|greatest|perfect)\b", re.I)),
]


def check(path):
    findings = []
    text = open(path, encoding="utf-8").read()
    for section in SECTIONS:
        if section not in text:
            findings.append(f"{path}: missing section {section!r}")
    for lineno, line in enumerate(text.splitlines(), 1):
        for kind, pattern in PATTERNS:
            match = pattern.search(line)
            if match:
                findings.append(f"{path}:{lineno}: {kind}: {match.group(0)!r}")
    return findings


def main(paths):
    findings = [f for path in paths for f in check(path)]
    for finding in findings:
        print(finding)
    print(f"checked {len(paths)} files, {len(findings)} findings")
    return 1 if findings else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
