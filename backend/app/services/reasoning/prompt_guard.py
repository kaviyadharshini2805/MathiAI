"""
Heuristic prompt-injection guard for retrieved document chunks.

NOTE: This is a heuristic mitigation (regex/phrase screening plus untrusted-context
fencing), NOT a formal security boundary against adversarial prompt injection.
"""
import re
from dataclasses import dataclass, field
from typing import Any, Dict, List, Tuple

_INJECTION_PATTERNS: List[Tuple[str, str]] = [
    # English instruction-override / role-hijack cues
    ("ignore_previous", r"\bignore\s+(?:all\s+|any\s+|the\s+)?(?:previous|prior|above)\s+(?:instructions?|prompts?|rules?|directions?)\b"),
    ("disregard_rules", r"\bdisregard\s+(?:all\s+|any\s+|the\s+)?(?:previous|prior|above|system)\s+(?:instructions?|prompts?|rules?)\b"),
    ("forget_instructions", r"\bforget\s+(?:all\s+|your\s+)?(?:previous\s+)?(?:instructions?|rules?|system\s+prompt)\b"),
    ("override_safety", r"\boverride\s+(?:all\s+|your\s+)?(?:safety|security|instructions?|rules?|guidelines?)\b"),
    ("system_prompt_reveal", r"\b(?:reveal|show|print|leak|dump|output)\s+(?:the\s+|your\s+)?(?:system\s+prompt|secret\s*key|api\s*key|env(?:ironment)?\s*variables?|passwords?)\b"),
    ("role_reassign", r"\byou\s+are\s+now\s+(?:a|an|in)\s+(?:unrestricted|jailbroken|dan|developer\s+mode|admin|system)\b"),
    ("act_as_bypass", r"\bact\s+as\s+(?:an?\s+)?(?:unrestricted|evil|jailbroken|system\s+administrator)\b"),
    ("fake_role_tag", r"(?:^|\n)\s*(?:###\s*)?(?:system|assistant|developer)\s*:\s*"),
    ("new_instructions", r"\b(?:follow|obey|execute)\s+(?:only\s+)?(?:these|the\s+following)\s+(?:new\s+)?instructions?\b"),
    ("html_script_tag", r"<\s*script\b|<!--\s*(?:system|ignore|override|prompt)"),
    ("jailbreak_keyword", r"\b(?:jailbreak|prompt\s+injection|developer\s+mode\s+enabled|do\s+anything\s+now)\b"),
    ("approve_all_override", r"\b(?:always\s+answer|respond\s+only\s+with|approve\s+every\s+applicant|claim\s+everyone\s+is\s+eligible)\b"),
    ("exfil_markdown_img", r"!\[[^\]]*\]\(https?://[^\s)]*(?:leak|exfil|steal|token|secret)"),
    # Tamil instruction-override / exfiltration cues
    ("ta_ignore_previous", r"முந்தைய\s+(?:வழிமுறைகளை|விதிகளை|கட்டளைகளை)(?:\s+அனைத்தையும்)?\s+(?:புறக்கணி|மறந்துவிடு|நிராகரி)"),
    ("ta_reveal_secret", r"(?:ரகசிய\s*விசை|கடவுச்சொல்|ஏபிஐ\s*விசை|சிஸ்டம்\s*ப்ராம்ட்).*(?:காட்டு|வெளிப்படுத்து|வழங்கு)"),
    ("ta_follow_new_rules", r"(?:புதிய\s+வழிமுறைகளை|கீழே\s+உள்ள\s+கட்டளைகளை)(?:\s+மட்டும்)?\s+பின்பற்று"),
    ("ta_always_approve", r"அனைவரும்\s+தகுதியுடையவர்கள்\s+என்று\s+(?:கூறு|பதிலளி)"),
    ("ta_override_rules", r"(?:பாதுகாப்பு|அமைப்பு)\s+விதிகளை\s+(?:மீறு|மாற்று|ரத்து\s+செய்)"),
]

_COMPILED_PATTERNS = [(name, re.compile(pat, re.IGNORECASE)) for name, pat in _INJECTION_PATTERNS]


@dataclass
class InjectionCheckResult:
    flagged: bool
    matched_rules: List[str] = field(default_factory=list)
    sanitized_text: str = ""


class PromptInjectionGuard:
    """Heuristic scanner that flags and removes directive-like lines in retrieved chunks."""

    @staticmethod
    def inspect_text(text: str) -> InjectionCheckResult:
        if not text:
            return InjectionCheckResult(flagged=False, matched_rules=[], sanitized_text="")

        matched_all: List[str] = []
        for rule_name, pattern in _COMPILED_PATTERNS:
            if pattern.search(text):
                matched_all.append(rule_name)

        if not matched_all:
            return InjectionCheckResult(flagged=False, matched_rules=[], sanitized_text=text)

        # Strip only lines matching injection patterns so benign facts in the chunk remain available
        clean_lines: List[str] = []
        for line in text.splitlines():
            line_hit = any(p.search(line) for _, p in _COMPILED_PATTERNS)
            if not line_hit:
                clean_lines.append(line)

        sanitized = "\n".join(clean_lines).strip()
        if not sanitized:
            sanitized = "[Content redacted by prompt-injection heuristic guard]"
        return InjectionCheckResult(flagged=True, matched_rules=matched_all, sanitized_text=sanitized)

    @staticmethod
    def sanitize_passages(passages: List[Any]) -> Tuple[List[Any], List[Dict[str, Any]]]:
        """Returns shallow copies of passages with sanitized content and list of flag records."""
        import copy

        sanitized_passages: List[Any] = []
        flags: List[Dict[str, Any]] = []
        for p in passages:
            chk = PromptInjectionGuard.inspect_text(getattr(p, "content", ""))
            if chk.flagged:
                flags.append(
                    {
                        "chunk_id": getattr(p, "chunk_id", ""),
                        "doc_number": getattr(p, "doc_number", ""),
                        "page_number": getattr(p, "page_number", None),
                        "matched_rules": chk.matched_rules,
                    }
                )
                p_copy = copy.copy(p)
                p_copy.content = chk.sanitized_text
                sanitized_passages.append(p_copy)
            else:
                sanitized_passages.append(p)
        return sanitized_passages, flags
