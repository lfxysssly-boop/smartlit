import re


def validate_citation_format(text: str) -> list[str]:
    """Extract citation numbers from text. Matches [1], [2,3], [1-5] etc."""
    pattern = r'\[(\d+(?:[,\s\-]\d+)*)\]'
    matches = re.findall(pattern, text)
    citations = []
    for m in matches:
        for part in re.split(r'[,\s]+', m):
            part = part.strip()
            if '-' in part:
                start, end = part.split('-', 1)
                citations.extend(str(i) for i in range(int(start), int(end) + 1))
            elif part.isdigit():
                citations.append(part)
    return citations


def validate_json_structure(data: dict, required_keys: list[str]) -> tuple[bool, list[str]]:
    """Check if JSON data contains all required fields. Returns (passed, missing_keys)."""
    missing = [k for k in required_keys if k not in data or data[k] is None]
    return len(missing) == 0, missing


def check_p_value_consistency(extracted_p: str, context: str) -> bool:
    """Check if extracted p-value appears in source context."""
    return extracted_p in context
