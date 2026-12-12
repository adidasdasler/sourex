import re

_JUNK = re.compile(r"[^0-9A-ZА-ЯЁ]")


def normalize_code(code: str) -> str:
    """Артикул без пробелов, дефисов, точек и в верхнем регистре: 'oc 90-1' -> 'OC901'."""
    return _JUNK.sub("", code.upper())
