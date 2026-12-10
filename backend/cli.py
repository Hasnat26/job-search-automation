import argparse
import json
import os
import sys
import tempfile
from pathlib import Path

from backend.candidate.extractor import (
    extract_deterministic_profile,
    merge_profiles,
)
from backend.candidate.ingestion import sha256_file
from backend.candidate.markitdown_adapter import convert_to_markdown, read_markdown
from backend.database.sqlite import SQLiteStore
from backend.jobs.tracker import STATUSES, JobTracker, make_job_key
from backend.evidence.service import apply_evidence_gate, normalize_evidence


def _default_db() -> str:
    return str(Path(os.getenv("JOB_AGENT_DB", "data/job_agent.db")).expanduser())


DEFAULT_DB = _default_db()


def convert_cv_to_markdown(path: str, output: str | None = None) -> dict:
    """Convert a document with the external MarkItDown repo/tool."""
    source = Path(path).expanduser().resolve()
    target = (
        Path(output).expanduser().resolve()
        if output
        else source.with_suffix(".md")
    )

    result = convert_to_markdown(source, target)
    result["processing_representation"] = "external_markitdown_markdown"
    return result


def ingest_markdown(
    path: str,
    db_path: str = DEFAULT_DB,
    document_sha256: str | None = None,
) -> dict:
    """Ingest an already-created Markdown artifact."""
    markdown_path = Path(path).expanduser().resolve()

    markdown = read_markdown(markdown_path)

    document_sha256 = (
        document_sha256
        or sha256_file(markdown_path)
    )

    print(
        f"Candidate ingestion: read {len(markdown):,} "
        f"Markdown characters",
        flush=True,
    )

    chunk_profiles = [extract_deterministic_profile(markdown)]

    print(
        "Candidate extraction: merging knowledge...",
        flush=True,
    )

    parsed = merge_profiles(chunk_profiles)

    print(
        "Candidate extraction: validating evidence...",
        flush=True,
    )

    evidence = normalize_evidence(
        parsed.get("evidence", []),
        markdown,
        markdown_path.name,
    )

    gated, evidence_missing = apply_evidence_gate(
        parsed,
        evidence,
    )

    gated.pop("evidence", None)

    gated["missing_fields"] = sorted(
        set(evidence_missing)
    )

    print(
        "Candidate ingestion: saving structured knowledge...",
        flush=True,
    )

    store = SQLiteStore(db_path)

    try:
        store.deactivate_profiles()

        doc_id = store.add_document(
            file_name=markdown_path.name,
            file_type="md",
            sha256=document_sha256,
            page_count=None,
            extractor="external-markitdown",
        )

        profile_id = store.add_profile(
            doc_id,
            gated,
            gated["missing_fields"],
        )

        store.add_evidence(
            profile_id,
            evidence,
        )

    finally:
        store.close()

    print(
        "Candidate ingestion: complete",
        flush=True,
    )

    return {
        "document_id": doc_id,
        "profile_id": profile_id,
        "active_profile_rebuilt": True,
        "chunks_processed": len(chunk_profiles),
        "markdown_persisted": True,
        "profile": gated,
        "evidence_count": len(evidence),
        "verified": sum(
            e.status == "VERIFIED"
            for e in evidence
        ),
        "user_confirmed": sum(
            e.status == "USER_CONFIRMED"
            for e in evidence
        ),
        "inferred": sum(
            e.status == "INFERRED"
            for e in evidence
        ),
        "unknown": sum(
            e.status == "UNKNOWN"
            for e in evidence
        ),
        "missing_fields": gated["missing_fields"],
    }


