# Daily job-search workflow

Goal: surface relevant jobs once, never repeat a job already seen or applied for, and keep application submission manual.

1. **Search** (assistant or manual) on LinkedIn Jobs with the saved keywords.
2. **Filter**: save the raw results as `candidates.json` (list of `{company,title,location,url}`) and run
   `python -m backend.cli job-filter candidates.json`. Only unseen jobs are printed, and they are recorded as *Shortlisted*, so they cannot reappear tomorrow.
3. **Review** each printed job against its JD. Record an honest verdict (fit and gaps) in the notes.
4. **Apply manually.** Prepare the CV version and the cover note, submit yourself, then
   `python -m backend.cli job-status <id> Applied --cv-version <v>`.
5. **Skip** irrelevant jobs: `job-status <id> Skipped`. Skipped jobs also never reappear.

Rules: no auto-apply, no CAPTCHA/MFA bypass, no claim in a CV or cover note that cannot be proven from the evidence layer.
Identity: a LinkedIn job id in the URL is the key; without a URL it is company + title + location. Keep the URL in the record so reposted jobs are recognised.
