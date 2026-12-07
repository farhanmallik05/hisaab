from decimal import Decimal

from engine.numerals_hi import devanagari_to_ascii, extract_numbers, normalize_text


def test_devanagari_digits():
    assert devanagari_to_ascii("पर्ची नं. २०४१३, वज़न ४१८० किग्रा") == "पर्ची नं. 20413, वज़न 4180 किग्रा"


def test_hindi_word_numbers_0_to_99():
    nums = extract_numbers("करीब बयालीस क्विंटल गेहूं है")
    assert len(nums) == 1
    assert nums[0][0] == Decimal("42")
    assert nums[0][1] == "qtl"


def test_hindi_multipliers_and_fractions():
    assert [v for v, _, _ in extract_numbers("सवा दो क्विंटल")] == [Decimal("2.25")]
    assert [v for v, _, _ in extract_numbers("डेढ़ लाख रुपये")] == [Decimal("150000")]
    assert [v for v, _, _ in extract_numbers("ढाई सौ किलो")] == [Decimal("250")]
    assert [v for v, _, _ in extract_numbers("साढ़े तीन क्विंटल")] == [Decimal("3.5")]
    assert [v for v, _, _ in extract_numbers("पौने चार क्विंटल")] == [Decimal("3.75")]
    assert [v for v, _, _ in extract_numbers("दस हज़ार रुपये")] == [Decimal("10000")]
    assert [v for v, _, _ in extract_numbers("तीस क्विंटल")] == [Decimal("30")]
    # Whisper ASR phonetic variant ("साधे" -> "साढ़े") with ASCII digits
    assert [v for v, _, _ in extract_numbers("भाई जी साधे 38 क्विंटल मालवराज")] == [Decimal("38.5")]


def test_normalize_text():
    out = normalize_text("मैं रमेश पटेल, बयालीस क्विंटल और १०००० रुपये पेशगी")
    assert "42 qtl" in out
    assert "10000" in out
