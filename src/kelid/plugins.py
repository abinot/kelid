"""Per-account plugin lifecycle shared by HTTP and CLI clients."""

from __future__ import annotations

import json
from typing import Any

from kelid import plugin_runtime as runtime
from kelid.plugin_manifest import MAX_MANIFEST, MAX_STEPS, parse_manifest, unique_fields, validate_manifest
from kelid.plugin_runtime import BUILTINS, MAX_BINARY, MAX_ENCODED, MAX_TEXT, bounded, operations, require_fields

MAX_LOCAL = 32
MAX_REQUEST = 3 * 1024 * 1024
PERMISSIONS = {
    "encode": {"id": "text.encode", "label": "کدگذاری متن واردشده"},
    "decode": {"id": "text.decode", "label": "بازگردانی متن کدگذاری‌شده"},
    "apply": {"id": "text.apply", "label": "اجرای گام‌های نمایش‌داده‌شده روی متن"},
    "inspect": {"id": "file.inspect", "label": "بررسی اندازه و اثرانگشت فایل انتخابی"},
    "count": {"id": "text.count", "label": "شمارش نویسه‌ها، واژه‌ها و سطرها و محاسبهٔ حجم متن"},
}


def capabilities() -> dict:
    return {
        "schema": 1,
        "permissions": {key: dict(spec) for key, spec in PERMISSIONS.items()},
        "steps": {key: label for key, (label, _) in runtime.STEPS.items()},
        "limits": {
            "manifest": MAX_MANIFEST, "steps": MAX_STEPS, "local": MAX_LOCAL,
            "text": MAX_TEXT, "encoded": MAX_ENCODED, "binary": MAX_BINARY,
        },
    }


def _grants(pid: str, values: Any) -> list[str]:
    """Require a nonempty, duplicate-free subset in a stable order."""
    allowed = [PERMISSIONS[op]["id"] for op in operations(pid)]
    if (not isinstance(values, list) or not 1 <= len(values) <= len(allowed)
            or any(value not in allowed for value in values) or len(set(values)) != len(values)):
        raise ValueError("مجوزهای انتخاب‌شده برای افزونه معتبر نیستند.")
    return [scope for scope in allowed if scope in values]


def _version(pid: str, entry: dict) -> int:
    return BUILTINS[pid]["version"] if pid in BUILTINS else entry["manifest"]["version"]


def _disable(entry: dict) -> None:
    entry["enabled"] = False
    entry.pop("grants", None)
    entry.pop("grant_version", None)


def validate_registry(registry: Any, *, restoring: bool = False) -> dict[str, dict]:
    """Validate persisted entries and detach them before any state change."""
    if not isinstance(registry, dict) or len(registry.keys() - BUILTINS.keys()) > MAX_LOCAL:
        raise ValueError("فهرست افزونه‌ها معتبر نیست.")
    result = {}
    for pid, entry in registry.items():
        builtin = pid in BUILTINS
        fields = {"enabled"} if builtin else {"enabled", "manifest"}
        if (not isinstance(entry, dict) or type(entry.get("enabled")) is not bool
                or set(entry) not in (fields, fields | {"grants", "grant_version"})):
            raise ValueError("وضعیت افزونه معتبر نیست.")
        # Older enabled flags are not consent to any specific operation.
        result[pid] = {"enabled": False}
        if not builtin:
            manifest = entry["manifest"]
            validate_manifest(manifest)
            if manifest["id"] != pid:
                raise ValueError("شناسهٔ افزونه با تعریف آن سازگار نیست.")
            result[pid]["manifest"] = {**manifest, "steps": list(manifest["steps"])}
        if "grants" in entry:
            version = entry["grant_version"]
            if not entry["enabled"] or type(version) is not int or version < 1:
                raise ValueError("وضعیت مجوزهای افزونه معتبر نیست.")
            grants = _grants(pid, entry["grants"])
            if not restoring and version == _version(pid, entry):
                result[pid].update(enabled=True, grants=grants, grant_version=version)
    return result


