import os
import re
from abc import ABC, abstractmethod
from typing import Any, Dict, List, Optional

import numpy as np

from app.config import settings
from app.services.vector_store.chroma_service import VectorSearchResult
from app.services.vector_store.embedder import MultilingualEmbedder, is_e5_model, resolve_local_model_path

NLI_MODEL_REPO = "MoritzLaurer/multilingual-MiniLMv2-L6-mnli-xnli"


class VerifiedClaimResult:
    def __init__(
        self,
        claim_text: str,
        status: str,  # "supported", "partially_supported", "contradicted", "unsupported"
        confidence: float,
        source_doc_number: Optional[str] = None,
        source_page: Optional[int] = None,
        evidence_excerpt: Optional[str] = None,
    ):
        self.claim_text = claim_text
        self.status = status
        self.confidence = confidence
        self.source_doc_number = source_doc_number
        self.source_page = source_page
        self.evidence_excerpt = evidence_excerpt

    def to_dict(self) -> Dict[str, Any]:
        return {
            "claim_text": self.claim_text,
            "status": self.status,
            "confidence": round(self.confidence, 4),
            "source_doc_number": self.source_doc_number,
            "source_page": self.source_page,
            "evidence_excerpt": self.evidence_excerpt,
        }


class BaseClaimVerifier(ABC):
    @abstractmethod
    def verify_claims(
        self,
        claims: List[str],
        retrieved_passages: List[VectorSearchResult],
    ) -> List[VerifiedClaimResult]:
        pass


class CosineClaimVerifier(BaseClaimVerifier):
    """Existing cosine-similarity + numeric alignment + polarity heuristic verifier."""

    def __init__(
        self,
        embedder: Optional[MultilingualEmbedder] = None,
        entailment_threshold: Optional[float] = None,
        partial_threshold: Optional[float] = None,
    ):
        self.embedder = embedder or MultilingualEmbedder()
        self.entailment_threshold = entailment_threshold
        self.partial_threshold = partial_threshold

    def _thresholds(self):
        if self.entailment_threshold is not None and self.partial_threshold is not None:
            return self.entailment_threshold, self.partial_threshold
        if is_e5_model(getattr(self.embedder, "model_name", settings.EMBEDDING_MODEL)):
            return settings.CLAIM_ENTAILMENT_THRESHOLD_E5, settings.CLAIM_PARTIAL_THRESHOLD_E5
        return settings.CLAIM_ENTAILMENT_THRESHOLD, settings.CLAIM_PARTIAL_THRESHOLD

    @staticmethod
    def _extract_numbers(text: str) -> set:
        cleaned = text.replace(",", "")
        return set(re.findall(r"\b\d+(?:\.\d+)?\b", cleaned))

    @staticmethod
    def _detect_negation_conflict(claim: str, evidence: str) -> bool:
        claim_lower = claim.lower()
        evidence_lower = evidence.lower()

        ineligible_claim = any(w in claim_lower for w in ["ineligible", "not eligible", "cannot", "excluded", "exempted"])
        eligible_evidence = any(w in evidence_lower for w in ["fully eligible", "entitled", "sanction to expand", "declared eligible"])
        if ineligible_claim and eligible_evidence:
            return True

        eligible_claim = any(w in claim_lower for w in ["is eligible", "can apply", "are entitled", "eligible for"])
        ineligible_evidence = any(w in evidence_lower for w in ["strictly ineligible", "strictly excluded", "not eligible", "ineligible under"])
        if eligible_claim and ineligible_evidence:
            claim_words = set(re.findall(r"\w+", claim_lower))
            evidence_words = set(re.findall(r"\w+", evidence_lower))
            if len(claim_words.intersection(evidence_words)) >= 3:
                return True

        return False

    def verify_claims(
        self,
        claims: List[str],
        retrieved_passages: List[VectorSearchResult],
    ) -> List[VerifiedClaimResult]:
        if not claims:
            return []
        if not retrieved_passages:
            return [
                VerifiedClaimResult(
                    claim_text=c,
                    status="unsupported",
                    confidence=0.0,
                    evidence_excerpt="No authoritative source passages were retrieved.",
                )
                for c in claims
            ]

        entail_t, partial_t = self._thresholds()
        claim_embeddings = np.array(self.embedder.embed_texts(claims))
        passage_texts = [p.content for p in retrieved_passages]
        passage_embeddings = np.array(self.embedder.embed_texts(passage_texts))
        similarity_matrix = np.dot(claim_embeddings, passage_embeddings.T)

        results: List[VerifiedClaimResult] = []
        for c_idx, claim in enumerate(claims):
            best_p_idx = int(np.argmax(similarity_matrix[c_idx]))
            base_similarity = float(similarity_matrix[c_idx][best_p_idx])
            best_passage = retrieved_passages[best_p_idx]
            evidence_content = best_passage.content

            claim_nums = self._extract_numbers(claim)
            evidence_nums = self._extract_numbers(evidence_content)
            has_conflict = self._detect_negation_conflict(claim, evidence_content)

            if has_conflict:
                status = "contradicted"
                confidence = max(0.75, base_similarity)
            else:
                if claim_nums:
                    num_overlap = claim_nums.intersection(evidence_nums)
                    if num_overlap:
                        effective_confidence = min(1.0, base_similarity + 0.15)
                    else:
                        effective_confidence = min(0.35, base_similarity * 0.5)
                else:
                    effective_confidence = base_similarity

                if effective_confidence >= entail_t:
                    status = "supported"
                elif effective_confidence >= partial_t:
                    status = "partially_supported"
                else:
                    status = "unsupported"
                confidence = effective_confidence

            excerpt = evidence_content[:200] + "..." if len(evidence_content) > 200 else evidence_content
            results.append(
                VerifiedClaimResult(
                    claim_text=claim,
                    status=status,
                    confidence=confidence,
                    source_doc_number=best_passage.doc_number,
                    source_page=best_passage.page_number,
                    evidence_excerpt=excerpt,
                )
            )
        return results


