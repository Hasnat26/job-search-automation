from scripts.privacy_check import check_content, check_path


def test_forbidden_paths():
    assert check_path("data/job_agent.db")
    assert check_path("cv/my_cv.pdf")
    assert check_path("exports/jobs.csv")
    assert check_path(".env")


def test_allowed_paths():
    assert check_path("examples/jobs.sample.csv") is None
    assert check_path(".env.example") is None
    assert check_path("backend/cli.py") is None
    assert check_path("docs/MASTER_CV.md") is None


def test_content_flags_real_contacts_but_not_placeholders():
    assert check_content("docs/a.md", "mail me at person@gmail.com")
    assert check_content("docs/a.md", "call +44 7700 900123 now")
    assert check_content("docs/a.md", "https://www.linkedin.com/in/someone")
    assert not check_content("docs/a.md", "contact john@example.com")
    assert not check_content("docs/a.md", "Job id 4123456789 on linkedin.com/jobs/view/4123456789")