def _describe(pid: str, entry: dict | None) -> dict:
    if pid in BUILTINS:
        spec = {**BUILTINS[pid], "source": "builtin"}
    else:
        if entry is None:
            raise ValueError("افزونهٔ شخصی نصب نیست.")
        manifest = entry["manifest"]
        spec = {**manifest, "steps": list(manifest["steps"]), "source": "local"}
    return {
        **spec, "id": pid, "operations": operations(pid),
        "installed": entry is not None, "enabled": bool(entry and entry["enabled"]),
        "grants": list(entry.get("grants", [])) if entry else [],
    }


def _local_manifest(registry: dict, action: str, body: dict) -> dict:
    require_fields(body, "manifest")
    manifest = parse_manifest(body["manifest"])
    pid = manifest["id"]
    installed = registry[pid]["manifest"]["version"] if pid in registry else None
    if action == "preview":
        return {"manifest": manifest, "installed_version": installed}
    if action == "update":
        if installed is None or manifest["version"] <= installed:
            raise ValueError("به‌روزرسانی به نگارش بالاتر یک افزونهٔ نصب‌شده نیاز دارد.")
    elif installed is not None:
        raise ValueError("افزونه قبلاً نصب شده است.")
    elif len(registry.keys() - BUILTINS.keys()) >= MAX_LOCAL:
        raise ValueError("ظرفیت افزونه‌های شخصی تکمیل است.")
    registry[pid] = {"enabled": False, "manifest": manifest}
    return {"plugin": _describe(pid, registry[pid])}


def request(registry: dict, action: str, body: dict) -> dict:
    """Operate only on a validated private copy of this account's registry."""
    if not isinstance(body, dict) or any(not isinstance(v, str) for v in body.values()):
        raise ValueError("ورودی افزونه معتبر نیست.")
    if action == "capabilities":
        require_fields(body)
        return capabilities()
    if action == "disable-all":
        require_fields(body)
        count = sum(item["enabled"] for item in registry.values())
        for item in registry.values():
            _disable(item)
        return {"disabled": count}
    if action == "list":
        if body:
            require_fields(body, "query")
        query = bounded(body.get("query", ""), 256).strip().casefold()
        catalog = [_describe(pid, registry.get(pid)) for pid in sorted(BUILTINS.keys() | registry.keys())]
        return {"plugins": [p for p in catalog if query in p["id"] or query in p["name"].casefold()]}
    if action in {"preview", "install-local", "update"}:
        return _local_manifest(registry, action, body)

    pid = body.get("id", "")
    if action == "enable":
        require_fields(body, "id", "grant", "version")
    elif action != "run":
        require_fields(body, "id")
    if action == "install" and pid in BUILTINS:
        if pid in registry:
            raise ValueError("افزونه قبلاً نصب شده است.")
        registry[pid] = {"enabled": False}
    elif pid not in registry:
        raise ValueError("افزونه پیدا نشد یا نصب نیست.")
    elif action == "run":
        entry = registry[pid]
        if not entry["enabled"]:
            raise ValueError("ابتدا افزونه را فعال کنید.")
        operation = body.get("operation")
        if (operation not in operations(pid) or entry.get("grant_version") != _version(pid, entry)
                or PERMISSIONS[operation]["id"] not in entry.get("grants", [])):
            raise ValueError("مجوز این عملیات به افزونه داده نشده است.")
        steps = () if pid in BUILTINS else tuple(entry["manifest"]["steps"])
        return runtime.run(pid, body, steps)
    elif action == "export" and pid not in BUILTINS:
        raw = json.dumps(registry[pid]["manifest"], sort_keys=True, ensure_ascii=False, indent=2)
        return {"manifest": raw + "\n"}
    elif action == "remove":
        del registry[pid]
        return {"removed": pid}
    elif action == "enable":
        entry = registry[pid]
        version = _version(pid, entry)
        if body["version"] != str(version):
            raise ValueError("نسخهٔ افزونه تغییر کرده است. دوباره مجوزها را بررسی کنید.")
        grants = _grants(pid, bounded(body["grant"], 256).split(","))
        entry.update(enabled=True, grants=grants, grant_version=version)
    elif action == "disable":
        _disable(registry[pid])
    else:
        raise ValueError("درخواست افزونه شناخته نشد.")
    return {"plugin": _describe(pid, registry[pid])}