def ingest_cv(
    path: str,
    db_path: str = DEFAULT_DB,
) -> dict:
    """End-to-end CV ingestion with duplicate protection."""

    source = Path(path).expanduser().resolve()

    if not source.is_file():
        raise FileNotFoundError(source)

    # Calculate the identity of the ORIGINAL CV.
    source_sha256 = sha256_file(source)

    # Check for an existing document BEFORE running
    # MarkItDown.
    store = SQLiteStore(db_path)

    try:
        existing = store.get_document_by_sha256(
            source_sha256
        )
    finally:
        store.close()

    if existing is not None:
        print(
            "CV ingestion: duplicate detected; "
            "skipping conversion and extraction",
            flush=True,
        )

        return {
            "document_id": existing["id"],
            "profile_id": None,
            "active_profile_rebuilt": False,
            "chunks_processed": 0,
            "markdown_persisted": False,
            "profile": None,
            "evidence_count": 0,
            "verified": 0,
            "user_confirmed": 0,
            "inferred": 0,
            "unknown": 0,
            "missing_fields": [],
            "source_file": str(source),
            "source_persisted": False,
            "converter": None,
            "duplicate": True,
            "message": (
                "CV already ingested; "
                "skipped duplicate processing"
            ),
        }

    # Only new CVs reach MarkItDown.
    with tempfile.TemporaryDirectory(
        prefix="job-agent-md-"
    ) as temp_dir:

        temporary_md = (
            Path(temp_dir)
            / f"{source.stem}.md"
        )

        print(
            "CV ingestion: converting with external MarkItDown...",
            flush=True,
        )

        conversion = convert_to_markdown(
            source,
            temporary_md,
        )

        print(
            "CV ingestion: Markdown ready "
            f"({conversion['markdown_characters']:,} characters)",
            flush=True,
        )

        result = ingest_markdown(
            str(temporary_md),
            db_path=db_path,
            document_sha256=source_sha256,
        )

        result["source_file"] = str(source)
        result["source_persisted"] = False
        result["markdown_persisted"] = False
        result["converter"] = "external-markitdown"
        result["duplicate"] = False

        return result


def filter_candidates(tracker: JobTracker, candidates: list[dict], status: str, dry_run: bool) -> list[dict]:
    """Return only jobs not yet tracked, and record them so they never reappear."""
    fresh = tracker.filter_unseen(candidates)
    unique, seen_keys = [], set()
    for job in fresh:
        key = make_job_key(job.get("company", ""), job.get("title", ""), job.get("location"), job.get("url"))
        if key in seen_keys:
            continue
        seen_keys.add(key)
        unique.append(job)
        if not dry_run:
            tracker.add(job["company"], job["title"], job.get("location"), status=status,
                        fit=job.get("fit"), url=job.get("url"), notes=job.get("notes"))
    return unique


def _dump(result) -> str:
    """JSON text that the current console can always encode (escapes non-ASCII on legacy code pages)."""
    encoding = (sys.stdout.encoding or "").lower()
    return json.dumps(result, indent=2, ensure_ascii="utf" not in encoding)


