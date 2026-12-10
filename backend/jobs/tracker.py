"""Job tracker: remembers every job seen or applied for, so it never resurfaces.

Identity rule: a LinkedIn job id found in the URL wins; otherwise the key is the
normalised company|title|location triple. Any status (even Skipped) counts as seen.
"""
import csv
import re
import sqlite3
import unicodedata
from datetime import date
from pathlib import Path
from typing import Iterable

STATUSES = ("Seen", "Shortlisted", "Applied", "Interview", "Rejected", "Skipped")
FIELDS = ["company", "title", "location", "status", "fit", "first_seen",
          "applied_date", "cv_version", "url", "notes"]

SCHEMA = """
CREATE TABLE IF NOT EXISTS jobs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    job_key TEXT NOT NULL UNIQUE,
    company TEXT NOT NULL,
    title TEXT NOT NULL,
    location TEXT,
    status TEXT NOT NULL,
    fit TEXT,
    first_seen TEXT NOT NULL,
    applied_date TEXT,
    cv_version TEXT,
    url TEXT,
    notes TEXT
);
"""


def _norm(value: str | None) -> str:
    """Case-, accent- and punctuation-insensitive form; keeps non-Latin letters (e.g. Bangla, Arabic)."""
    text = unicodedata.normalize("NFKD", (value or "").casefold())
    text = "".join(ch for ch in text if not unicodedata.combining(ch))
    return re.sub(r"[\W_]+", " ", text).strip()


def make_job_key(company: str, title: str, location: str | None = None, url: str | None = None) -> str:
    if url:
        match = re.search(r"linkedin\.com/jobs/view/(?:[^/?#]*-)?(\d{6,})", url) or re.search(r"currentJobId=(\d+)", url)
        if match:
            return f"linkedin:{match.group(1)}"
    return f"{_norm(company)}|{_norm(title)}|{_norm(location)}"


