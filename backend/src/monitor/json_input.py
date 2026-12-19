"""Decode untrusted JSON once, with unambiguous keys and bounded error messages."""

import json
import math


def _object(pairs):
    value = dict(pairs)
    if len(value) != len(pairs):
        raise ValueError("JSON 字段重复")
    return value


def _finite(text):
    value = float(text)
    if not math.isfinite(value):
        raise ValueError("JSON 数值必须有限")
    return value


def decode_json(raw: str | bytes | bytearray, *, report=False):
    try:
        text = raw if isinstance(raw, str) else raw.decode("utf-8")
        # v1 report clients expect a field-specific error from the authenticated
        # validator for NaN/Infinity. Other readers reject them at the JSON boundary.
        return json.loads(
            text,
            object_pairs_hook=_object,
            parse_constant=None if report else _finite,
            parse_float=_finite,
        )
    except (RecursionError, UnicodeError):
        raise ValueError("JSON 编码或嵌套深度无效") from None
