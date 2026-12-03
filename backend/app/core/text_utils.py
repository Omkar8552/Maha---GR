"""
GR Sarthi – Shared Devanagari & Multilingual Text Utilities.

Provides:
- Devanagari numeral helpers
- Detection & multi-variant repair of legacy/garbled Marathi PDF fonts (Sakal Marathi CMap variants)
- PDF line-wrap joining while preserving headings, lists, and tables
- Shared Indic+Latin tokenization for BM25 and extractive evidence matching
"""

from __future__ import annotations

import re
from typing import List


def to_devanagari_num(num: int | str) -> str:
    """Convert Arabic digits to Devanagari numerals."""
    digits = {
        "0": "०", "1": "१", "2": "२", "3": "३", "4": "४",
        "5": "५", "6": "६", "7": "७", "8": "८", "9": "९",
    }
    return "".join(digits.get(ch, ch) for ch in str(num))


def to_arabic_num(text: str) -> str:
    """Convert Devanagari numerals to ASCII digits for uniform date/number parsing."""
    digits = {
        "०": "0", "१": "1", "२": "2", "३": "3", "४": "4",
        "५": "5", "६": "6", "७": "7", "८": "8", "९": "9",
    }
    return "".join(digits.get(ch, ch) for ch in text)


def is_garbled_devanagari(text: str) -> bool:
    """
    Detect legacy Devanagari font CMap artifacts common in official Maharashtra GR PDFs
    (Sakal Marathi ToUnicode CMap permutations across Word/PDF exporters).
    Covers both Variant A ('शासि', 'विणषय', 'वदिांक') and Variant B ('रवभाग', 'रनणयय', 'रदनांक').
    """
    if not text:
        return False

    variant_a_markers = [
        "शासि", "महािाष्ट्र", "विणषय", "वदिांक", "प्रशासि", "खर्चष", "अर्ष",
        "िाित", "सैविक", "कायालय", "अिुदाि", "वितिीत", "कविता", "तितूद",
        "िोव्हेंिि", "सि ", "िर्ष", "किण्या", "प्रस्ताििा", "संदभष",
    ]
    variant_b_markers = [
        "रवभाग", "रनणयय", "रदनांक", "अरधकारी", "अरतररक्त", "रनवडणूक",
        "मांत्रालय", "मुांबई", "सांकीणय", "रनयुक्ती", "पुनररक्षण", "अांमलबजावणी",
        "रडसेंबर", "कायक्रमा", "कालावधीकररता", "मारसक", "सांबांरधत", "रवभागीय",
        "रजल्हारधकारी", "सरचव",
    ]
    hits_a = sum(1 for m in variant_a_markers if m in text)
    hits_b = sum(1 for m in variant_b_markers if m in text)
    return hits_a >= 2 or hits_b >= 2


def canonicalize_devanagari_token(token: str) -> str:
    """
    Normalize a Devanagari token into a search-canonical form that bridges
    standard Unicode Marathi and Sakal Marathi ToUnicode CMap permutations
    (Variant A and Variant B).
    """
    if not any("\u0900" <= c <= "\u097F" for c in token):
        return token.lower()

    t = to_arabic_num(token)
    t = t.replace("र्च", "च")
    t = t.replace("ष", "र")
    t = t.replace("स्र्", "सथ")
    # Collapse common Sakal CMap consonant collisions across Variant A & B: न, र, व, ब, ि -> 'न'
    for ch in ("र", "व", "ब", "ि"):
        t = t.replace(ch, "न")
    # Strip virama, nukta, and non-initial vowel marks that reorder around 'ि'
    t = re.sub(r"[\u094d\u093c\u093e\u0940\u0941\u0942\u0947\u0948\u094b\u094c\u0902\u0903]", "", t)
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


# ── Comprehensive Sakal Marathi Repair Dictionaries ──────────────────

