from backend.candidate.extractor import (
    extract_deterministic_profile,
    merge_profiles,
    normalize_missing,
)


def test_normalize_missing_fills_defaults():
    profile = normalize_missing({"full_name": "Test Candidate"})
    assert profile["full_name"] == "Test Candidate"
    assert profile["skills"] == []
    assert profile["email"] is None


def test_deterministic_profile_uses_exact_evidence():
    profile = extract_deterministic_profile(
        "John Doe\nProject Manager\n10 years of experience in industrial automation.\nPMP certified.\nEmail: john.doe@example.com\n"
    )
    assert profile["full_name"] == "John Doe"
    assert profile["email"] == "john.doe@example.com"
    assert "PMP certified." in profile["certifications"]
    assert any(item["raw_snippet"] == "PMP certified." for item in profile["evidence"])


def test_every_evidence_snippet_is_verbatim():
    text = "Jane Roe\nSCADA and DCS commissioning lead\nPMP\njane@example.org\n"
    profile = extract_deterministic_profile(text)
    assert profile["evidence"]
    for item in profile["evidence"]:
        assert item["raw_snippet"] in text


def test_merge_does_not_erase_values():
    merged = merge_profiles([{"full_name": "A", "skills": ["DCS"]}, {"full_name": None, "skills": ["SCADA", "DCS"]}])
    assert merged["full_name"] == "A"
    assert merged["skills"] == ["DCS", "SCADA"]
