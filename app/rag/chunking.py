"""Split policy document text into section-based chunks."""

import re
from dataclasses import dataclass

# Section headings look like "2. Coverage Rules": short, numbered, no sentence punctuation.
SECTION_HEADING = re.compile(r"^\d+\.\s+[A-Z][^.,:]*$")
MAX_HEADING_WORDS = 6
FIRST_SECTION_NAME = "Policy Summary"
MAX_CHUNK_CHARS = 1500


@dataclass(frozen=True)
class Chunk:
    section: str
    content: str


def chunk_policy_text(text: str) -> list[Chunk]:
    chunks: list[Chunk] = []
    for section, lines in split_sections(text):
        for content in pack_lines(lines):
            chunks.append(Chunk(section=section, content=content))
    return chunks


def is_heading(line: str) -> bool:
    return bool(SECTION_HEADING.match(line)) and len(line.split()) <= MAX_HEADING_WORDS


def split_sections(text: str) -> list[tuple[str, list[str]]]:
    sections: list[tuple[str, list[str]]] = [(FIRST_SECTION_NAME, [])]
    for line in (raw.strip() for raw in text.splitlines()):
        if not line:
            continue
        if is_heading(line):
            sections.append((line, [line]))
        else:
            sections[-1][1].append(line)
    return [(name, lines) for name, lines in sections if lines]


def pack_lines(lines: list[str]) -> list[str]:
    """Join lines into chunks of at most MAX_CHUNK_CHARS (a longer single line stays whole)."""
    chunks: list[str] = []
    current: list[str] = []
    for line in lines:
        if current and len("\n".join(current + [line])) > MAX_CHUNK_CHARS:
            chunks.append("\n".join(current))
            current = []
        current.append(line)
    if current:
        chunks.append("\n".join(current))
    return chunks
