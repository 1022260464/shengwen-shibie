from __future__ import annotations

import random
import re
import unicodedata


# 数字展示和朗读文案在这里维护；要改越南语提示词，优先改这两个映射。
VIETNAMESE_DIGITS = {
    0: "không",
    1: "một",
    2: "hai",
    3: "ba",
    4: "bốn",
    5: "năm",
    6: "sáu",
    7: "bảy",
    8: "tám",
    9: "chín",
}

VIETNAMESE_DIGIT_LABELS = {
    0: "không",
    1: "một",
    2: "hai",
    3: "ba",
    4: "bốn",
    5: "năm",
    6: "sáu",
    7: "bảy",
    8: "tám",
    9: "chín",
}

# ASR 结果会先去声调再匹配这里；新增常见误识别词也在这里补。
TOKEN_TO_DIGIT = {
    "0": 0,
    "zero": 0,
    "khong": 0,
    "hong": 0,
    "0ng": 0,
    "1": 1,
    "one": 1,
    "mot": 1,
    "moc": 1,
    "motj": 1,
    "2": 2,
    "two": 2,
    "hai": 2,
    "3": 3,
    "three": 3,
    "ba": 3,
    "4": 4,
    "four": 4,
    "bon": 4,
    "tu": 4,
    "5": 5,
    "five": 5,
    "nam": 5,
    "lam": 5,
    "5m": 5,
    "6": 6,
    "six": 6,
    "sau": 6,
    "7": 7,
    "seven": 7,
    "bay": 7,
    "8": 8,
    "eight": 8,
    "tam": 8,
    "9": 9,
    "nine": 9,
    "chin": 9,
    "chinh": 9,
}


def generate_digits(length: int) -> list[int]:
    # 随机挑战长度边界。前端和接口文档也按 3-8 来约束。
    if length < 3 or length > 8:
        raise ValueError("Challenge length must be between 3 and 8")
    return [random.randint(0, 9) for _ in range(length)]


def digits_to_prompt(digits: list[int]) -> str:
    # 页面展示用，词之间用空格。
    return " ".join(VIETNAMESE_DIGIT_LABELS[digit] for digit in digits)


def digits_to_tts_text(digits: list[int]) -> str:
    # TTS 用逗号制造停顿，降低越南语数字连读导致的 ASR 误识别。
    return ", ".join(VIETNAMESE_DIGIT_LABELS[digit] for digit in digits)


def normalize_text(text: str) -> str:
    # 去掉越南语声调后再匹配 token，提升 Whisper 轻微识别偏差下的容错。
    lowered = text.lower().replace("đ", "d")
    decomposed = unicodedata.normalize("NFD", lowered)
    without_marks = "".join(
        char for char in decomposed if unicodedata.category(char) != "Mn"
    )
    return unicodedata.normalize("NFC", without_marks)


def extract_digit_sequence(text: str) -> list[int]:
    # 支持两类 ASR 输出：越南语词文本，如 "mot khong ba"；数字串，如 "103"。
    normalized = normalize_text(text)
    tokens = re.findall(r"\d+|[a-z]+", normalized)
    digits: list[int] = []

    for token in tokens:
        if token.isdigit() and len(token) > 1:
            digits.extend(int(char) for char in token)
            continue

        digit = TOKEN_TO_DIGIT.get(token)
        if digit is not None:
            digits.append(digit)

    return digits
