"""Поиск артикулов в распознанном тексте (с фото детали или из голосового ввода)."""

import re

# кириллица, похожая на латиницу: на шильдиках и при распознавании их часто путают
_LOOKALIKE = str.maketrans("АВЕКМНОРСТУХаеорсух", "ABEKMHOPCTYXaeopcyx")
_LOOKALIKE_CHARS = set("АВЕКМНОРСТУХаеорсух")
_WORDS = {
    "ноль": "0",
    "один": "1",
    "одна": "1",
    "два": "2",
    "две": "2",
    "три": "3",
    "четыре": "4",
    "пять": "5",
    "шесть": "6",
    "семь": "7",
    "восемь": "8",
    "девять": "9",
}
_STOP = {"MADE", "IN", "GERMANY", "CHINA", "JAPAN", "KOREA", "OIL", "FILTER", "ORIGINAL", "PART"}
MAX_WINDOW = 4


def _token(raw: str) -> str:
    """Слово → латиница и цифры. Русские слова дают пустую строку и разрывают артикул,
    а слово целиком из «похожих» букв и цифр (ОС90) переводим в латиницу."""
    raw = _WORDS.get(raw.lower(), raw)
    if any(ch in _LOOKALIKE_CHARS for ch in raw) and all(
        ch in _LOOKALIKE_CHARS or not ch.isalpha() for ch in raw
    ):
        raw = raw.translate(_LOOKALIKE)
    if re.search(r"[А-Яа-яЁё]", raw):
        return ""
    return re.sub(r"[^A-Z0-9]", "", raw.upper())


def extract_articles(text: str, limit: int = 5) -> list[str]:
    """Кандидаты в артикулы: 4–20 символов, обязательно с цифрой. Учитываем, что артикул
    часто напечатан с пробелами («OC 90», «0 986 452 041»): склеиваем соседние кусочки,
    но не с длинными словами без цифр (это бренд или надпись)."""
    scores: dict[str, int] = {}
    for line in text.splitlines():
        tokens = [_token(w) for w in line.split()]
        for i in range(len(tokens)):
            for size in range(1, MAX_WINDOW + 1):
                window = tokens[i : i + size]
                if len(window) < size or any(not t for t in window):
                    break
                if size > 1 and any(t.isalpha() and len(t) > 3 for t in window):
                    break
                c = "".join(window)
                if not (4 <= len(c) <= 20) or not re.search(r"\d", c) or c in _STOP:
                    continue
                score = (2 if re.search(r"[A-Z]", c) else 0) + (1 if len(c) >= 5 else 0)
                scores[c] = max(scores.get(c, 0), score)
    ranked = sorted(scores.items(), key=lambda kv: (-kv[1], -len(kv[0])))
    return [c for c, _ in ranked][:limit]
