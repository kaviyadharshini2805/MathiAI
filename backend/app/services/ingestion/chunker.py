import re
from typing import List, Dict, Any
from app.services.ingestion.pdf_extractor import ExtractedDocument

class TextChunk:
    def __init__(self, page_number: int, chunk_index: int, content: str, section_heading: str = None):
        self.page_number = page_number
        self.chunk_index = chunk_index
        self.content = content
        self.section_heading = section_heading

class PageAwareChunker:
    def __init__(self, target_chunk_size: int = 500, overlap: int = 80):
        self.target_chunk_size = target_chunk_size
        self.overlap = overlap

    def chunk_document(self, doc: ExtractedDocument) -> List[TextChunk]:
        chunks: List[TextChunk] = []
        global_chunk_idx = 0

        for page in doc.pages:
            page_text = page.text
            if not page_text:
                continue

            # Identify headings using simple regex heuristics
            paragraphs = page_text.split("\n\n")
            current_heading = "General"

            for para in paragraphs:
                para = para.strip()
                if not para:
                    continue

                # Check if this paragraph is a section heading
                if re.match(r"^(Clause\s+\d+(\.\d+)?|\d+\.\s+[A-Z]|Section\s+\d+)", para, re.IGNORECASE) and len(para) < 120:
                    current_heading = para
                    continue

                # If paragraph fits target size, keep as single chunk
                if len(para) <= self.target_chunk_size:
                    chunks.append(TextChunk(
                        page_number=page.page_number,
                        chunk_index=global_chunk_idx,
                        content=para,
                        section_heading=current_heading
                    ))
                    global_chunk_idx += 1
                else:
                    # Split into sub-chunks with overlap on sentence boundaries
                    sentences = re.split(r"(?<=[.!?])\s+", para)
                    current_chunk_text = ""

                    for sent in sentences:
                        if len(current_chunk_text) + len(sent) > self.target_chunk_size and current_chunk_text:
                            chunks.append(TextChunk(
                                page_number=page.page_number,
                                chunk_index=global_chunk_idx,
                                content=current_chunk_text.strip(),
                                section_heading=current_heading
                            ))
                            global_chunk_idx += 1
                            # Retain overlap from end of previous chunk
                            words = current_chunk_text.split()
                            overlap_text = " ".join(words[-10:]) if len(words) >= 10 else ""
                            current_chunk_text = overlap_text + " " + sent
                        else:
                            current_chunk_text = (current_chunk_text + " " + sent).strip()

                    if current_chunk_text:
                        chunks.append(TextChunk(
                            page_number=page.page_number,
                            chunk_index=global_chunk_idx,
                            content=current_chunk_text.strip(),
                            section_heading=current_heading
                        ))
                        global_chunk_idx += 1

        return chunks
