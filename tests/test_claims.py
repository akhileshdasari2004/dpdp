"""Claims check (AC-DOC-02): forbidden certification or compliance wording must appear only in negated or quoted form."""

import re
from pathlib import Path

from gds.config import REPO_ROOT

FORBIDDEN = re.compile(
    r"(gdpr[- ]compliant|gdpr[- ]certified|guarantees? (?:gdpr )?compliance|ensures gdpr|"
    r"certified by|fully compliant)",
    re.IGNORECASE,
)
NEGATION = re.compile(r"\b(not|never|no|avoid|forbidden|must not|do not|don't|without|is not|isn't|rather than)\b|[\"'`]", re.IGNORECASE)
SCAN = [REPO_ROOT / "README.md"] + [
    p for base in ("docs", "gds", "eval", "tests", "policy")
    for p in (REPO_ROOT / base).rglob("*")
    if p.is_file() and p.suffix in {".md", ".py", ".html", ".js", ".yaml", ".css"} and p.name != Path(__file__).name
]


def test_no_unqualified_certification_or_compliance_claims():
    problems = []
    for path in SCAN:
        if not path.exists():
            continue
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
            if FORBIDDEN.search(line) and not NEGATION.search(line):
                problems.append(f"{path.relative_to(REPO_ROOT)}:{number}: {line.strip()[:120]}")
    assert problems == [], "\n".join(problems)
