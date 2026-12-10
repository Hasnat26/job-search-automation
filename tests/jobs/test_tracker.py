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