# Variant A: 'ि' replaces न/र/व/ब, 'ष' replaces reph र्, 'र्च'->'च', 'स्र्'->'स्थ'
_SAKAL_VARIANT_A_PHRASES = [
    ("महािाष्ट्र शासि", "महाराष्ट्र शासन"),
    ("महािाष्ट्रार्चे िाज्यपाल", "महाराष्ट्राचे राज्यपाल"),
    ("महािाष्ट्र", "महाराष्ट्र"),
    ("निर्णयाद्वािे", "निर्णयाद्वारे"),
    ("द्वािे", "द्वारे"),
    ("ि वित्तीय", "व वित्तीय"),
    ("आदेशािुसाि ि िािािे", "आदेशानुसार व नावाने"),
    ("शासि विणषय", "शासन निर्णय"),
    ("शासि पविपत्रक", "शासन परिपत्रक"),
    ("सामान्य प्रशासि विभाग", "सामान्य प्रशासन विभाग"),
    ("सैविक कल्याण विभाग", "सैनिक कल्याण विभाग"),
    ("वित्त विभागाकडूि", "वित्त विभागाकडून"),
    ("वित्त विभागार्चे", "वित्त विभागाचे"),
    ("सैविक कल्याण", "सैनिक कल्याण"),
    ("प्रस्ताििा", "प्रस्तावना"),
    ("संदभष", "संदर्भ"),
    ("वदिांक", "दिनांक"),
    ("िोव्हेंिि", "नोव्हेंबर"),
    ("वडसेंिि", "डिसेंबर"),
    ("जािेिािी", "जानेवारी"),
    ("फेब्रुिािी", "फेब्रुवारी"),
    ("एवप्रल", "एप्रिल"),
    ("सप्टेंिि", "सप्टेंबर"),
    ("ऑक्टोिि", "ऑक्टोबर"),
    ("वितिीत किण्यािाित", "वितरीत करण्याबाबत"),
    ("किण्यािाित", "करण्याबाबत"),
    ("किणेकिीता", "करण्याकरिता"),
    ("किण्यार्ची िाि", "करण्याची बाब"),
    ("विर्चािाधीि होती", "विचाराधीन होती"),
    ("वितिीत किण्यात येत आहे", "वितरीत करण्यात येत आहे"),
    ("किण्यात येत आहे", "करण्यात येत आहे"),
    ("किण्यात आली आहे", "करण्यात आली आहे"),
    ("वितिीत केले होते", "वितरीत केले होते"),
    ("वितिीत केलेले", "वितरीत केलेले"),
    ("वितवित किियार्चे", "वितरीत करावयाचे"),
    ("आतापयंत", "आतापर्यंत"),
    ("आतापिंत", "आतापर्यंत"),
    ("अर्षसंकल्पीय", "अर्थसंकल्पीय"),
    ("अर्षसंकल्पीत", "अर्थसंकल्पित"),
    ("अर्षसं-", "अर्थसं-"),
    ("अर्ष-", "अर्थ-"),
    ("लेखावशर्ांतगषत", "लेखाशीर्षांतर्गत"),
    ("लेखावशर्ाअंतगषत", "लेखाशीर्षाअंतर्गत"),
    ("लेखावशर्ाखाली", "लेखाशीर्षाखाली"),
    ("लेखावशर्ष", "लेखाशीर्ष"),
    ("प्रधािवशर्ष", "प्रधानशीर्ष"),
    ("आस्र्ापिेििील", "आस्थापनेवरील"),
    ("कायालयातील", "कार्यालयातील"),
    ("कायालयास", "कार्यालयास"),
    ("आर्थर्क िर्ात", "आर्थिक वर्षात"),
    ("वित्तीय िर्ष", "वित्तीय वर्ष"),
    ("सि 202", "सन 202"),
    ("सि २०२", "सन २०२"),
    ("िर्ात", "वर्षात"),
    ("िर्ष", "वर्ष"),
    ("कविता", "करिता"),
    ("किीता", "करिता"),
    ("कंत्राटी सेिेििील", "कंत्राटी सेवेतील"),
    ("कंत्राटीसेिा", "कंत्राटी सेवा"),
    ("कंत्राटी सेिा", "कंत्राटी सेवा"),
    ("खर्चार्ची प्रलंवित देयके", "खर्चाची प्रलंबित देयके"),
    ("प्रलंवित", "प्रलंबित"),
    ("सामावजक सुिक्षा ि कल्याण", "सामाजिक सुरक्षा व कल्याण"),
    ("सामावजक", "सामाजिक"),
    ("सुिक्षा", "सुरक्षा"),
    ("ि कल्याण", "व कल्याण"),
    ("6 िा मजला", "6 वा मजला"),
    ("वद.", "दि."),
    ("वितिण", "वितरण"),
    ("सवियंत्रण", "संनियंत्रण"),
    ("खर्चार्ची", "खर्चाची"),
    ("खर्चष भागविण्यासाठी", "खर्च भागविण्यासाठी"),
    ("खर्चष", "खर्च"),
    ("खर्ची", "खर्ची"),
    ("तितूदीमधूि", "तरतुदीमधून"),
    ("तितूद", "तरतूद"),
    ("अिुदाि िाटप", "अनुदान वाटप"),
    ("अिुदाि", "अनुदान"),
    ("विधी", "निधी"),
    ("वितिण ि सवियंत्रण", "वितरण व संनियंत्रण"),
    ("प्रणालीद्वािे", "प्रणालीद्वारे"),
    ("प्रणालीिि", "प्रणालीवर"),
    ("िीम्स", "बीम्स"),
    ("सामावजक सुिक्षा ि कल्याण", "सामाजिक सुरक्षा व कल्याण"),
    ("इति कायषक्रम", "इतर कार्यक्रम"),
    ("कायषक्रम", "कार्यक्रम"),
    ("पुढील विििणपत्रात", "पुढील विवरणपत्रात"),
    ("दशषविल्याप्रमाणे", "दर्शविल्याप्रमाणे"),
    ("दशषविण्यात यािा", "दर्शविण्यात यावा"),
    ("संकीणष", "संकीर्ण"),
    ("मासैक", "मासैक"),
    ("ििीि प्रशासि भिि", "नवीन प्रशासन भवन"),
    ("हुतात्मा िाजगुरु र्चौक", "हुतात्मा राजगुरू चौक"),
    ("मादाम कामा मागष", "मादाम कामा मार्ग"),
    ("मुंिई", "मुंबई"),
    ("िागपूि", "नागपूर"),
    ("पुणे", "पुणे"),
    ("यांर्चे पत्र", "यांचे पत्र"),
    ("यांिा", "यांना"),
    ("संर्चालक", "संचालक"),
    ("अक्षिी", "अक्षरी"),
    ("अठ्ठािीस", "अठ्ठावीस"),
    ("हजाि", "हजार"),
    ("मंजुि मुळ", "मंजूर मूळ"),
    ("उद्दीष्ट्ट", "उद्दिष्ट"),
    ("उपिोक्त", "उपरोक्त"),
    ("वितिीत कितेिेळी", "वितरीत करतेवेळी"),
    ("वियमपुसस्का", "नियमपुस्तिका"),
    ("वियम पुसस्तकेमध्ये", "नियम पुस्तिकेमध्ये"),
    ("अवधकाि", "अधिकार"),
    ("वियमांर्चे/सूर्चिांर्चे", "नियमांचे/सूचनांचे"),
    ("काटेकोिपणे पालि किािे", "काटेकोरपणे पालन करावे"),
    ("अटींच्या अधीतेिे", "अटींच्या अधीन राहून"),
    ("सदिील", "सदरील"),
    ("सदिर्चा", "सदरचा"),
    ("सदि शासि विणषय", "सदर शासन निर्णय"),
    ("यार्ची दक्षता घ्यािी", "याची दक्षता घ्यावी"),
    ("संकेतस्र्ळािि", "संकेतस्थळावर"),
    ("उपलब्ध किण्यात आला असूि", "उपलब्ध करण्यात आला असून"),
    ("त्यार्चा संकेताक", "त्याचा संकेतांक"),
    ("वडजीटल स्िाक्षिीिे साक्षांवकत करुि", "डिजिटल स्वाक्षरीने साक्षांकित करून"),
    ("काढण्यात येत आहे", "काढण्यात येत आहे"),
    ("उर्थमला सािंत", "उर्मिला सावंत"),
    ("अिि सवर्चि", "अवर सचिव"),
    ("महालेखापल", "महालेखापाल"),
    ("लेखापिीक्षा", "लेखापरीक्षा"),
    ("लेखा ि अिुज्ञेयता", "लेखा व अनुज्ञेयता"),
    ("स्र्ाविक विकाय लेखा पिीक्षा", "स्थानिक निकाय लेखा परीक्षा"),
    ("वजल्हा कोर्ागाि अवधकािी", "जिल्हा कोषागार अधिकारी"),
    ("वििडिस्ती", "निवडनस्ती"),
    ("प्रवत,", "प्रत,"),
    ("आवण", "आणि"),
    ("प्रा्त", "प्राप्त"),
    ("मोजणी िकाशा", "मोजणी नकाशा"),
    ("िगर विकास", "नगर विकास"),
    ("अिुज्ञेय", "अनुज्ञेय"),
]

