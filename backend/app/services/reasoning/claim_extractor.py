import re
from typing import List


class ClaimExtractor:
    @staticmethod
    def extract_atomic_claims(text: str) -> List[str]:
        """
        Decomposes generated text into discrete, verifiable factual propositions.
        Skips markdown section headings, conversational openings, follow-up questions,
        and generic clarification boilerplate so verification targets real factual claims.
        """
        if not text:
            return []

        # Remove inline citation tags like [Doc: G.O. 12, Page: 2] or (G.O. (Ms) No. 34, Page 1, Clause 3.2(A))
        cleaned = re.sub(r"\[(Doc|Page)[^\]]*\]", "", text)
        cleaned = re.sub(r"\((?:G\.O\.|F\.No\.|Guidelines|NHA-)[^)]*\)", "", cleaned)

        raw_lines = [l.strip() for l in cleaned.splitlines() if l.strip()]
        claims: List[str] = []

        # Skip non-factual structural / UI sections
        skip_sections = (
            "official sources", "அதிகாரப்பூர்வ ஆதாரங்கள்", "आधिकारिक स्रोत",
            "follow-up assistance", "அடுத்த கேள்வி உதவி", "अगला प्रश्न सहायता",
            "important clarifications", "முக்கிய தெளிவுபடுத்தல்கள்", "महत्वपूर्ण स्पष्टीकरण",
        )
        skip_phrases = (
            "hello", "vanakkam", "namaste", "i can help you", "according to the documents",
            "here is the information", "feel free to ask", "hope this helps",
            "let me know", "வணக்கம்", "உங்களுக்கு உதவ முடியும்",
            "could not be verified", "உறுதிப்படுத்தப்படவில்லை", "सत्यापित नहीं किया जा सका",
            "all key verified facts", "முக்கிய உறுதிப்படுத்தப்பட்ட தகவல்கள்", "मुख्य सत्यापित तथ्य",
            "eligibility conditions:", "financial benefits & coverage:",
            "தகுதி நிபந்தனைகள்:", "நிதி உதவி மற்றும் காப்பீட்டு விவரங்கள்:",
            "पात्रता शर्तें:", "वित्तीय लाभ और कवरेज:",
            "statutory notice", "this summary does not declare",
        )

        in_non_factual_section = False
        for line in raw_lines:
            # Detect markdown numbered section headers e.g. **1. Direct Answer**
            header_match = re.fullmatch(r"\*\*\s*\d+\.\s*(.+?)\s*\*\*", line)
            if header_match:
                h_lower = header_match.group(1).strip().lower()
                in_non_factual_section = any(s in h_lower for s in skip_sections)
                continue
            if in_non_factual_section:
                continue

            # Strip leading bullet marker
            body = re.sub(r"^[-*•]\s*", "", line).strip()
            if len(body) < 20 or body.endswith("?"):
                continue

            body_lower = body.lower()
            if any(p in body_lower for p in skip_phrases):
                continue

            # Protect common abbreviations (Rs., No., Ms., F.No.) before splitting sentences
            protected_body = re.sub(
                r"\b(Rs|No|Ms|Mr|Mrs|Dr|St|Sec|Cl|F\.No|e\.g|i\.e|vs|Dept)\.",
                r"\1<DOT>",
                body,
                flags=re.IGNORECASE,
            )
            # Split multi-sentence lines cleanly
            for sent in re.split(r"(?<=[.!?])\s+", protected_body):
                s_clean = sent.replace("<DOT>", ".").strip()
                if len(s_clean) < 20 or s_clean.endswith("?"):
                    continue
                if any(p in s_clean.lower() for p in skip_phrases):
                    continue
                claims.append(s_clean)

        return claims if claims else [text.strip()]
