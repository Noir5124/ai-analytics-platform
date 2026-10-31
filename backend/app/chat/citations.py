import re

CITE_RE = r"\[(run|kpi|chart|model|quality|forecast|whatif)(?::([A-Za-z0-9_.:-]+))?\]"
TAB_FOR = {
    "run": "overview", "kpi": "kpis", "chart": "analytics", "model": "predictions", "forecast": "predictions",
    "quality": "quality", "whatif": "whatif",
}
_MARKER = re.compile(" ?" + CITE_RE)  # also eats the space before a marker so none is left behind


def parse_citations(text: str, known: dict[str, str]) -> tuple[str, list[dict]]:
    """Strip cite markers from the text and return chips for those this session's tool results defined."""
    chips: list[dict] = []
    seen: set[str] = set()
    for m in _MARKER.finditer(text):
        kind, ident = m.group(1), m.group(2)
        cite_id = f"{kind}:{ident}" if ident else kind
        if cite_id in known and cite_id not in seen:
            seen.add(cite_id)
            chips.append({"id": cite_id, "label": known[cite_id], "tab": TAB_FOR[kind]})
    cleaned = _MARKER.sub("", text)
    cleaned = re.sub(r"[ \t]{2,}", " ", cleaned)
    return cleaned.strip(), chips