# Variant B: 'र' before consonant replaces short 'ि', 'य' replaces reph 'र्', 'ां' replaces 'ं', 'ि' replaces 'ख'
_SAKAL_VARIANT_B_PHRASES = [
    ("सामान्य प्रशासन रवभाग", "सामान्य प्रशासन विभाग"),
    ("शासन रनणयय", "शासन निर्णय"),
    ("शासन रनणययान्वये", "शासन निर्णयान्वये"),
    ("रवभाग", "विभाग"),
    ("रवभागीय", "विभागीय"),
    ("रदनांक", "दिनांक"),
    ("रद.", "दि."),
    ("रडसेंबर", "डिसेंबर"),
    ("रडसेबर", "डिसेंबर"),
    ("पुनररक्षण", "पुनरीक्षण"),
    ("कायक्रमाच्या", "कार्यक्रमाच्या"),
    ("कायक्रमाची", "कार्यक्रमाची"),
    ("कायक्रमाचे", "कार्यक्रमाचे"),
    ("कालावधीकररता", "कालावधीकरिता"),
    ("रनयुक्त", "नियुक्त"),
    ("रनयुक्ती", "नियुक्ती"),
    ("अरतररक्त", "अतिरिक्त"),
    ("याव्यरतररक्त", "याव्यतिरिक्त"),
    ("रनयमत", "नियमित"),
    ("रनयरमत", "नियमित"),
    ("रनवडणूक", "निवडणूक"),
    ("रनवडणूका", "निवडणुका"),
    ("रनवडनस्ती", "निवडनस्ती"),
    ("अरधकारी", "अधिकारी"),
    ("रजल्हारधकारी", "जिल्हाधिकारी"),
    ("रजल्हा कोिा", "जिल्हा कोषागार"),
    ("रजल्हा", "जिल्हा"),
    ("अरधसूचनेन्वये", "अधिसूचनेन्वये"),
    ("अरधसूरचत", "अधिसूचित"),
    ("अरधदान", "अधिदान"),
    ("सांकीणय", "संकीर्ण"),
    ("मांत्रालय", "मंत्रालय"),
    ("मुांबई", "मुंबई"),
    ("अनुिांगाने", "अनुषंगाने"),
    ("अांमलबजावणीस", "अंमलबजावणीस"),
    ("अांमलबजावणी", "अंमलबजावणी"),
    ("मारसक", "मासिक"),
    ("देरिल", "देखील"),
    ("नरवन", "नवीन"),
    ("सुधाररत", "सुधारित"),
    ("सद्:स्स्थतीत", "सद्यःस्थितीत"),
    ("पयंत", "पर्यंत"),
    ("अिेरपयंतच", "अखेरपर्यंतच"),
    ("कायरत", "कार्यरत"),
    ("मानधनाबाबत", "मानधनाबाबत"),
    ("करण्याा़त", "करण्यात"),
    ("याद्ांचे", "याद्यांचे"),
    ("याद्ांच्या", "याद्यांच्या"),
    ("याद्ा", "याद्या"),
    ("रवशेि सिोल", "विशेष सखोल"),
    ("रवचाराधीन", "विचाराधीन"),
    ("रतमाही", "तिमाही"),
    ("मयादेत", "मर्यादेत"),
    ("रनदेशानुसार", "निदेशानुसार"),
    ("रनवासी", "निवासी"),
    ("पत् क्र", "पत्र क्र"),
    ("सा.प्र.रव.", "सा.प्र.वि."),
    ("लेिाशीिािाली", "लेखाशीर्षाखाली"),
    ("लेिापाल", "लेखापाल"),
    ("लेिा", "लेखा"),
    ("िचय", "खर्च"),
    ("कायालयीन", "कार्यालयीन"),
    ("सांगणक सांकेतांक", "संगणक संकेतांक"),
    ("सांकेतांक", "संकेतांक"),
    ("सांकेतस्थळावर", "संकेतस्थळावर"),
    ("सांबांरधत", "संबंधित"),
    ("आर्षथक विाच्या", "आर्थिक वर्षाच्या"),
    ("आर्षथक", "आर्थिक"),
    ("मांजूर", "मंजूर"),
    ("भागरवण्यात", "भागविण्यात"),
    ("रडजीटल", "डिजिटल"),
    ("रवक्रम रनकम", "विक्रम निकम"),
    ("अवर सरचव", "अवर सचिव"),
    ("रवत्त रवभाग", "वित्त विभाग"),
    ("सवय", "सर्व"),
    ("परीक्षा", "परीक्षा"),
]

