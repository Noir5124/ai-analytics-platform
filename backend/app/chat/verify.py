import re
from dataclasses import dataclass

from app.chat.citations import CITE_RE

_NUMBER = re.compile(
    r"(?<![A-Za-z_\d])(?<!\d[.,])"
    r"(?P<sign>[-−])?(?P<cur>[$£€])?"
    r"(?P<num>\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?)"
    r"(?P<pct>%)?"
    r"(?:(?P<scale>\s?(?:thousand|million|billion|bn)|[kKM])(?![A-Za-z_]))?"
    r"(?![A-Za-z_\d]|[.,]\d)"
)
_SCALES = {"k": 1e3, "thousand": 1e3, "m": 1e6, "million": 1e6, "bn": 1e9, "billion": 1e9}


@dataclass(frozen=True)
class FoundNumber:
    raw: str
    value: float
    decimals: int
    percent: bool
    scale: float


_DATE_OR_SPAN = re.compile(r"(?<![\d-])\d{4}-\d{2}-\d{2}(?![\d-])|(?<![\d.-])\d+-(?:day|week|month|year|hour|minute)s?(?![A-Za-z])", re.IGNORECASE)


def _scan(text: str, skip_trivial: bool) -> list[FoundNumber]:
    text = re.sub(CITE_RE, lambda m: " " * len(m.group(0)), text)  # numbers in cite markers are ids, not claims
    if skip_trivial:  # ISO dates and "30-day" style spans are labels, not claims
        text = _DATE_OR_SPAN.sub(lambda m: " " * len(m.group(0)), text)
    found = []
    for m in _NUMBER.finditer(text):
        digits = m.group("num")
        decimals = len(digits.split(".")[1]) if "." in digits else 0
        scale_word = m.group("scale")
        percent = m.group("pct") is not None
        if skip_trivial and not percent and not scale_word and decimals == 0 and "," not in digits:
            if len(digits) == 4 and 1900 <= int(digits) <= 2100:
                continue
            if int(digits) <= 10:
                continue
        value = float(digits.replace(",", ""))
        if m.group("sign"):
            value = -value
        scale = _SCALES[scale_word.strip().lower()] if scale_word else 1.0
        found.append(FoundNumber(m.group(0).strip(), value, decimals, percent, scale))
    return found


def extract_numbers(text: str) -> list[FoundNumber]:
    return _scan(text, skip_trivial=True)


def collect_values(tool_results: list) -> list[float]:
    """Every number in the tool results at any depth, including numbers written inside strings (labels, insights)."""
    values: list[float] = []

    def walk(node) -> None:
        if isinstance(node, bool):
            return
        if isinstance(node, (int, float)):
            values.append(float(node))
        elif isinstance(node, str):
            values.extend(n.value * n.scale for n in _scan(node, skip_trivial=False))
        elif isinstance(node, dict):
            for v in node.values():
                walk(v)
        elif isinstance(node, (list, tuple)):
            for v in node:
                walk(v)

    walk(tool_results)
    return values


def _matches(found: FoundNumber, candidates: list[float]) -> bool:
    x = abs(found.value * found.scale)
    tol = 0.5 * 10 ** (-found.decimals) * found.scale + 1e-9
    for v in candidates:
        if abs(x - abs(v)) <= tol:
            return True
        if found.percent and abs(v) <= 1.5 and abs(x - abs(v * 100)) <= tol:
            return True
    return False


def verify(text: str, tool_results: list) -> dict:
    values = collect_values(tool_results)
    numbers = extract_numbers(text)
    unverified: list[str] = []
    for n in numbers:
        if not _matches(n, values) and n.raw not in unverified:
            unverified.append(n.raw)
    return {"checked": len(numbers), "unverified": unverified}
