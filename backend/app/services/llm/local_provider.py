import re
from typing import Dict, List, Set, Tuple
from app.services.llm.base import BaseLLMProvider
from app.services.vector_store.chroma_service import VectorSearchResult

_FOOTER_RE = re.compile(
    r"Page\s+\d+\s+of\s+\d+\s*\|\s*Official Government Document.*$"
    r"|Government Scheme Knowledge Base\s*\([^)]*\)",
    re.IGNORECASE,
)
_HEADER_META_RE = re.compile(
    r"Document Number:\s*[^|\n]+\|\s*Date:\s*[^|\n]+\|\s*Version:\s*[^|\n]+\|\s*Status:\s*[A-Z_]+",
    re.IGNORECASE,
)
_CLAUSE_RE = re.compile(r"\b(?:Clause\s+\d+(?:\.\d+)?(?:\([A-Za-z0-9]+\))?|Section\s+\d+)\b")

_ELIGIBILITY_KW = (
    "eligible", "eligibility", "ineligible", "excluded", "exclusion", "must ",
    "income", "ceiling", "age", "between", "years", "land", "acres", "ration card",
    "community", "scheduled caste", "scheduled tribe", "government school",
    "aided school", "tamil medium", "english medium", "private unaided",
    "female student", "secc", "e-kyc", "revenue records", "tahsildar",
)
_BENEFIT_KW = (
    "rs.", "₹", "rupees", "stipend", "grant", "allowance", "pension", "relief",
    "cover", "coverage", "sum assured", "hospital", "procedures", "therapies",
    "diagnostic", "installment", "fee", "fees", "cashless", "dbt", "benefit",
    "financial assistance", "ex-gratia", "marriage assistance",
)

_SECTION_LABELS = {
    "en": {
        "direct": "**1. Direct Answer**",
        "details": "**2. Important Details**",
        "elig_ben": "**3. Eligibility / Benefits**",
        "elig_sub": "Eligibility conditions:",
        "ben_sub": "Financial benefits & coverage:",
        "clarify": "**4. Important Clarifications**",
        "sources": "**5. Official Sources**",
        "followup": "**6. Follow-up Assistance**",
        "not_found": "I could not find official government document excerpts answering this question.",
        "missing_note": "If a specific figure, deadline, or exception is not stated above, it could not be verified from the retrieved excerpts.",
        "partial_order_note": "{doc} is marked as amended/partially superseded; applicable newer orders have been prioritized where available.",
        "no_void_note": "This summary does not declare older orders legally void unless the retrieved order explicitly states so.",
        "source_missing_clauses": "Clauses as referenced in source excerpt",
        "page": "Page",
        "effective": "Effective",
        "followup_q": "Would you like to check your preliminary eligibility for {scheme}, or see the documents needed to apply?",
        "no_extra_details": "All key verified facts from the retrieved order are summarized in the direct answer and sections below.",
    },
    "ta": {
        "direct": "**1. நேரடி பதில்**",
        "details": "**2. முக்கிய விவரங்கள்**",
        "elig_ben": "**3. தகுதி / நன்மைகள்**",
        "elig_sub": "தகுதி நிபந்தனைகள்:",
        "ben_sub": "நிதி உதவி மற்றும் காப்பீட்டு விவரங்கள்:",
        "clarify": "**4. முக்கிய தெளிவுபடுத்தல்கள்**",
        "sources": "**5. அதிகாரப்பூர்வ ஆதாரங்கள்**",
        "followup": "**6. அடுத்த கேள்வி உதவி**",
        "not_found": "இந்தக் கேள்விக்கான தகவல்களை உறுதிப்படுத்தும் அதிகாரப்பூர்வ அரசு ஆவணங்கள் கிடைக்கவில்லை.",
        "missing_note": "குறிப்பிட்ட தொகை, கடைசித் தேதி அல்லது விலக்கு மேலே இல்லாவிட்டால், எடுக்கப்பட்ட அரசு ஆவணங்களில் அது உறுதிப்படுத்தப்படவில்லை.",
        "partial_order_note": "{doc} ஆவணம் பகுதியாக திருத்தப்பட்டதாகக் குறிக்கப்பட்டுள்ளது; கிடைக்கும் இடங்களில் புதிய அரசாணை முன்னுரிமை அளிக்கப்பட்டுள்ளது.",
        "no_void_note": "ஆவணம் வெளிப்படையாகக் குறிப்பிடாத வரை பழைய அரசாணைகள் சட்டப்படி செல்லாது என்று இங்கு கூறப்படவில்லை.",
        "source_missing_clauses": "மூல ஆவணப் பகுதியிலிருந்து",
        "page": "பக்கம்",
        "effective": "நடைமுறை தேதி",
        "followup_q": "{scheme} திட்டத்திற்கான உங்கள் பூர்வாங்க தகுதியைச் சரிபார்க்கவோ அல்லது விண்ணப்பிக்க தேவையான ஆவணங்களைப் பார்க்கவோ விரும்புகிறீர்களா?",
        "no_extra_details": "எடுக்கப்பட்ட அரசாணையின் முக்கிய உறுதிப்படுத்தப்பட்ட தகவல்கள் மேலே சுருக்கமாக வழங்கப்பட்டுள்ளன.",
    },
    "hi": {
        "direct": "**1. सीधा उत्तर**",
        "details": "**2. महत्वपूर्ण विवरण**",
        "elig_ben": "**3. पात्रता / लाभ**",
        "elig_sub": "पात्रता शर्तें:",
        "ben_sub": "वित्तीय लाभ और कवरेज:",
        "clarify": "**4. महत्वपूर्ण स्पष्टीकरण**",
        "sources": "**5. आधिकारिक स्रोत**",
        "followup": "**6. अगला प्रश्न सहायता**",
        "not_found": "इस प्रश्न की पुष्टि करने वाले आधिकारिक सरकारी दस्तावेज़ नहीं मिले।",
        "missing_note": "यदि कोई विशिष्ट राशि, अंतिम तिथि या अपवाद ऊपर नहीं दिया गया है, तो उसे उपलब्ध आदेशों से सत्यापित नहीं किया जा सका।",
        "partial_order_note": "{doc} आंशिक रूप से संशोधित चिह्नित है; जहाँ उपलब्ध है वहाँ नवीनतम लागू आदेश को प्राथमिकता दी गई है।",
        "no_void_note": "जब तक दस्तावेज़ स्पष्ट रूप से न कहे, पुराने आदेश को कानूनी रूप से अमान्य नहीं बताया गया है।",
        "source_missing_clauses": "स्रोत अंश में उल्लिखित",
        "page": "पृष्ठ",
        "effective": "प्रभावी तिथि",
        "followup_q": "क्या आप {scheme} के लिए अपनी प्रारंभिक पात्रता जांचना या आवेदन के आवश्यक दस्तावेज़ देखना चाहते हैं?",
        "no_extra_details": "प्राप्त आदेश के मुख्य सत्यापित तथ्य ऊपर और नीचे के खंडों में दिए गए हैं।",
    },
}