# Pre-sort longest match first so longer phrases take precedence over sub-phrases
_SAKAL_VARIANT_A_PHRASES.sort(key=lambda x: len(x[0]), reverse=True)
_SAKAL_VARIANT_B_PHRASES.sort(key=lambda x: len(x[0]), reverse=True)


def normalize_sakal_display_text(text: str) -> str:
    """
    Apply high-confidence Sakal Marathi CMap repairs for both Variant A and Variant B
    while preserving numbers, dates, GR codes, URLs, and digital signature blocks verbatim.
    """
    if not text:
        return text

    # Preserve digital signature block lines untouched if present
    sig_marker = "Digitally signed by"
    sig_tail = ""
    body = text
    if sig_marker in text:
        idx = text.find(sig_marker)
        # Keep lines before signer name intact if possible
        body = text[:idx]
        sig_tail = text[idx:]

    if not is_garbled_devanagari(body):
        return text

    out = body
    for bad, good in _SAKAL_VARIANT_A_PHRASES:
        if bad in out:
            out = out.replace(bad, good)
    for bad, good in _SAKAL_VARIANT_B_PHRASES:
        if bad in out:
            out = out.replace(bad, good)

    # Safe regex fix for standalone 'पत्' not already followed by 'र'
    out = re.sub(r"पत्(?!र)", "पत्र", out)

    return out + sig_tail


