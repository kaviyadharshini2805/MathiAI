from typing import Dict, Tuple

class CrossLingualService:
    # Essential Tamil to English domain glossary for government welfare schemes
    TAMIL_GLOSSARY: Dict[str, str] = {
        "புதுமைப் பெண்": "Pudhumai Penn Moovalur Ramamirtham Ammaiyar",
        "புதுமை பெண்": "Pudhumai Penn Moovalur Ramamirtham Ammaiyar",
        "உதவித்தொகை": "financial assistance stipend allowance grant",
        "கல்வி": "education higher secondary scholarship",
        "மாணவி": "girl student female applicant",
        "மாணவிகள்": "girl students female applicants",
        "வருமான வரம்பு": "annual family income ceiling limit",
        "வருமானம்": "income ceiling",
        "வருமான சான்றிதழ்": "income certificate",
        "உழவர் பாதுகாப்பு": "Uzhavar Pathukappu Farmers Social Security Scheme",
        "விவசாயி": "farmer cultivator agriculturalist",
        "விவசாயிகள்": "farmers agriculturalists landholder",
        "நிலம்": "land cultivable landholding wetland dryland",
        "மருத்துவக் காப்பீடு": "CMCHIS health insurance hospital treatment cashless",
        "காப்பீடு": "insurance cover sum assured",
        "முதலமைச்சர்": "Chief Minister",
        "அரசுப் பள்ளி": "government school",
        "அரசு உதவிபெறும் பள்ளி": "government aided school",
        "விபத்து நிவாரணம்": "accidental death relief compensation",
        "இயற்கை மரணம்": "natural death relief",
        "ஓய்வூதியம்": "pension old age pension destitute",
        "குடும்ப அட்டை": "ration card smart family card",
        "தகுதி": "eligibility criteria conditions requirements",
        "விண்ணப்பிப்பது எப்படி": "application procedure how to apply portal"
    }

    HINDI_GLOSSARY: Dict[str, str] = {
        "पीएम किसान": "PM KISAN Pradhan Mantri Kisan Samman Nidhi",
        "किसान": "farmer landholder cultivable land",
        "सहायता राशि": "financial assistance installment DBT",
        "छात्रवृत्ति": "scholarship post matric tuition fee allowance",
        "आय सीमा": "annual family income ceiling",
        "आयुष्मान भारत": "Ayushman Bharat PM-JAY health insurance cashless",
        "पात्रता": "eligibility criteria requirements",
        "आवेदन": "application procedure how to apply"
    }

    @classmethod
    def expand_cross_lingual_query(cls, query: str, lang: str) -> str:
        """
        Appends relevant English scheme domain terms to vernacular queries
        to enable robust cross-lingual retrieval against English/Tamil G.O. passages.
        """
        expansions = []
        if lang == "ta":
            for term, eng in cls.TAMIL_GLOSSARY.items():
                if term in query:
                    expansions.append(eng)
        elif lang == "hi":
            for term, eng in cls.HINDI_GLOSSARY.items():
                if term in query:
                    expansions.append(eng)

        if expansions:
            return f"{query} {' '.join(expansions)}"
        return query
