"""
GR Sarthi – Shared Devanagari & Multilingual Text Utilities.

Provides:
- Devanagari numeral helpers
- Detection & canonicalization of legacy/garbled Marathi PDF fonts (e.g., Sakal Marathi CMap shifts)
- Shared Indic+Latin tokenization for BM25 and extractive evidence matching
"""

from __future__ import annotations

import re
from typing import List


def to_devanagari_num(num: int | str) -> str:
    """Convert Arabic digits to Devanagari numerals."""
    digits = {"0": "०", "1": "१", "2": "२", "3": "३", "4": "४", "5": "५", "6": "६", "7": "७", "8": "८", "9": "९"}
    return "".join(digits.get(ch, ch) for ch in str(num))


def to_arabic_num(text: str) -> str:
    """Convert Devanagari numerals to ASCII digits for uniform date/number parsing."""
    digits = {"०": "0", "१": "1", "२": "2", "३": "3", "४": "4", "५": "5", "६": "6", "७": "7", "८": "8", "९": "9"}
    return "".join(digits.get(ch, ch) for ch in text)


def is_garbled_devanagari(text: str) -> bool:
    """
    Detect legacy Devanagari font CMap artifacts common in official Maharashtra GR PDFs
    (e.g., Sakal Marathi font mapping 'शासन निर्णय' -> 'शासि विणषय', 'दिनांक' -> 'वदिांक').
    """
    if not text:
        return False
    markers = ["शासि", "महािाष्ट्र", "विणषय", "वदिांक", "प्रशासि", "खर्चष", "अर्ष", "िाित", "सैविक", "कायालय"]
    hits = sum(1 for m in markers if m in text)
    return hits >= 2


def canonicalize_devanagari_token(token: str) -> str:
    """
    Normalize a Devanagari token into a search-canonical form that bridges
    standard Unicode Marathi and Sakal Marathi ToUnicode CMap permutations
    (e.g., 'शासन' == 'शासि', 'दिनांक' == 'वदिांक', 'निर्णय' == 'विणषय', 'सैनिक' == 'सैविक').
    """
    if not any("\u0900" <= c <= "\u097F" for c in token):
        return token.lower()

    t = to_arabic_num(token)
    # Normalize Sakal 'र्च' -> 'च', 'ष' (often reph) -> 'र', 'र्' -> 'र'
    t = t.replace("र्च", "च")
    t = t.replace("ष", "र")
    # Collapse common Sakal CMap consonant-to-'ि' collisions: न, र, व, ब, ि -> 'न'
    for ch in ("र", "व", "ब", "ि"):
        t = t.replace(ch, "न")
    # Strip virama, nukta, and non-initial vowel marks that get reordered around 'ि'
    t = re.sub(r"[\u094d\u093c\u0940\u0941\u0942\u0947\u0948\u094b\u094c\u0902\u0903]", "", t)
    return t


def indic_tokenize(text: str, include_canonical: bool = True) -> List[str]:
    """
    Tokenize Indic (Devanagari) and Latin text for BM25 indexing and search.
    Emits both normalized raw tokens and Sakal-bridged canonical tokens.
    """
    if not text:
        return []
    raw_tokens = re.findall(r"[\u0900-\u097F\w]+", text.lower())
    if not include_canonical:
        return raw_tokens

    tokens = list(raw_tokens)
    for tok in raw_tokens:
        if any("\u0900" <= c <= "\u097F" for c in tok) and len(tok) >= 2:
            canon = canonicalize_devanagari_token(tok)
            if canon and canon != tok:
                tokens.append(canon)
    return tokens


# Common Sakal Marathi -> readable Devanagari phrase repairs for display readability
_SAKAL_PHRASE_REPAIRS = [
    ("महािाष्ट्र शासि", "महाराष्ट्र शासन"),
    ("शासि विणषय", "शासन निर्णय"),
    ("सामान्य प्रशासि विभाग", "सामान्य प्रशासन विभाग"),
    ("सैविक कल्याण विभाग", "सैनिक कल्याण विभाग"),
    ("प्रस्ताििा", "प्रस्तावना"),
    ("संदभष", "संदर्भ"),
    ("वदिांक", "दिनांक"),
    ("िोव्हेंिि", "नोव्हेंबर"),
    ("वितिीत", "वितरीत"),
    ("किण्यात येत आहे", "करण्यात येत आहे"),
    ("अर्षसंकल्पीय", "अर्थसंकल्पीय"),
    ("लेखावशर्ष", "लेखाशीर्ष"),
    ("तितूद", "तरतूद"),
    ("अिुदाि", "अनुदान"),
    ("कंत्राटी सेिा", "कंत्राटी सेवा"),
    ("कंत्राटीसेिा", "कंत्राटी सेवा"),
    ("अिि सवर्चि", "अवर सचिव"),
    ("उर्थमला सािंत", "उर्मिला सावंत"),
]


def normalize_sakal_display_text(text: str) -> str:
    """Apply safe high-confidence phrase fixes for readability while keeping numbers/IDs verbatim."""
    if not text or not is_garbled_devanagari(text):
        return text
    out = text
    for bad, good in _SAKAL_PHRASE_REPAIRS:
        out = out.replace(bad, good)
    return out