class LocalGroundedProvider(BaseLLMProvider):
    """
    Offline evidence-grounded generator producing a structured, citizen-friendly
    6-section answer strictly from retrieved Government Order excerpts.
    Never exposes retrieval scores, cosine similarities, or debugging metadata.
    """

    @staticmethod
    def _clean_passage_text(raw: str) -> str:
        text = raw.replace("\r", " ")
        text = _FOOTER_RE.sub("", text)
        text = _HEADER_META_RE.sub("", text)
        text = re.sub(r"\s+", " ", text).strip()
        return text

    @staticmethod
    def _extract_sentences(text: str) -> List[str]:
        # Protect common government/currency abbreviations so we never split mid-amount or mid-G.O. number
        protected = re.sub(
            r"\b(Rs|No|Ms|Mr|Mrs|Dr|St|Sec|Cl|F\.No|e\.g|i\.e|vs|Dept)\.",
            r"\1<DOT>",
            text,
            flags=re.IGNORECASE,
        )
        parts = re.split(r"(?<=[.!?])\s+", protected)
        out: List[str] = []
        for s in parts:
            s_clean = s.replace("<DOT>", ".").strip().strip("-• ")
            # Skip short numbering stubs, boilerplate uppercase department headers, or mid-word/orphan fragments
            if len(s_clean) < 28:
                continue
            if re.fullmatch(r"[A-Z\s&,\-()0-9./]+", s_clean) and len(s_clean.split()) <= 14:
                continue
            if s_clean[0].islower() or re.match(r"^\d[\d,]*\b", s_clean):
                continue
            out.append(s_clean)
        return out

    @staticmethod
    def _short_cite(p: VectorSearchResult, page_label: str) -> str:
        clauses = _CLAUSE_RE.findall(p.content)
        clause_txt = f", {clauses[0]}" if clauses else ""
        return f"({p.doc_number}, {page_label} {p.page_number}{clause_txt})"

    def generate_response(
        self,
        query: str,
        retrieved_passages: List[VectorSearchResult],
        response_lang: str = "en",
    ) -> str:
        lang = response_lang if response_lang in _SECTION_LABELS else "en"
        L = _SECTION_LABELS[lang]

        if not retrieved_passages:
            return L["not_found"]

        # Do not leak internal scores — select top unique chunks in ranked order
        selected_passages = retrieved_passages[:4]
        query_words = {w for w in re.findall(r"\w+", query.lower()) if len(w) > 2}

        seen_norm: Set[str] = set()
        facts: List[Tuple[int, str, VectorSearchResult]] = []
        for p in selected_passages:
            cleaned = self._clean_passage_text(p.content)
            for sent in self._extract_sentences(cleaned):
                norm = re.sub(r"[^a-z0-9]", "", sent.lower())[:90]
                if len(norm) < 20 or norm in seen_norm:
                    continue
                seen_norm.add(norm)
                sw = set(re.findall(r"\w+", sent.lower()))
                overlap = len(query_words.intersection(sw))
                facts.append((overlap, sent, p))

        if not facts:
            return L["not_found"]

        # Best sentence for Direct Answer (prioritize query-word overlap, preserve order on ties)
        facts_sorted = sorted(facts, key=lambda x: x[0], reverse=True)
        _, direct_sent, direct_p = facts_sorted[0]
        direct_cite = self._short_cite(direct_p, L["page"])

        # Categorize remaining facts cleanly into details / eligibility / benefits without duplicating direct answer
        elig_items: List[str] = []
        benefit_items: List[str] = []
        detail_items: List[str] = []
        for _, sent, p in facts_sorted[1:8]:
            low = sent.lower()
            cite = self._short_cite(p, L["page"])
            is_elig = any(k in low for k in _ELIGIBILITY_KW)
            is_ben = any(k in low for k in _BENEFIT_KW)
            if is_elig and len(elig_items) < 3:
                elig_items.append(f"- {sent} {cite}")
            elif is_ben and len(benefit_items) < 3:
                benefit_items.append(f"- {sent} {cite}")
            elif len(detail_items) < 3:
                detail_items.append(f"- {sent} {cite}")

        # Build concise 6-section citizen-friendly response
        sections: List[str] = []
        sections.append(f"{L['direct']}\n{direct_sent} {direct_cite}")

        if detail_items:
            sections.append(f"{L['details']}\n" + "\n".join(detail_items))
        else:
            sections.append(f"{L['details']}\n{L['no_extra_details']}")

        eb_lines: List[str] = []
        if elig_items:
            eb_lines.append(f"{L['elig_sub']}\n" + "\n".join(elig_items))
        if benefit_items:
            eb_lines.append(f"{L['ben_sub']}\n" + "\n".join(benefit_items))
        if not eb_lines:
            eb_lines.append(L["missing_note"])
        sections.append(f"{L['elig_ben']}\n" + "\n".join(eb_lines))

        # Section 4: Clarifications (amendment notes, partial supersession, honesty on missing data)
        clarifications: List[str] = []
        seen_notes: Set[str] = set()
        for p in selected_passages:
            note = getattr(p, "amendment_note", None)
            if note and note not in seen_notes:
                seen_notes.add(note)
                clarifications.append(f"- {note}")
            elif p.status in ("superseded_in_part", "superseded"):
                msg = L["partial_order_note"].format(doc=p.doc_number)
                if msg not in seen_notes:
                    seen_notes.add(msg)
                    clarifications.append(f"- {msg}")
        clarifications.append(f"- {L['missing_note']}")
        if any(p.status in ("superseded_in_part", "superseded") or getattr(p, "amendment_note", None) for p in selected_passages):
            clarifications.append(f"- {L['no_void_note']}")
        sections.append(f"{L['clarify']}\n" + "\n".join(clarifications))

        # Section 5: Deduplicated Official Sources
        src_map: Dict[str, Dict] = {}
        for p in selected_passages:
            key = p.doc_number
            if key not in src_map:
                src_map[key] = {
                    "scheme": p.scheme_title,
                    "doc": p.doc_number,
                    "date": p.effective_date,
                    "pages": set(),
                    "clauses": set(),
                }
            src_map[key]["pages"].add(p.page_number)
            for cl in _CLAUSE_RE.findall(p.content):
                src_map[key]["clauses"].add(cl)

        src_lines = []
        for s in src_map.values():
            pages_str = ", ".join(str(pg) for pg in sorted(s["pages"]))
            clauses_str = ", ".join(sorted(s["clauses"])) if s["clauses"] else L["source_missing_clauses"]
            src_lines.append(
                f"- {s['scheme']} — {s['doc']} ({L['effective']}: {s['date']}, {L['page']} {pages_str}; {clauses_str})"
            )
        sections.append(f"{L['sources']}\n" + "\n".join(src_lines))

        # Section 6: One relevant follow-up suggestion
        top_scheme = selected_passages[0].scheme_title
        sections.append(f"{L['followup']}\n{L['followup_q'].format(scheme=top_scheme)}")

        return "\n\n".join(sections)
