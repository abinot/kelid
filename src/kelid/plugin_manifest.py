"""Strict validation shared by previews, installation and account restores."""

from __future__ import annotations

import json
import re
from typing import Any

from kelid.plugin_runtime import STEPS, bounded

MAX_MANIFEST = 8 * 1024
MAX_STEPS = 8


def unique_fields(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("فیلد تکراری مجاز نیست.")
    return result


def validate_manifest(spec: Any, *, persisted: bool = False) -> None:
    if not isinstance(spec, dict) or set(spec) != {"schema", "id", "name", "version", "steps"}:
        raise ValueError("ساختار تعریف افزونه معتبر نیست.")
    if type(spec["schema"]) is not int or spec["schema"] != 1:
        raise ValueError("نسخهٔ قالب افزونه پشتیبانی نمی‌شود.")
    if not isinstance(spec["id"], str) or not re.fullmatch(r"local\.[a-z][a-z0-9-]{0,47}", spec["id"]):
        raise ValueError("شناسهٔ افزونهٔ شخصی معتبر نیست.")
    name = spec["name"]
    if (not isinstance(name, str) or not 1 <= len(name) <= 64 or name.strip() != name
            or not any(c.isalnum() for c in name)
            or any(not c.isalnum() and c not in " -_.\u200c" for c in name)):
        raise ValueError("نام افزونه معتبر نیست.")
    if type(spec["version"]) is not int or not 1 <= spec["version"] <= 999999:
        raise ValueError("شمارهٔ نگارش افزونه معتبر نیست.")
    steps = spec["steps"]
    if (not isinstance(steps, list) or not 1 <= len(steps) <= MAX_STEPS
            or any(not isinstance(s, str) or (s not in STEPS and not (persisted and s == "sha256")) for s in steps)):
        raise ValueError("گام‌های این افزونه پشتیبانی نمی‌شوند.")


def parse_manifest(raw: str) -> dict[str, Any]:
    bounded(raw, MAX_MANIFEST)
    try:
        spec = json.loads(raw, object_pairs_hook=unique_fields)
    except (ValueError, RecursionError):
        raise ValueError("پروندهٔ تعریف افزونه معتبر نیست.") from None
    validate_manifest(spec)
    return spec