def strip_digital_signature_noise(text: str) -> str:
    """Remove verbose X.509 certificate DN blocks from extracted PDF text for clean answers/summaries."""
    if not text:
        return ""
    lines = text.splitlines()
    cleaned = []
    skip_dn = False
    for line in lines:
        s = line.strip()
        if s.startswith("Digitally signed by ") or s.startswith("DN: c=IN"):
            skip_dn = True
            continue
        if skip_dn:
            if any(k in s for k in ("2.5.4.20=", "postalCode=", "serialNumber=", "cn=", "Date:", "Administration Dept", "GOVERNMENT OF MAHARASHTRA")):
                continue
            if len(s) <= 45 and s.isupper():
                continue
            skip_dn = False
        cleaned.append(line)
    return "\n".join(cleaned).strip()


def join_broken_pdf_lines(text: str) -> str:
    """
    Join artificially single-word/short-wrapped PDF lines into clean paragraphs
    while preserving headings, numbered clauses, blank lines, and tables.
    """
    if not text:
        return ""

    lines = [ln.rstrip() for ln in text.splitlines()]
    paragraphs: List[str] = []
    buf: List[str] = []

    def flush():
        if buf:
            paragraphs.append(" ".join(buf))
            buf.clear()

    heading_or_list_re = re.compile(
        r"^(?:"
        r"\d+(?:\.\d+)?[.)]\s*|"
        r"[१२३४५६७८९०]+(?:\.[१२३४५६७८९०]+)?[.)]\s*|"
        r"\(\d+\)\s*|"
        r"\([१२३४५६७८९०]+\)\s*|"
        r"[-•*]\s+|"
        r"अट\s*क्र\.|Condition\s*\d+|"
        r"प्रस्तावना|शासन\s*निर्णय|वाचा\s*:|संदर्भ\s*:|विषय\s*:|दिनांक\s*:|प्रत\s*[:,-]|"
        r"Subject\s*:|Reference\s*:|Date\s*:|ANNEXURE|परिशिष्ट"
        r")"
    )

    for ln in lines:
        stripped = ln.strip()
        if not stripped:
            flush()
            continue

        # Keep table-like or pipe-separated rows separate
        if "|" in stripped or stripped.count("\t") >= 2:
            flush()
            paragraphs.append(stripped)
            continue

        # Start new line for headings, list items, or short header lines ending with punctuation
        if heading_or_list_re.match(stripped):
            flush()
            buf.append(stripped)
            continue

        if buf:
            prev = buf[-1]
            # If previous line ended with sentence punctuation, flush if it looks like a header/standalone line
            if prev.endswith((".", "।", "॥", ":", ":-")) and len(prev) < 70:
                flush()
                buf.append(stripped)
            elif prev.endswith("-"):
                # Hyphenated line break (e.g. "2026-\n27" or "ऑक्टोबर-\n2026")
                buf[-1] = prev + stripped
            else:
                buf.append(stripped)
        else:
            buf.append(stripped)

    flush()
    return "\n\n".join(paragraphs)
