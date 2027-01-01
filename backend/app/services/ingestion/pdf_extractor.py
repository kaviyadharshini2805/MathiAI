import hashlib
import os
from typing import List, Dict, Any
from pypdf import PdfReader

class ExtractedPage:
    def __init__(self, page_number: int, text: str):
        self.page_number = page_number
        self.text = text

class ExtractedDocument:
    def __init__(self, file_path: str, pages: List[ExtractedPage], total_pages: int, sha256_hash: str):
        self.file_path = file_path
        self.pages = pages
        self.total_pages = total_pages
        self.sha256_hash = sha256_hash

class PDFExtractor:
    @staticmethod
    def compute_sha256(file_path: str) -> str:
        sha256 = hashlib.sha256()
        with open(file_path, "rb") as f:
            while chunk := f.read(8192):
                sha256.update(chunk)
        return sha256.hexdigest()

    @classmethod
    def extract_from_pdf(cls, file_path: str) -> ExtractedDocument:
        if not os.path.exists(file_path):
            raise FileNotFoundError(f"Document not found at: {file_path}")

        file_hash = cls.compute_sha256(file_path)
        reader = PdfReader(file_path)
        total_pages = len(reader.pages)
        pages: List[ExtractedPage] = []

        for idx, page in enumerate(reader.pages):
            page_text = page.extract_text() or ""
            # Clean up whitespace while preserving paragraphs
            cleaned_text = "\n".join([line.strip() for line in page_text.splitlines() if line.strip()])
            pages.append(ExtractedPage(page_number=idx + 1, text=cleaned_text))

        return ExtractedDocument(
            file_path=file_path,
            pages=pages,
            total_pages=total_pages,
            sha256_hash=file_hash
        )
