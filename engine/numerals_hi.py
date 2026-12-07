from __future__ import annotations

import re
from decimal import Decimal

_DEV_TO_ASCII = str.maketrans("०१२३४५६७८९", "0123456789")

# Standard Hindi 0-99 lexicon (Devanagari + common transliterated Hinglish forms)
_UNITS_HI: dict[str, int] = {
    "शून्य": 0, "सिफर": 0, "जीरो": 0,
    "एक": 1, "दो": 2, "तीन": 3, "चार": 4, "पांच": 5, "पाँच": 5,
    "छह": 6, "छः": 6, "छे": 6, "सात": 7, "आठ": 8, "नौ": 9,
    "दस": 10, "ग्यारह": 11, "बारह": 12, "तेरह": 13, "चौदह": 14,
    "पंद्रह": 15, "पन्द्रह": 15, "सोलह": 16, "सत्रह": 17, "अठारह": 18, "उन्नीस": 19,
    "बीस": 20, "इक्कीस": 21, "बाईस": 22, "तेईस": 23, "चौबीस": 24,
    "पच्चीस": 25, "छब्बीस": 26, "सत्ताईस": 27, "अट्ठाईस": 28, "उनतीस": 29,
    "तीस": 30, "इकतीस": 31, "बत्तीस": 32, "तैंतीस": 33, "चौंतीस": 34,
    "पैंतीस": 35, "छत्तीस": 36, "सैंतीस": 37, "अड़तीस": 38, "उनतालीस": 39,
    "चालीस": 40, "इकतालीस": 41, "बयालीस": 42, "बयालिस": 42, "तैंतालीस": 43, "चवालीस": 44,
    "पैंतालीस": 45, "छियालीस": 46, "सैंतालीस": 47, "अड़तालीस": 48, "उनचास": 49,
    "पचास": 50, "इक्यावन": 51, "बावन": 52, "तिरेपन": 53, "तिरपन": 53, "चौवन": 54,
    "पचपन": 55, "छप्पन": 56, "सत्तावन": 57, "अट्ठावन": 58, "उनसठ": 59,
    "साठ": 60, "इकसठ": 61, "बासठ": 62, "तिरेसठ": 63, "तिरसठ": 63, "चौंसठ": 64,
    "पैंसठ": 65, "छियासठ": 66, "सड़सठ": 67, "अड़सठ": 68, "उनहत्तर": 69,
    "सत्तर": 70, "इकहत्तर": 71, "बहत्तर": 72, "तिहत्तर": 73, "चौहत्तर": 74,
    "पचहत्तर": 75, "छिहत्तर": 76, "सतहत्तर": 77, "अठहत्तर": 78, "उनासी": 79,
    "अस्सी": 80, "इक्यासी": 81, "बयासी": 82, "तिरासी": 83, "चौरासी": 84,
    "पचासी": 85, "छियासी": 86, "सत्तासी": 87, "अट्ठासी": 88, "नवासी": 89,
    "नब्बे": 90, "इक्यानवे": 91, "बानवे": 92, "तिरानवे": 93, "चौरानवे": 94,
    "पचानवे": 95, "छियानवे": 96, "सत्तानवे": 97, "अट्ठानवे": 98, "निन्यानवे": 99,
    # Common Hinglish number words
    "ek": 1, "do": 2, "teen": 3, "char": 4, "chaar": 4, "panch": 5, "paanch": 5,
    "chhah": 6, "chhe": 6, "saat": 7, "aath": 8, "nau": 9, "das": 10,
    "bees": 20, "tees": 30, "chalis": 40, "chaalis": 40, "bayalis": 42,
    "pachas": 50, "pachaas": 50, "saath": 60, "sattar": 70, "assi": 80, "nabbe": 90,
}

_MULTIPLIERS: dict[str, int] = {
    "सौ": 100, "sau": 100,
    "हज़ार": 1000, "हजार": 1000, "hazar": 1000, "hazaar": 1000,
    "लाख": 100_000, "lakh": 100_000,
    "करोड़": 10_000_000, "करोड": 10_000_000, "crore": 10_000_000, "karod": 10_000_000,
}

