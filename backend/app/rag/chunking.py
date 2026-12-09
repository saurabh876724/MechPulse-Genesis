"""Sentence-aware text chunking that preserves page and section metadata."""

from __future__ import annotations

import re
from dataclasses import dataclass

from .extraction import ExtractedDocument, ExtractedSection

_SENTENCE_END = re.compile(r"(?<=[.!?])\s+|\n{2,}")


@dataclass(frozen=True)
class DocumentChunk:
    chunk_index: int
    text: str
    page_number: int | None = None
    section: str | None = None


def chunk_document(
    document: ExtractedDocument,
    *,
    chunk_size: int = 800,
    overlap: int = 120,
) -> list[DocumentChunk]:
    """Chunk each section independently; never merge across sections or pages."""
    if chunk_size < 1:
        raise ValueError("chunk_size must be positive.")
    if not 0 <= overlap < chunk_size:
        raise ValueError("overlap must be >= 0 and smaller than chunk_size.")

    chunks: list[DocumentChunk] = []
    seen: set[str] = set()
    for section in document.sections:
        for piece in _chunk_section(section, chunk_size, overlap):
            normalized = piece.strip()
            if not normalized or normalized in seen:
                continue
            seen.add(normalized)
            chunks.append(
                DocumentChunk(
                    chunk_index=len(chunks),
                    text=normalized,
                    page_number=section.page_number,
                    section=section.section,
                )
            )
    return chunks


def _chunk_section(section: ExtractedSection, chunk_size: int, overlap: int) -> list[str]:
    text = " ".join(section.text.split())
    if len(text) <= chunk_size:
        return [text]
    sentences = [sentence.strip() for sentence in _SENTENCE_END.split(text) if sentence.strip()]
    pieces: list[str] = []
    current = ""
    for sentence in sentences:
        candidate = f"{current} {sentence}".strip()
        if current and len(candidate) > chunk_size:
            pieces.append(current)
            tail = current[-overlap:] if overlap else ""
            current = f"{tail} {sentence}".strip()
        else:
            current = candidate
    if current:
        pieces.append(current)
    return pieces
