import os
import re
import sys

ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
BACKEND_DIR = os.path.join(ROOT_DIR, "backend")
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

from app.services.llm.local_provider import LocalGroundedProvider
from app.services.llm.prompts import CITIZEN_SYSTEM_PROMPT, build_citizen_prompt
from app.services.reasoning.claim_extractor import ClaimExtractor
from app.services.vector_store.chroma_service import VectorSearchResult


def _sample_passages():
    return [
        VectorSearchResult(
            chunk_id="c1",
            document_id="d1",
            doc_number="G.O. (Ms) No. 34",
            scheme_code="TN_PUDHUMAI_PENN",
            scheme_title="Pudhumai Penn Scheme",
            page_number=1,
            content=(
                "Document Number: G.O. (Ms) No. 34 | Date: 18-05-2023 | Version: 2.0 | Status: ACTIVE_AMENDMENT\n"
                "Clause 3.2(A): Girl students who studied from Class 6 to Class 12 in Tamil Medium in Government-Aided Schools "
                "across Tamil Nadu are hereby declared eligible for the monthly grant of Rs. 1,000. "
                "Page 1 of 1 | Official Government Document - Verified Government Scheme Knowledge Base (Authentic Corpus)"
            ),
            score=0.84,
            effective_date="2023-06-01",
            status="active",
            source_url="https://www.tn.gov.in",
        ),
        VectorSearchResult(
            chunk_id="c2",
            document_id="d2",
            doc_number="G.O. (Ms) No. 12",
            scheme_code="TN_PUDHUMAI_PENN",
            scheme_title="Pudhumai Penn Scheme",
            page_number=2,
            content=(
                "Clause 3.4: Girl students who completed schooling in private unaided schools or government-aided private schools "
                "are strictly ineligible under this primary order."
            ),
            score=0.79,
            effective_date="2022-09-05",
            status="superseded_in_part",
            source_url="https://www.tn.gov.in",
            amendment_note="Clause 3.4 of G.O. 12 was amended by G.O. 34.",
        ),
    ]


def test_local_provider_6_sections_no_debug_leaks_and_clean_citations():
    provider = LocalGroundedProvider()
    passages = _sample_passages()

    for lang, expected_headers in [
        ("en", ["**1. Direct Answer**", "**2. Important Details**", "**3. Eligibility / Benefits**", "**4. Important Clarifications**", "**5. Official Sources**", "**6. Follow-up Assistance**"]),
        ("ta", ["**1. நேரடி பதில்**", "**2. முக்கிய விவரங்கள்**", "**3. தகுதி / நன்மைகள்**", "**4. முக்கிய தெளிவுபடுத்தல்கள்**", "**5. அதிகாரப்பூர்வ ஆதாரங்கள்**", "**6. அடுத்த கேள்வி உதவி**"]),
        ("hi", ["**1. सीधा उत्तर**", "**2. महत्वपूर्ण विवरण**", "**3. पात्रता / लाभ**", "**4. महत्वपूर्ण स्पष्टीकरण**", "**5. आधिकारिक स्रोत**", "**6. अगला प्रश्न सहायता**"]),
    ]:
        out = provider.generate_response("Are aided school students eligible for Pudhumai Penn?", passages, response_lang=lang)
        for h in expected_headers:
            assert h in out, f"Missing header {h} for lang={lang}"
        # No internal scores / cosine similarities / raw PDF footer noise
        assert "0.84" not in out and "0.79" not in out
        assert "cosine" not in out.lower() and "similarity" not in out.lower()
        assert "Official Government Document - Verified" not in out
        assert "Document Number:" not in out
        # Amendment note included exactly once
        assert out.count("Clause 3.4 of G.O. 12 was amended by G.O. 34.") == 1
        # Official Sources lists doc numbers deduplicated
        src_section = out.split(expected_headers[4])[1].split(expected_headers[5])[0]
        assert src_section.count("G.O. (Ms) No. 34") == 1
        assert src_section.count("G.O. (Ms) No. 12") == 1


def test_prompt_builder_includes_strict_rules_and_languages():
    assert "Never expose internal retrieval scores" in CITIZEN_SYSTEM_PROMPT
    assert "empanelled hospitals" in CITIZEN_SYSTEM_PROMPT
    p_hi = build_citizen_prompt("PM-KISAN क्या है?", _sample_passages(), response_lang="hi")
    assert "Hindi (हिंदी)" in p_hi
    assert "Amendment Note: Clause 3.4 of G.O. 12 was amended by G.O. 34." in p_hi


def test_claim_extractor_skips_headings_sources_and_followup_questions():
    text = LocalGroundedProvider().generate_response(
        "Are aided school students eligible for Pudhumai Penn?",
        _sample_passages(),
        response_lang="en",
    )
    claims = ClaimExtractor.extract_atomic_claims(text)
    assert len(claims) >= 1
    assert not any(c.startswith("**") for c in claims)
    assert not any(c.endswith("?") for c in claims)
    assert not any("would you like to check" in c.lower() for c in claims)
    assert not any("could not be verified" in c.lower() for c in claims)
    assert not any(re.search(r"\bEffective:\b", c) for c in claims)


def test_sentence_splitter_preserves_rs_and_go_abbreviations():
    sample = VectorSearchResult(
        chunk_id="c3",
        document_id="d3",
        doc_number="G.O. (Ms) No. 412",
        scheme_code="TN_CMCHIS",
        scheme_title="CMCHIS",
        page_number=2,
        content=(
            "Clause 3.1: The ceiling for family annual income eligibility is enhanced from Rs. 72,000 to Rs. 1,20,000 per annum. "
            "Clause 2.1: Annual financial health cover is enhanced from Rs. 2,00,000 to Rs. 5,00,000 per family per year."
        ),
        score=0.90,
        effective_date="2022-01-01",
        status="active",
        source_url="https://www.tn.gov.in",
    )
    out = LocalGroundedProvider().generate_response("CMCHIS income ceiling and coverage?", [sample], response_lang="en")
    assert "Rs. 1,20,000" in out
    assert "Rs. 5,00,000" in out
    assert not re.search(r"from Rs\.\s*\(", out)
