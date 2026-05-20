from pathlib import Path
import sys


PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app.challenge import digits_to_prompt, digits_to_tts_text, extract_digit_sequence


def test_extract_vietnamese_digit_words_with_marks() -> None:
    assert extract_digit_sequence("một hai ba bốn năm sáu bảy tám chín không") == [
        1,
        2,
        3,
        4,
        5,
        6,
        7,
        8,
        9,
        0,
    ]


def test_extract_compact_number() -> None:
    assert extract_digit_sequence("1739") == [1, 7, 3, 9]


def test_prompt_and_tts_text_use_vietnamese_marks() -> None:
    assert digits_to_prompt([1, 0, 4, 3]) == "một không bốn ba"
    assert digits_to_tts_text([1, 0, 4, 3]) == "một, không, bốn, ba"


if __name__ == "__main__":
    test_extract_vietnamese_digit_words_with_marks()
    test_extract_compact_number()
    test_prompt_and_tts_text_use_vietnamese_marks()
    print("test_challenge.py ok")