class NeuralNLIVerifier(BaseClaimVerifier):
    """
    Multilingual NLI claim verifier using MoritzLaurer/multilingual-MiniLMv2-L6-mnli-xnli.
    Strict label mapping: entailment -> supported, contradiction -> contradicted, neutral -> unsupported.
    """

    def __init__(
        self,
        model_name: str = NLI_MODEL_REPO,
        entail_cutoff: float = 0.50,
        contra_cutoff: float = 0.50,
    ):
        self.model_name = model_name
        self.entail_cutoff = entail_cutoff
        self.contra_cutoff = contra_cutoff
        self._tokenizer = None
        self._model = None
        self._label_map: Dict[int, str] = {}

    def _lazy_load(self):
        if self._model is not None:
            return
        os.environ["HF_HUB_OFFLINE"] = "1"
        os.environ["TRANSFORMERS_OFFLINE"] = "1"
        import torch
        from transformers import AutoModelForSequenceClassification, AutoTokenizer

        load_path = resolve_local_model_path(self.model_name)
        self._tokenizer = AutoTokenizer.from_pretrained(load_path, local_files_only=True)
        self._model = AutoModelForSequenceClassification.from_pretrained(load_path, local_files_only=True)
        self._model.eval()
        self._label_map = {int(k): v.lower() for k, v in self._model.config.id2label.items()}

    def score_pair(self, premise: str, hypothesis: str) -> Dict[str, float]:
        self._lazy_load()
        import torch

        inputs = self._tokenizer(premise, hypothesis, truncation=True, max_length=384, return_tensors="pt")
        with torch.no_grad():
            logits = self._model(**inputs).logits[0]
            probs = torch.softmax(logits, dim=-1).tolist()
        return {self._label_map[i]: float(probs[i]) for i in range(len(probs))}

    def map_probs_to_label(self, probs: Dict[str, float]) -> (str, float):
        p_ent = probs.get("entailment", 0.0)
        p_con = probs.get("contradiction", 0.0)
        p_neu = probs.get("neutral", 0.0)
        if p_con >= self.contra_cutoff and p_con >= p_ent:
            return "contradicted", p_con
        if p_ent >= self.entail_cutoff and p_ent > p_con:
            return "supported", p_ent
        return "unsupported", max(p_neu, 1.0 - max(p_ent, p_con))

    def verify_claims(
        self,
        claims: List[str],
        retrieved_passages: List[VectorSearchResult],
    ) -> List[VerifiedClaimResult]:
        if not claims:
            return []
        if not retrieved_passages:
            return [
                VerifiedClaimResult(claim_text=c, status="unsupported", confidence=0.0, evidence_excerpt="No authoritative source passages retrieved.")
                for c in claims
            ]

        results: List[VerifiedClaimResult] = []
        for claim in claims:
            best_label = "unsupported"
            best_conf = 0.0
            best_p = retrieved_passages[0]
            best_rank_score = -1.0
            for p in retrieved_passages:
                probs = self.score_pair(p.content, claim)
                lbl, conf = self.map_probs_to_label(probs)
                # Prefer contradicted or supported over neutral when selecting top evidence passage
                priority = 2 if lbl == "contradicted" else (1 if lbl == "supported" else 0)
                rank_score = priority + conf
                if rank_score > best_rank_score:
                    best_rank_score = rank_score
                    best_label = lbl
                    best_conf = conf
                    best_p = p
            excerpt = best_p.content[:200] + "..." if len(best_p.content) > 200 else best_p.content
            results.append(
                VerifiedClaimResult(
                    claim_text=claim,
                    status=best_label,
                    confidence=best_conf,
                    source_doc_number=best_p.doc_number,
                    source_page=best_p.page_number,
                    evidence_excerpt=excerpt,
                )
            )
        return results


class HybridClaimVerifier(BaseClaimVerifier):
    """Combines numeric-mismatch guardrail with neural NLI probabilities."""

    def __init__(
        self,
        nli_verifier: Optional[NeuralNLIVerifier] = None,
        cosine_verifier: Optional[CosineClaimVerifier] = None,
    ):
        self.nli = nli_verifier or NeuralNLIVerifier()
        self.cosine = cosine_verifier

    def verify_claims(
        self,
        claims: List[str],
        retrieved_passages: List[VectorSearchResult],
    ) -> List[VerifiedClaimResult]:
        nli_results = self.nli.verify_claims(claims, retrieved_passages)
        out: List[VerifiedClaimResult] = []
        for res in nli_results:
            claim_nums = CosineClaimVerifier._extract_numbers(res.claim_text)
            best_ev = res.evidence_excerpt or ""
            ev_nums = CosineClaimVerifier._extract_numbers(" ".join(p.content for p in retrieved_passages))
            # If neural NLI says supported, guard against phantom/changed numbers absent from all evidence
            if res.status == "supported" and claim_nums and not claim_nums.issubset(ev_nums):
                res.status = "unsupported"
                res.confidence = round(min(res.confidence, 0.45), 4)
            out.append(res)
        return out


# Backwards-compatible alias preserving all existing imports & tests
NLIVerifier = CosineClaimVerifier


def get_claim_verifier(mode: Optional[str] = None) -> BaseClaimVerifier:
    m = (mode or settings.CLAIM_VERIFIER_MODE or "cosine").lower()
    if m == "nli":
        return NeuralNLIVerifier()
    if m == "hybrid":
        return HybridClaimVerifier()
    return CosineClaimVerifier()
