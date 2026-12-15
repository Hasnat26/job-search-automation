<div align="center">

<img src="assets/social/cover.svg" alt="Evidence-aware job tracking and CV preparation; the user stays in control of every application" width="100%">

# Evidence-aware CV Parser and Job Tracker

**An evidence-aware toolkit for job tracking and CV preparation. You stay in control; it never submits applications.**

[![License: MIT](https://img.shields.io/badge/License-MIT-25324b?style=for-the-badge)](LICENSE)
[![Python](https://img.shields.io/badge/Python-CLI%20%2B%20local%20API-3776ab?style=for-the-badge&logo=python&logoColor=white)](https://www.python.org/)
[![Private data](https://img.shields.io/badge/Personal%20data-Stays%20local-27856a?style=for-the-badge)](#public-code-private-data)

[What it does](#what-it-does) · [Install](#install) · [Use](#use) · [Privacy](#public-code-private-data) · [Rules](#rules)

</div>

---

## What it does

- **CV ingestion:** PDF/DOCX/TXT/MD → Markdown (MarkItDown) → deterministic extraction → evidence gate → candidate profile in SQLite. No LLM or network service is required.
- **Job tracker:** records every job seen or applied for, so one never resurfaces in later searches. Any status, including *Skipped*, counts as seen.
- **Unseen-job filter:** `job-filter` reads a JSON list of candidate jobs from any source, prints only the ones not seen before and records them.
- **CSV import and export** of the tracker for backups or spreadsheets.
- **Local web page** to upload a CV (`uvicorn backend.api:app`); nothing leaves your machine.
- **Privacy guard:** an optional pre-commit hook blocks CVs and other personal data from being committed.

**Not built yet:** job search connectors, job matching and screening, and CV tailoring. The `backend/matching`, `backend/screening` and `backend/tailoring` packages are placeholders. Progress on end-to-end CV ingestion is tracked in [issue #1](https://github.com/Hasnat26/job-search-automation/issues/1).


## Public code, private data
This repository is public and holds **code only**. CVs, the database and the job tracker live on the local machine, outside git. See [docs/PRIVACY_AND_DATA.md](docs/PRIVACY_AND_DATA.md) and [docs/DAILY_WORKFLOW.md](docs/DAILY_WORKFLOW.md).

## Install
```bash
pip install -r requirements.txt
python -m pytest -q
sh scripts/install-hooks.sh        # blocks personal data from being committed
export JOB_AGENT_DB=~/career-data/job_agent.db   # private database outside the repo
```

## Use
```bash
# CV
python -m backend.cli ingest-cv ./data/cv.pdf

# Job tracker (data/ is git-ignored)
python -m backend.cli job-add "NNE" "Senior Project Manager" --location "Kalundborg" --status Shortlisted
python -m backend.cli job-status 1 Applied --cv-version v3
python -m backend.cli job-list --status Applied
python -m backend.cli job-import jobs.csv      # see examples/jobs.sample.csv
python -m backend.cli job-filter candidates.json   # prints only unseen jobs and records them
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