_FRACTIONS: dict[str, Decimal] = {
    "सवा": Decimal("0.25"),
    "सव्वा": Decimal("0.25"),
    "sawa": Decimal("0.25"),
    "साढ़े": Decimal("0.5"),
    "साढे": Decimal("0.5"),
    "साधे": Decimal("0.5"),
    "sadhe": Decimal("0.5"),
    "पौने": Decimal("-0.25"),
    "पोने": Decimal("-0.25"),
    "paune": Decimal("-0.25"),
    "डेढ़": Decimal("1.5"),
    "डेढ": Decimal("1.5"),
    "dedh": Decimal("1.5"),
    "ढाई": Decimal("2.5"),
    "अढ़ाई": Decimal("2.5"),
    "अढाई": Decimal("2.5"),
    "dhai": Decimal("2.5"),
}
_STANDALONE_FRACS = {"डेढ़", "डेढ", "dedh", "ढाई", "अढ़ाई", "अढाई", "dhai"}

_UNIT_TOKENS: dict[str, str] = {
    "क्विंटल": "qtl", "कुंतल": "qtl", "क्विं": "qtl", "quintal": "qtl", "quintals": "qtl", "qtl": "qtl",
    "किलो": "kg", "किग्रा": "kg", "किलोग्राम": "kg", "kg": "kg", "kilo": "kg",
    "रुपये": "inr", "रुपए": "inr", "रुपया": "inr", "rupaye": "inr", "rupees": "inr", "rs": "inr", "inr": "inr",
    "प्रतिशत": "pct", "परसेंट": "pct", "percent": "pct",
}

_TOKEN_RE = re.compile(r"[०-९\d]+(?:\.[०-९\d]+)?|[^\s,।?!;:\"'()\[\]{}]+")


def devanagari_to_ascii(text: str) -> str:
    return text.translate(_DEV_TO_ASCII)


def _strip_punct(tok: str) -> str:
    return tok.strip(".,।?!;:\"'()[]{}").lower()


def _parse_phrase(tokens: list[tuple[str, int, int]]) -> tuple[Decimal, str | None, int, int] | None:
    """Parse a Hindi/Hinglish word-number phrase starting at tokens[0].

    Returns (value, unit, start_char, end_char) or None.
    """
    idx = 0
    n = len(tokens)
    if n == 0:
        return None

    frac_prefix: Decimal | None = None
    standalone_frac: Decimal | None = None
    tok0 = _strip_punct(tokens[0][0])

    if tok0 in _STANDALONE_FRACS:
        standalone_frac = _FRACTIONS[tok0]
        idx += 1
    elif tok0 in _FRACTIONS:
        frac_prefix = _FRACTIONS[tok0]
        idx += 1
        if idx >= n:
            # Bare fraction only counts for सवा (1.25) or पौने (0.75)
            if _FRACTIONS[tok0] == Decimal("0.25"):
                standalone_frac = Decimal("1.25")
            elif _FRACTIONS[tok0] == Decimal("-0.25"):
                standalone_frac = Decimal("0.75")
            else:
                return None

    total = Decimal(0)
    current = Decimal(0)
    saw_number = standalone_frac is not None

    if standalone_frac is not None:
        current = standalone_frac

    # Handle digits or unit words combined with multipliers/fractions
    while idx < n:
        raw_tok = tokens[idx][0]
        tok = _strip_punct(devanagari_to_ascii(raw_tok))
        if tok in _UNITS_HI:
            val = Decimal(_UNITS_HI[tok])
            if frac_prefix is not None and current == 0 and total == 0:
                if frac_prefix == Decimal("-0.25"):
                    val = val - Decimal("0.25")
                else:
                    val = val + frac_prefix
                frac_prefix = None
            current += val
            saw_number = True
            idx += 1
        elif re.fullmatch(r"\d+(?:\.\d+)?", tok) and (standalone_frac is not None or frac_prefix is not None or (idx + 1 < n and _strip_punct(tokens[idx + 1][0]) in _MULTIPLIERS)):
            val = Decimal(tok)
            if frac_prefix is not None and current == 0 and total == 0:
                if frac_prefix == Decimal("-0.25"):
                    val = val - Decimal("0.25")
                else:
                    val = val + frac_prefix
                frac_prefix = None
            current += val
            saw_number = True
            idx += 1
        elif tok in _MULTIPLIERS:
            mult = Decimal(_MULTIPLIERS[tok])
            if frac_prefix is not None and current == 0 and total == 0:
                # e.g. "सवा सौ" = 125, "पौने सौ" = 75, "सवा हज़ार" = 1250
                if frac_prefix == Decimal("-0.25"):
                    base = Decimal("0.75")
                else:
                    base = Decimal("1") + frac_prefix
                frac_prefix = None
                total += base * mult
            else:
                if current == 0:
                    current = Decimal(1)
                total += current * mult
                current = Decimal(0)
            saw_number = True
            idx += 1
        else:
            break

    if not saw_number:
        return None

    # If a fraction prefix was never consumed (e.g. "साढ़े" followed by non-number)
    if frac_prefix is not None:
        return None

    value = total + current
    end_idx = idx - 1
    unit: str | None = None
    if idx < n:
        u_tok = _strip_punct(tokens[idx][0])
        if u_tok in _UNIT_TOKENS:
            unit = _UNIT_TOKENS[u_tok]
            end_idx = idx

    return value, unit, tokens[0][1], tokens[end_idx][2]


