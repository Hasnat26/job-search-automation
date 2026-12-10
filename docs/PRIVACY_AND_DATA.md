# Privacy and data separation

The repository is public. Personal data never enters it.

| Where | What |
|---|---|
| Public repo (GitHub) | source code, schemas, tests, docs, templates, `examples/` with fake data |
| Local laptop, outside the repo (e.g. `~/career-data/`) | Master CV, evidence, generated CVs, `job_agent.db` (profile, evidence, job tracker), tracker CSV exports, JD copies, `.env` |

## Setup on the laptop
```bash
mkdir -p ~/career-data
export JOB_AGENT_DB=~/career-data/job_agent.db      # add to your shell profile
sh scripts/install-hooks.sh                         # pre-commit privacy hook
```

## Three layers of protection
1. `.gitignore` excludes `data/`, databases, PDFs, DOCX, CSV (except `examples/`), `.env`.
2. `scripts/privacy_check.py` runs as a pre-commit hook and in CI. It fails on forbidden file types/locations, non-placeholder email addresses, phone-number-like sequences and personal LinkedIn profile URLs.
3. Keep the real database outside the repo folder (`JOB_AGENT_DB`), so there is nothing to commit by accident.

## Limits (be aware)
- The check is pattern-based. It cannot recognise every kind of sensitive text (company names, salary, fit notes in prose). Review `git diff` before pushing.
- Anything pushed to a public repo is permanent in practice, even if later deleted. If personal data is pushed by mistake, rotate/replace it and rewrite history; deleting the file is not enough.
- Backups of `~/career-data/` are your responsibility. Use an encrypted backup; do not put it in a public cloud folder.
