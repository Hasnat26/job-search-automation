import re
from typing import Any

PROFILE_KEYS = [
    "full_name", "email", "phone", "current_location", "work_authorization",
    "visa_status", "willing_to_relocate", "preferred_countries", "preferred_regions",
    "preferred_industries", "preferred_job_titles", "languages", "skills",
    "certifications", "education", "experiences", "projects"
]

def _evidence(field_name: str, value: Any, snippet: str) -> dict[str, Any]:
    return {
        "field_name": field_name,
        "extracted_value": value,
        "claim": str(value),
        "raw_snippet": snippet,
        "source_location": None,
        "confidence": 1.0,
    }


def extract_deterministic_profile(markdown: str) -> dict[str, Any]:
    """Extract high-confidence CV facts without an LLM.

    This is the CPU-safe baseline. Every extracted value is backed by an
    exact source snippet so the evidence gate can verify it.
    """
    lines = [line.strip() for line in markdown.splitlines() if line.strip()]
    profile = normalize_missing({})
    evidence: list[dict[str, Any]] = []

    if lines and len(lines[0]) <= 100 and not re.search(r"@|https?://|resume|curriculum vitae", lines[0], re.I):
        profile["full_name"] = lines[0]
        evidence.append(_evidence("full_name", lines[0], lines[0]))

    email_match = re.search(r"[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}", markdown, re.I)
    if email_match:
        value = email_match.group(0)
        profile["email"] = value
        evidence.append(_evidence("email", value, value))

    phone_match = re.search(r"(?<!\d)(?:\+?\d[\d\s().-]{7,}\d)(?!\d)", markdown)
    if phone_match:
        value = phone_match.group(0).strip()
        profile["phone"] = value
        evidence.append(_evidence("phone", value, value))

    skill_terms = [
        "DCS", "SCADA", "FAT", "SAT", "commissioning", "ABB 800xA",
        "AC800M", "Safety PLC", "ESD", "F&G", "RTU", "OPC UA", "DNP3",
        "EPC", "Project Management", "Industrial Automation",
    ]
    seen_skills: set[str] = set()
    for line in lines:
        lower = line.lower()
        matched = [term for term in skill_terms if term.lower() in lower]
        if not matched:
            continue
        for term in matched:
            if term.lower() not in {s.lower() for s in seen_skills}:
                seen_skills.add(term)
                profile["skills"].append(term)
                evidence.append(_evidence("skills", term, line))

    cert_terms = ["PMP", "PRINCE2", "PMI-ACP", "PMI-RMP", "ITIL"]
    for line in lines:
        for term in cert_terms:
            if re.search(rf"\b{re.escape(term)}\b", line, re.I) and line not in profile["certifications"]:
                profile["certifications"].append(line)
                evidence.append(_evidence("certifications", line, line))

    for line in lines:
        if re.search(r"\b\d+\+?\s+years?\b.*\bexperience\b|\bexperience\b.*\b\d+\+?\s+years?\b", line, re.I):
            profile["experiences"].append(line)
            evidence.append(_evidence("experiences", line, line))

    for line in lines:
        if re.search(r"\bUSD\s*[\d,.]+\s*(?:million|m)?\b|\bproject\b.*\b(?:USD|million)\b", line, re.I):
            profile["projects"].append(line)
            evidence.append(_evidence("projects", line, line))

    profile["evidence"] = evidence
    return normalize_missing(profile)


def validate_profile(profile: dict[str, Any]) -> list[str]:
    return [key for key in PROFILE_KEYS if key not in profile]


def normalize_missing(profile: dict[str, Any]) -> dict[str, Any]:
    result = {key: profile.get(key) for key in PROFILE_KEYS}
    for key in PROFILE_KEYS:
        if result[key] is None and key in {"education", "experiences", "projects", "skills", "certifications", "languages", "preferred_countries", "preferred_regions", "preferred_industries", "preferred_job_titles"}:
            result[key] = []
    result["evidence"] = profile.get("evidence", [])
    return result


def merge_profiles(profiles: list[dict[str, Any]]) -> dict[str, Any]:
    """Merge chunk-level extractions without allowing one chunk to erase another."""
    merged: dict[str, Any] = {key: None for key in PROFILE_KEYS}
    list_fields = {"preferred_countries", "preferred_regions", "preferred_industries", "preferred_job_titles", "languages", "skills", "certifications", "education", "experiences", "projects"}
    for key in list_fields:
        merged[key] = []
    merged["evidence"] = []

    for profile in profiles:
        profile = normalize_missing(profile)
        for key in PROFILE_KEYS:
            value = profile.get(key)
            if value in (None, "", []):
                continue
            if key in list_fields:
                existing = merged[key]
                for item in value:
                    if item not in existing:
                        existing.append(item)
            elif merged[key] in (None, ""):
                merged[key] = value
        evidence = profile.get("evidence", [])
        if isinstance(evidence, list):
            merged["evidence"].extend(item for item in evidence if isinstance(item, dict))

    return normalize_missing(merged)