def main() -> None:
    parser = argparse.ArgumentParser(
        prog="job-agent"
    )

    sub = parser.add_subparsers(
        dest="command",
        required=True,
    )

    convert = sub.add_parser(
        "convert-cv",
        help=(
            "Convert PDF/DOCX/etc. to Markdown "
            "using external MarkItDown"
        ),
    )

    convert.add_argument("path")
    convert.add_argument(
        "--output",
        default=None,
    )

    ingest_md = sub.add_parser(
        "ingest-markdown",
        help=(
            "Build candidate knowledge from "
            "an existing Markdown file"
        ),
    )

    ingest_md.add_argument("path")
    ingest_md.add_argument(
        "--db",
        default=DEFAULT_DB,
    )

    ingest = sub.add_parser(
        "ingest-cv",
        help=(
            "Convert with MarkItDown, then "
            "ingest temporary Markdown"
        ),
    )

    ingest.add_argument("path")
    ingest.add_argument(
        "--db",
        default=DEFAULT_DB,
    )

    job_add = sub.add_parser("job-add", help="Record a job in the tracker")
    job_add.add_argument("company")
    job_add.add_argument("title")
    job_add.add_argument("--location", default=None)
    job_add.add_argument("--url", default=None)
    job_add.add_argument("--status", default="Seen", choices=STATUSES)
    job_add.add_argument("--fit", default=None)
    job_add.add_argument("--notes", default=None)
    job_add.add_argument("--db", default=DEFAULT_DB)

    job_status = sub.add_parser("job-status", help="Change a tracked job's status")
    job_status.add_argument("job_id", type=int)
    job_status.add_argument("status", choices=STATUSES)
    job_status.add_argument("--cv-version", default=None)
    job_status.add_argument("--db", default=DEFAULT_DB)

    job_update = sub.add_parser("job-update", help="Correct details of a tracked job")
    job_update.add_argument("job_id", type=int)
    for name in ("company", "title", "location", "url", "fit", "notes", "cv-version"):
        job_update.add_argument(f"--{name}", default=None)
    job_update.add_argument("--db", default=DEFAULT_DB)

    job_list = sub.add_parser("job-list", help="List tracked jobs")
    job_list.add_argument("--status", default=None, choices=STATUSES)
    job_list.add_argument("--db", default=DEFAULT_DB)

    job_import = sub.add_parser("job-import", help="Import jobs from CSV")
    job_import.add_argument("path")
    job_import.add_argument("--db", default=DEFAULT_DB)

    job_export = sub.add_parser("job-export", help="Export tracked jobs to CSV")
    job_export.add_argument("path")
    job_export.add_argument("--db", default=DEFAULT_DB)

    job_filter = sub.add_parser(
        "job-filter",
        help="Read candidate jobs (JSON list, file or stdin), print only unseen ones and record them",
    )
    job_filter.add_argument("path", nargs="?", default="-")
    job_filter.add_argument("--status", default="Shortlisted", choices=STATUSES,
                            help="status recorded for the unseen jobs it prints")
    job_filter.add_argument("--dry-run", action="store_true", help="do not record anything")
    job_filter.add_argument("--db", default=DEFAULT_DB)

    args = parser.parse_args()

    if args.command.startswith("job-"):
        tracker = JobTracker(args.db)
        try:
            if args.command == "job-add":
                job_id, created = tracker.add(
                    args.company, args.title, args.location, status=args.status,
                    fit=args.fit, url=args.url, notes=args.notes,
                )
                result = {"job_id": job_id, "created": created}
            elif args.command == "job-status":
                tracker.set_status(args.job_id, args.status, cv_version=args.cv_version)
                result = {"job_id": args.job_id, "status": args.status}
            elif args.command == "job-update":
                tracker.update(args.job_id, company=args.company, title=args.title, location=args.location,
                               url=args.url, fit=args.fit, notes=args.notes, cv_version=args.cv_version)
                result = {"job_id": args.job_id, "updated": True}
            elif args.command == "job-list":
                result = tracker.list(args.status)
            elif args.command == "job-filter":
                raw = sys.stdin.read() if args.path == "-" else Path(args.path).read_text(encoding="utf-8")
                result = filter_candidates(tracker, json.loads(raw), args.status, args.dry_run)
            elif args.command == "job-import":
                result = tracker.import_csv(args.path)
            else:
                result = {"exported": tracker.export_csv(args.path)}
        finally:
            tracker.close()
        print(_dump(result))
        return

    if args.command == "convert-cv":
        result = convert_cv_to_markdown(
            args.path,
            args.output,
        )

    elif args.command == "ingest-markdown":
        result = ingest_markdown(
            args.path,
            args.db,
        )

    elif args.command == "ingest-cv":
        result = ingest_cv(
            args.path,
            args.db,
        )

    else:
        raise RuntimeError(
            f"Unsupported command: {args.command}"
        )

    print(_dump(result))


if __name__ == "__main__":
    main()