def extract_numbers(text: str) -> list[tuple[Decimal, str | None, tuple[int, int]]]:
    """Extract Hindi word numbers, fractions, and multiplier phrases with optional units.

    Note: Pure ASCII/Devanagari standalone digits without Hindi multipliers are handled by
    signed digit regex in messages.py, while word phrases (and digit+multiplier like '40 हज़ार')
    are returned here so both paths compose cleanly without duplicate confusion.
    """
    tokens = [(m.group(0), m.start(), m.end()) for m in _TOKEN_RE.finditer(text)]
    out: list[tuple[Decimal, str | None, tuple[int, int]]] = []
    i = 0
    while i < len(tokens):
        tok = _strip_punct(devanagari_to_ascii(tokens[i][0]))
        is_word_start = (
            tok in _UNITS_HI
            or tok in _FRACTIONS
            or tok in _MULTIPLIERS
            or (
                re.fullmatch(r"\d+(?:\.\d+)?", tok) is not None
                and i + 1 < len(tokens)
                and _strip_punct(tokens[i + 1][0]) in _MULTIPLIERS
            )
        )
        if not is_word_start:
            i += 1
            continue

        parsed = _parse_phrase(tokens[i:])
        if parsed is None:
            i += 1
            continue
        val, unit, s, e = parsed
        out.append((val, unit, (s, e)))
        # Advance past consumed tokens
        while i < len(tokens) and tokens[i][2] <= e:
            i += 1
    return out


def normalize_text(text: str) -> str:
    """Convert Devanagari digits and Hindi word numbers into ASCII numeric form for NER/parsing."""
    ascii_text = devanagari_to_ascii(text)
    extracted = extract_numbers(ascii_text)
    if not extracted:
        return ascii_text
    parts: list[str] = []
    cursor = 0
    for val, unit, (s, e) in extracted:
        parts.append(ascii_text[cursor:s])
        num_str = str(val.normalize()) if "." in str(val) else str(val)
        if "." in num_str and num_str.endswith(".0"):
            num_str = num_str[:-2]
        if unit:
            parts.append(f"{num_str} {unit}")
        else:
            parts.append(num_str)
        cursor = e
    parts.append(ascii_text[cursor:])
    return "".join(parts)