class JobTracker:
    def __init__(self, db_path: str | Path = "data/job_agent.db"):
        path = Path(db_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(path)
        self.conn.row_factory = sqlite3.Row
        self.conn.executescript(SCHEMA)
        self._refresh_keys()
        self.conn.commit()

    def _refresh_keys(self) -> None:
        """Recompute keys after a normalisation change so old rows still match new lookups."""
        for row in self.conn.execute("SELECT id, job_key, company, title, location, url FROM jobs").fetchall():
            key = make_job_key(row["company"], row["title"], row["location"], row["url"])
            if key != row["job_key"]:
                try:
                    self.conn.execute("UPDATE jobs SET job_key=? WHERE id=?", (key, row["id"]))
                except sqlite3.IntegrityError:
                    pass  # two old rows now identify the same job; keep both, leave the old key

    def add(self, company: str, title: str, location: str | None = None, *, status: str = "Seen",
            fit: str | None = None, url: str | None = None, notes: str | None = None,
            applied_date: str | None = None, cv_version: str | None = None,
            first_seen: str | None = None) -> tuple[int, bool]:
        """Insert a job. Returns (id, created). An existing job is left unchanged."""
        if status not in STATUSES:
            raise ValueError(f"Invalid status {status!r}; use one of {STATUSES}")
        key = make_job_key(company, title, location, url)
        existing = self.conn.execute("SELECT id FROM jobs WHERE job_key=?", (key,)).fetchone()
        if existing:
            return existing["id"], False
        cur = self.conn.execute(
            "INSERT INTO jobs(job_key,company,title,location,status,fit,first_seen,applied_date,cv_version,url,notes)"
            " VALUES (?,?,?,?,?,?,?,?,?,?,?)",
            (key, company, title, location, status, fit, first_seen or date.today().isoformat(),
             applied_date, cv_version, url, notes),
        )
        self.conn.commit()
        return cur.lastrowid, True

    def has_seen(self, company: str, title: str, location: str | None = None, url: str | None = None) -> bool:
        key = make_job_key(company, title, location, url)
        return self.conn.execute("SELECT 1 FROM jobs WHERE job_key=?", (key,)).fetchone() is not None

    def filter_unseen(self, candidates: Iterable[dict]) -> list[dict]:
        """Drop every candidate already tracked, whatever its status."""
        return [c for c in candidates
                if not self.has_seen(c.get("company", ""), c.get("title", ""), c.get("location"), c.get("url"))]

    def set_status(self, job_id: int, status: str, *, applied_date: str | None = None,
                   cv_version: str | None = None) -> None:
        if status not in STATUSES:
            raise ValueError(f"Invalid status {status!r}; use one of {STATUSES}")
        if status == "Applied" and not applied_date:
            applied_date = date.today().isoformat()
        cur = self.conn.execute(
            "UPDATE jobs SET status=?, applied_date=COALESCE(?, applied_date), cv_version=COALESCE(?, cv_version) WHERE id=?",
            (status, applied_date, cv_version, job_id),
        )
        if cur.rowcount == 0:
            raise KeyError(f"No job with id {job_id}")
        self.conn.commit()

    def update(self, job_id: int, **fields: str | None) -> None:
        """Correct a record's details (company, title, location, url, fit, notes, cv_version, applied_date)."""
        allowed = {"company", "title", "location", "url", "fit", "notes", "cv_version", "applied_date"}
        bad = set(fields) - allowed
        if bad:
            raise ValueError(f"Cannot update: {sorted(bad)}")
        fields = {k: v for k, v in fields.items() if v is not None}
        if not fields:
            return
        row = self.conn.execute("SELECT * FROM jobs WHERE id=?", (job_id,)).fetchone()
        if row is None:
            raise KeyError(f"No job with id {job_id}")
        merged = {**dict(row), **fields}
        key = make_job_key(merged["company"], merged["title"], merged["location"], merged["url"])
        clash = self.conn.execute("SELECT id FROM jobs WHERE job_key=? AND id<>?", (key, job_id)).fetchone()
        if clash:
            raise ValueError(f"That would duplicate job {clash['id']}")
        sets = ", ".join(f"{k}=?" for k in fields)
        self.conn.execute(f"UPDATE jobs SET {sets}, job_key=? WHERE id=?", (*fields.values(), key, job_id))
        self.conn.commit()

    def list(self, status: str | None = None) -> list[dict]:
        sql, args = "SELECT * FROM jobs", ()
        if status:
            sql, args = sql + " WHERE status=?", (status,)
        return [dict(r) for r in self.conn.execute(sql + " ORDER BY id", args)]

    def import_csv(self, path: str | Path) -> dict:
        created = skipped = 0
        with Path(path).open(newline="", encoding="utf-8-sig") as fh:
            for row in csv.DictReader(fh):
                row = {k.strip().lower().replace(" ", "_"): (v or None) for k, v in row.items() if k}
                if not row.get("company") or not row.get("title"):
                    skipped += 1
                    continue
                link = row.get("url") or row.get("source_/_link")
                row["url"] = link if link and link.startswith("http") else None
                _, new = self.add(
                    row["company"], row["title"], row.get("location"),
                    status=row.get("status") or "Seen", fit=row.get("fit"), url=row.get("url"),
                    notes=row.get("notes"), applied_date=row.get("applied_date"),
                    cv_version=row.get("cv_version"), first_seen=row.get("first_seen"),
                )
                created += new
                skipped += not new
        return {"created": created, "skipped": skipped}

    def export_csv(self, path: str | Path) -> int:
        rows = self.list()
        with Path(path).open("w", newline="", encoding="utf-8") as fh:
            writer = csv.DictWriter(fh, fieldnames=["id"] + FIELDS, extrasaction="ignore")
            writer.writeheader()
            writer.writerows(rows)
        return len(rows)

    def close(self) -> None:
        self.conn.close()
