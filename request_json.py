"""Shared JSON ingress limits for untrusted client requests and application schemas."""
import json
import math

MAX_DEPTH = 64
MAX_NODES = 50000


def validate_tree(value):
    """Reject ambiguous/nonportable data before validation or database storage."""
    stack = [(value, 0)]
    count = 0
    while stack:
        item, depth = stack.pop()
        count += 1
        if depth > MAX_DEPTH or count > MAX_NODES:
            raise ValueError("JSON structure exceeds limits")
        if isinstance(item, str):
            if "\x00" in item:
                raise ValueError("JSON contains an unsupported NUL character")
            try:
                item.encode("utf-8")
            except UnicodeEncodeError:
                raise ValueError("JSON contains invalid Unicode") from None
        elif isinstance(item, dict):
            for key, child in item.items():
                if not isinstance(key, str):
                    raise ValueError("JSON object keys must be strings")
                stack.append((key, depth+1))
                stack.append((child, depth+1))
        elif isinstance(item, list):
            stack.extend((child, depth+1) for child in item)
        elif type(item) is float and not math.isfinite(item):
            raise ValueError("JSON numbers must be finite")
        elif item is not None and type(item) not in (bool, int, float):
            raise ValueError("Invalid JSON value")
    return value


def loads(raw):
    def pairs(items):
        out = {}
        for key, value in items:
            if key in out:
                raise ValueError("Duplicate JSON object key")
            out[key] = value
        return out

    def invalid_number(_):
        raise ValueError("JSON numbers must be finite")

    try:
        value = json.loads(raw.decode("utf-8"), object_pairs_hook=pairs,
                           parse_constant=invalid_number)
    except (ValueError, UnicodeError, RecursionError):
        raise ValueError("Invalid or ambiguous UTF-8 JSON") from None
    return validate_tree(value)
