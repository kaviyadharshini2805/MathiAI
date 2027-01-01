from typing import List, Optional
from app.services.vector_store.chroma_service import VectorSearchResult
from app.services.reasoning.nli_verifier import VerifiedClaimResult
from app.config import settings

class AbstentionDecision:
    def __init__(
        self,
        should_abstain: bool,
        reason: Optional[str] = None,
        missing_information: Optional[str] = None,
        abstention_message_en: Optional[str] = None,
        abstention_message_ta: Optional[str] = None
    ):
        self.should_abstain = should_abstain
        self.reason = reason
        self.missing_information = missing_information
        self.abstention_message_en = abstention_message_en
        self.abstention_message_ta = abstention_message_ta

    def to_dict(self):
        return {
            "should_abstain": self.should_abstain,
            "reason": self.reason,
            "missing_information": self.missing_information,
            "abstention_message_en": self.abstention_message_en,
            "abstention_message_ta": self.abstention_message_ta
        }

class AbstentionEngine:
    OOD_KEYWORDS = [
        "flying car", "flying cars", "mars", "space travel", "crypto",
        "bitcoin", "lottery", "alien", "செவ்வாய்", "விண்கலம்"
    ]

    @classmethod
    def get_min_similarity_for_model(cls, model_name: Optional[str] = None) -> float:
        name = (model_name or settings.EMBEDDING_MODEL or "").lower()
        if "e5" in name:
            return float(settings.ABSTENTION_MIN_SIMILARITY_E5_SMALL)
        return float(settings.ABSTENTION_MIN_SIMILARITY_MINILM)

    @classmethod
    def get_min_similarity(cls) -> float:
        if settings.ABSTENTION_MIN_SIMILARITY is not None:
            return float(settings.ABSTENTION_MIN_SIMILARITY)
        return cls.get_min_similarity_for_model(settings.EMBEDDING_MODEL)

    @classmethod
    def evaluate_abstention(
        cls,
        query: str,
        retrieved_passages: List[VectorSearchResult],
        verified_claims: Optional[List[VerifiedClaimResult]] = None,
        min_similarity: Optional[float] = None,
        use_keyword_gate: bool = True,
    ) -> AbstentionDecision:
        threshold = cls.get_min_similarity() if min_similarity is None else float(min_similarity)

        # Case 0: Optional out-of-domain keyword gate
        query_lower = query.lower()
        if use_keyword_gate and any(kw in query_lower for kw in cls.OOD_KEYWORDS):
            return AbstentionDecision(
                should_abstain=True,
                reason="OUT_OF_DOMAIN_QUERY",
                missing_information="Inquiry pertains to topics outside verified public welfare schemes.",
                abstention_message_en=(
                    "I cannot verify an answer to your query from the authoritative government documents in the repository. "
                    "To prevent misinformation, I am abstaining from generating a speculative response. "
                    "Please check the official Tamil Nadu / Central government portals (www.tn.gov.in / www.india.gov.in) for latest notifications."
                ),
                abstention_message_ta=(
                    "இந்தக் கேள்விக்கான அதிகாரப்பூர்வ அரசு ஆவணங்கள் அல்லது அரசாணைகள் சரிபார்க்கப்பட்ட தகவல் தொகுப்பில் கிடைக்கவில்லை. "
                    "தவறான தகவல்களைத் தவிர்க்கும் வகையில், ஊக அடிப்படையிலான பதிலை வழங்குவதைத் தவிர்க்கிறேன். "
                    "சமீபத்திய அறிவிப்புகளுக்கு தமிழ்நாடு / மத்திய அரசின் அதிகாரப்பூர்வ இணையதளங்களை அணுகவும்."
                )
            )

        # Case 1: No passages retrieved or very low retrieval similarity
        if not retrieved_passages:
            return AbstentionDecision(
                should_abstain=True,
                reason="INSUFFICIENT_RETRIEVAL_EVIDENCE",
                missing_information="No authoritative government circulars or official orders matching this inquiry exist in the verified knowledge base.",
                abstention_message_en=(
                    "I cannot verify an answer to your query from the authoritative government documents in the repository. "
                    "To prevent misinformation, I am abstaining from generating a speculative response. "
                    "Please check the official Tamil Nadu / Central government portals (www.tn.gov.in / www.india.gov.in) for latest notifications."
                ),
                abstention_message_ta=(
                    "இந்தக் கேள்விக்கான அதிகாரப்பூர்வ அரசு ஆவணங்கள் அல்லது அரசாணைகள் சரிபார்க்கப்பட்ட தகவல் தொகுப்பில் கிடைக்கவில்லை. "
                    "தவறான தகவல்களைத் தவிர்க்கும் வகையில், ஊக அடிப்படையிலான பதிலை வழங்குவதைத் தவிர்க்கிறேன். "
                    "சமீபத்திய அறிவிப்புகளுக்கு தமிழ்நாடு / மத்திய அரசின் அதிகாரப்பூர்வ இணையதளங்களை அணுகவும்."
                )
            )

        top_score = max([p.score for p in retrieved_passages])
        if top_score < threshold:
            return AbstentionDecision(
                should_abstain=True,
                reason="LOW_RETRIEVAL_CONFIDENCE",
                missing_information=f"Top retrieved passage relevance ({top_score:.2f}) is below the evidence threshold ({threshold:.2f}).",
                abstention_message_en=(
                    "The retrieved government documents do not contain sufficiently direct evidence to answer your specific question. "
                    "I am abstaining rather than providing potentially misleading guidance."
                ),
                abstention_message_ta=(
                    "மீட்டெடுக்கப்பட்ட அரசு ஆவணங்களில் உங்கள் குறிப்பிட்ட கேள்விக்கு நேரடி ஆதாரம் போதுமானதாக இல்லை. "
                    "தவறான வழிகாட்டுதலைத் தவிர்க்கும் நோக்கில் இதற்குப் பதிலளிப்பது தவிர்க்கப்படுகிறது."
                )
            )

        # Case 2: Claim verification check (if claims already analyzed)
        if verified_claims:
            supported_count = sum(1 for c in verified_claims if c.status in ["supported", "partially_supported"])
            ratio = supported_count / len(verified_claims) if len(verified_claims) > 0 else 0.0

            if ratio < settings.ABSTENTION_RATIO_THRESHOLD:
                unsupported_claims = [c.claim_text for c in verified_claims if c.status == "unsupported"]
                return AbstentionDecision(
                    should_abstain=True,
                    reason="UNVERIFIED_CLAIMS_THRESHOLD_EXCEEDED",
                    missing_information=f"Only {ratio:.0%} of asserted claims could be verified against retrieved G.O. passages. Unsupported assertions: {'; '.join(unsupported_claims[:2])}",
                    abstention_message_en=(
                        "Crucial aspects of the generated answer could not be substantiated against official G.O. paragraphs. "
                        "The system has withheld the unverified claims to maintain complete evidence integrity."
                    ),
                    abstention_message_ta=(
                        "பதிலின் முக்கிய அம்சங்கள் அதிகாரப்பூர்வ அரசாணைப் பத்திகளுடன் முழுமையாகப் பொருந்தவில்லை. "
                        "உண்மைத் தன்மையைப் பாதுகாக்க இந்தத் தகவல் நிறுத்தி வைக்கப்படுகிறது."
                    )
                )

        return AbstentionDecision(should_abstain=False)
