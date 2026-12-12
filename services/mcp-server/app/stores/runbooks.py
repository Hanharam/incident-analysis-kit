"""대응 문서의 로컬 키워드 검색.

조사와 어미가 달라도 찾을 수 있게 단어를 두 글자씩 겹쳐 잘라 BM25로 점수를 매긴다.
"""

import math
import re
from collections import Counter
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any

from app.config import get_settings
from app.stores.http import unavailable

K1, B = 1.5, 0.75


@dataclass(frozen=True)
class Section:
    document: str
    title: str
    heading: str
    text: str
    terms: Counter[str]


def search(query: str, limit: int) -> list[dict[str, Any]]:
    """관련 있는 부분을 점수순으로 돌려준다. 문서는 ## 제목 단위로 나눈다."""
    sections = _load(get_settings().runbook_dir)
    if not sections:
        raise unavailable("대응 문서")
    average = sum(s.terms.total() for s in sections) / len(sections)
    frequency = Counter(term for s in sections for term in s.terms)

    def score(section: Section) -> float:
        total = 0.0
        for term in set(_terms(query)):
            count = section.terms[term]
            if count:
                idf = math.log(1 + (len(sections) - frequency[term] + 0.5) / (frequency[term] + 0.5))
                length = 1 - B + B * section.terms.total() / average
                total += idf * count * (K1 + 1) / (count + K1 * length)
        return total

    ranked = sorted(((score(s), s) for s in sections), key=lambda item: -item[0])
    return [
        {"document": s.document, "title": s.title, "section": s.heading, "excerpt": s.text, "score": round(value, 2)}
        for value, s in ranked[:limit]
        if value > 0
    ]


@lru_cache
def _load(directory: Path) -> list[Section]:
    sections = []
    for path in sorted(directory.glob("*.md")):
        if path.name == "README.md":
            continue
        title, _, body = path.read_text(encoding="utf-8").partition("\n")
        title = title.lstrip("# ").strip()
        intro, *parts = re.split(r"^## ", body, flags=re.M)
        for part in [f"개요\n{intro}", *parts]:
            heading, _, text = part.partition("\n")
            if not (text := text.strip()):
                continue
            # 제목과 문서 이름도 검색 대상이다
            terms = Counter(_terms(f"{title} {heading} {text}"))
            sections.append(Section(path.name, title, heading.strip(), text, terms))
    return sections


def _terms(text: str) -> list[str]:
    terms = []
    for word in re.findall(r"[0-9a-z]+|[가-힣]+", text.lower()):
        if re.match("[가-힣]", word) and len(word) > 2:
            terms.extend(word[i : i + 2] for i in range(len(word) - 1))
        else:
            terms.append(word)
    return terms
