import re

class LanguageDetector:
    TAMIL_REGEX = re.compile(r"[\u0B80-\u0BFF]")
    HINDI_REGEX = re.compile(r"[\u0900-\u097F]")

    @classmethod
    def detect_language(cls, text: str) -> str:
        """
        Returns ISO code: 'ta' (Tamil), 'hi' (Hindi), or 'en' (English).
        """
        if not text or not text.strip():
            return "en"

        tamil_count = len(cls.TAMIL_REGEX.findall(text))
        hindi_count = len(cls.HINDI_REGEX.findall(text))
        total_letters = len(re.findall(r"\w", text))

        if total_letters == 0:
            return "en"

        if (tamil_count / total_letters) > 0.15:
            return "ta"
        if (hindi_count / total_letters) > 0.15:
            return "hi"
        return "en"
