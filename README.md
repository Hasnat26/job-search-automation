# Universal AI Job Search Automation

Evidence-aware job search and application toolkit. It prepares work for the candidate; it never submits applications on its own.

## What it does
- **CV ingestion:** PDF/DOCX/TXT/MD → Markdown (MarkItDown) → deterministic extraction → evidence gate → candidate profile in SQLite. No LLM or network service is required.
- **Job tracker:** records every job seen or applied for, so one never resurfaces in later searches. Any status, including *Skipped*, counts as seen.

## Install
```bash
pip install -r requirements.txt
python -m pytest -q
```

## Use
```bash
# CV
python -m backend.cli ingest-cv ./data/cv.pdf

# Job tracker (data/ is git-ignored)
python -m backend.cli job-add "NNE" "Senior Project Manager" --location "Kalundborg" --status Shortlisted
python -m backend.cli job-status 1 Applied --cv-version v3
python -m backend.cli job-list --status Applied
python -m backend.cli job-import jobs.csv      # columns: company,title,location,status,fit,url,notes,...
python -m backend.cli job-export jobs-backup.csv
```
Web UI: `uvicorn backend.api:app` then open `http://127.0.0.1:8000`.

## Rules
- `UNKNOWN != YES` and `INFERRED != VERIFIED`. The evidence layer is the source of truth; nothing may be fabricated about the candidate.
- No CAPTCHA, MFA or authentication bypass. Application submission stays manual.
- Personal data (CVs, the database, the job tracker) lives under `data/`, which is git-ignored. Do not commit it to a public repository.

## Known limitations
- The deterministic extractor matches a fixed skill/certification term list oriented to industrial automation and project management. Other domains need their own term list.
- Job search connectors are not implemented yet; only the tracker is.

## License
MIT. See [LICENSE](LICENSE).
