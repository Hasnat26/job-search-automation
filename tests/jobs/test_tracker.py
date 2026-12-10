import pytest

from backend.jobs.tracker import JobTracker, make_job_key


@pytest.fixture()
def tracker(tmp_path):
    t = JobTracker(tmp_path / "t.db")
    yield t
    t.close()


def test_linkedin_id_wins_over_title():
    a = make_job_key("X", "A", None, "https://www.linkedin.com/jobs/view/senior-pm-4123456789/")
    b = make_job_key("Y", "B", None, "https://www.linkedin.com/jobs/view/4123456789?trk=x")
    assert a == b == "linkedin:4123456789"


def test_duplicate_is_not_added_twice(tracker):
    _, first = tracker.add("NNE", "Senior PM", "Kalundborg")
    _, second = tracker.add("nne", "Senior  PM", "kalundborg", status="Applied")
    assert first and not second
    assert len(tracker.list()) == 1


def test_any_status_counts_as_seen(tracker):
    tracker.add("Siemens", "PM", "Beersel", status="Skipped")
    cands = [{"company": "Siemens", "title": "PM", "location": "Beersel"},
             {"company": "ABB", "title": "PM", "location": "Zurich"}]
    assert [c["company"] for c in tracker.filter_unseen(cands)] == ["ABB"]


def test_set_status_applied_stamps_date(tracker):
    job_id, _ = tracker.add("ABB", "PM")
    tracker.set_status(job_id, "Applied", cv_version="v3")
    row = tracker.list("Applied")[0]
    assert row["applied_date"] and row["cv_version"] == "v3"


def test_invalid_status_rejected(tracker):
    with pytest.raises(ValueError):
        tracker.add("A", "B", status="Maybe")


def test_csv_roundtrip(tracker, tmp_path):
    src = tmp_path / "in.csv"
    src.write_text("Company,Title,Location,Status\nNNE,Senior PM,Kalundborg,Shortlisted\n,NoCompany,x,Seen\n", encoding="utf-8")
    assert tracker.import_csv(src) == {"created": 1, "skipped": 1}
    out = tmp_path / "out.csv"
    assert tracker.export_csv(out) == 1
    assert "Shortlisted" in out.read_text(encoding="utf-8")


def test_filter_candidates_records_and_dedupes(tmp_path):
    from backend.cli import filter_candidates

    t = JobTracker(tmp_path / "f.db")
    t.add("Siemens", "PM", "Beersel", status="Skipped")
    cands = [
        {"company": "Siemens", "title": "PM", "location": "Beersel"},
        {"company": "ABB", "title": "PM", "location": "Zurich"},
        {"company": "abb", "title": "PM", "location": "Zurich"},
    ]
    first = filter_candidates(t, cands, "Shortlisted", dry_run=False)
    assert [c["company"] for c in first] == ["ABB"]
    assert filter_candidates(t, cands, "Shortlisted", dry_run=False) == []
    t.close()


def test_import_handles_sheet_export_headers(tracker, tmp_path):
    src = tmp_path / "sheet.csv"
    src.write_text(
        "Company,Title,Location,Status,Fit,First seen,Applied date,CV version,Source / link,Notes\n"
        "NNE,Senior PM,Kalundborg,Shortlisted,High,2026-12-10,,,LinkedIn Jobs,note\n",
        encoding="utf-8",
    )
    assert tracker.import_csv(src)["created"] == 1
    row = tracker.list()[0]
    assert row["first_seen"] == "2026-12-10" and row["url"] is None


def test_import_tolerates_utf8_bom(tracker, tmp_path):
    src = tmp_path / "bom.csv"
    src.write_bytes("﻿Company,Title,Location,Status\nNNE,Senior PM,Kalundborg,Shortlisted\n".encode("utf-8"))
    assert tracker.import_csv(src) == {"created": 1, "skipped": 0}


def test_accents_and_non_latin_are_kept_in_keys():
    assert make_job_key("Rasēd", "PM", "Riyadh") == make_job_key("Rased", "PM", "Riyadh")
    assert make_job_key("X", "প্রকল্প ব্যবস্থাপক", None) != make_job_key("X", "অন্য পদ", None)


def test_old_keys_are_refreshed_on_open(tmp_path):
    t = JobTracker(tmp_path / "k.db")
    t.add("Rasēd", "PM", "Riyadh")
    t.conn.execute("UPDATE jobs SET job_key='ras d|pm|riyadh'")
    t.conn.commit()
    t.close()
    t2 = JobTracker(tmp_path / "k.db")
    assert t2.has_seen("Rased", "PM", "Riyadh")
    t2.close()


def test_update_corrects_record_and_rekeys(tracker):
    job_id, _ = tracker.add("Wrong Co", "Wrong title", "Kalundborg")
    tracker.update(job_id, company="Job-Link A/S", title="PM", url="https://www.linkedin.com/jobs/view/4499820934/")
    assert tracker.has_seen("x", "y", None, "https://www.linkedin.com/jobs/view/4499820934/")
    assert not tracker.has_seen("Wrong Co", "Wrong title", "Kalundborg")


def test_update_refuses_to_create_duplicate(tracker):
    tracker.add("A", "PM", "X")
    other, _ = tracker.add("B", "PM", "X")
    with pytest.raises(ValueError):
        tracker.update(other, company="A")


def test_cli_output_survives_legacy_console(tmp_path):
    import os, subprocess, sys
    db = tmp_path / "e.db"
    env = {**os.environ, "PYTHONIOENCODING": "cp1252"}
    for cmd in (["job-add", "Rasēd", "PM", "--db", str(db)], ["job-list", "--db", str(db)]):
        out = subprocess.run([sys.executable, "-m", "backend.cli", *cmd], env=env, capture_output=True, text=True)
        assert out.returncode == 0, out.stderr
