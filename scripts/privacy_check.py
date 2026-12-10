"""Fail if personal data is about to enter a public repository.

Run in CI and as a pre-commit hook:  python scripts/privacy_check.py
Checks every git-tracked file (or, with --staged, only staged files).
"""
import re
import subprocess
import sys
from pathlib import PurePosixPath

FORBIDDEN_PATH = [
    r"^data/", r"\.(db|sqlite|sqlite3)$", r"\.(pdf|docx|doc|xlsx|xls)$", r"(^|/)\.env($|\.)",
    r"^(?!examples/).*\.csv$", r"(^|/)(cv|resume|master[_-]?cv)[^/]*\.(md|txt|json)$",
]
ALLOWED_PATH = [r"(^|/)\.env\.example$", r"^docs/MASTER_CV\.md$"]  # template, no personal data

EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@([A-Za-z0-9.-]+\.[A-Za-z]{2,})")
SAFE_EMAIL_DOMAINS = {"example.com", "example.org", "example.net", "users.noreply.github.com"}
PHONE = re.compile(
    r"(?<![\w.])\+\d[\d\s().-]{8,}\d"          # +country-code numbers
    r"|(?<!\d)01[3-9]\d{8}(?!\d)"                # Bangladesh mobile
    r"|(?<!\d)\d{3,4}[\s.-]\d{3,4}[\s.-]\d{3,4}(?!\d)"  # grouped numbers
)
LINKEDIN = re.compile(r"linkedin\.com/in/[A-Za-z0-9_-]+", re.I)
TEXT_SUFFIX = {".py", ".md", ".txt", ".json", ".yml", ".yaml", ".toml", ".html", ".cfg", ".ini", ".sh", ""}


def tracked_files(staged: bool) -> list[str]:
    cmd = ["git", "diff", "--cached", "--name-only", "--diff-filter=ACM"] if staged else ["git", "ls-files"]
    return [p for p in subprocess.check_output(cmd, text=True).splitlines() if p]


def check_path(path: str) -> str | None:
    if any(re.search(p, path) for p in ALLOWED_PATH):
        return None
    for pattern in FORBIDDEN_PATH:
        if re.search(pattern, path):
            return f"forbidden file type/location ({pattern})"
    return None


def check_content(path: str, text: str) -> list[str]:
    if path.endswith("privacy_check.py") or path.startswith("tests/"):
        return []
    problems = []
    for m in EMAIL.finditer(text):
        if m.group(1).lower() not in SAFE_EMAIL_DOMAINS:
            problems.append(f"email address {m.group(0)!r}")
    if PHONE.search(text):
        problems.append("phone-number-like sequence")
    if LINKEDIN.search(text):
        problems.append("personal LinkedIn profile URL")
    return problems


def main(argv: list[str]) -> int:
    bad = []
    for path in tracked_files("--staged" in argv):
        reason = check_path(path)
        if reason:
            bad.append((path, reason))
            continue
        if PurePosixPath(path).suffix.lower() not in TEXT_SUFFIX:
            continue
        try:
            with open(path, encoding="utf-8") as fh:
                text = fh.read()
        except (OSError, UnicodeDecodeError):
            continue
        bad.extend((path, p) for p in check_content(path, text))
    for path, reason in bad:
        print(f"PRIVACY: {path}: {reason}")
    if bad:
        print("Personal data must stay in the git-ignored data/ folder on the local machine.")
        return 1
    print("privacy check passed")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
