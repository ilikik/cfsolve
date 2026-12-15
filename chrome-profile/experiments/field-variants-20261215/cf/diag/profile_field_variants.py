#!/usr/bin/env python3
"""Build and inspect temporary cfsolve profile/answers variants.

The canonical cfsolve profile lives under cf/runtime/cfsolve-chrome/current.
Everything here operates on deep copies. The experiment runner writes copies to
a temporary work directory and never changes the canonical files.
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import json
import random
import re
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_BASELINE = ROOT / "cf" / "runtime" / "cfsolve-chrome" / "current"
PROFILE_FILENAME = "chrome-149-linux.json"
CFSOLVE_SOURCE_COMMIT = "044267b64ebf52c35fd0e8d1779e701b4d8a45cc"
EXPECTED_REFERENCE = "f60d35ea941bf6cb"

# The first controlled experiment targets Chrome majors that wreq-util 0.2.0
# can emulate. The transport profile is deliberately fixed for this phase.
HTTP_IDENTITY_TARGETS = (149, 146)
WORKER_NAVIGATOR_TARGETS = (("hardwareConcurrency", 8), ("deviceMemory", 8))
WORKER_NAVIGATOR_EXPANSION_TARGETS = (
    ("hardwareConcurrency", 8, "nav_hardwareconcurrency_8_retest"),
    ("hardwareConcurrency", 12, "nav_hardwareconcurrency_12"),
    ("hardwareConcurrency", 16, "nav_hardwareconcurrency_16"),
    ("deviceMemory", 4, "nav_devicememory_4"),
    ("deviceMemory", 16, "nav_devicememory_16"),
)
HTTP_HIGH_ENTROPY_EXPANSION_TARGETS = (
    ("platformVersion", "15.0.0", "http_platform_version_15"),
    ("platformVersion", "10.0.0", "http_platform_version_10"),
    ("architecture", "arm", "http_architecture_arm"),
    ("bitness", "32", "http_bitness_32"),
)
HTTP_BUILD_VERSION_TARGETS = (
    ("http_build_158_8127_109", "158.0.8127.109"),
    ("http_build_158_8127_100", "158.0.8127.100"),
)
HTTP_PLATFORM_TARGETS = (
    ("http_platform_linux", True),
    ("http_platform_linux_no_ua", False),
)
CONNECTION_TARGETS = (
    (
        "connection_3g",
        {"downlink": 0.6, "effectiveType": "3g", "rtt": 350, "saveData": False},
    ),
    (
        "connection_2g",
        {"downlink": 0.05, "effectiveType": "2g", "rtt": 1500, "saveData": False},
    ),
)
BROWSER_LAYOUT_TARGETS = (
    ("browser_viewport_1366x768", 1366, 768),
    ("browser_viewport_1920x1080", 1920, 1080),
)
INTERACTION_DISPLAY_TARGETS = (
    ("interaction_dpr_2", "device_pixel_ratio", 2.0),
    ("interaction_touch_true", "touch", True),
)
WORKER_NAVIGATOR_EXTRA_TARGETS = (
    ("worker_platform_linux", "platform", "Linux x86_64"),
    ("worker_languages_en", "languages", ["en-US", "en"]),
)
EXPERIMENTAL_STABILITY_SEED = 6
TRANSPORT_TARGETS = (
    ("transport_platform_windows", {"platform": "windows"}),
    ("transport_profile_chrome_146", {"profile": "chrome_146"}),
)
ALLOWED_TRANSPORT_PROFILES = {"chrome_149", "chrome_146", "chrome_142"}
ALLOWED_TRANSPORT_PLATFORMS = {"windows", "macos", "linux", "android", "ios"}
WORKER_NAVIGATOR_COMBINATIONS = (
    ("worker_combo_dm8_hc8", (("deviceMemory", 8), ("hardwareConcurrency", 8))),
    ("worker_combo_dm4_hc12", (("deviceMemory", 4), ("hardwareConcurrency", 12))),
    ("worker_combo_dm16_hc16", (("deviceMemory", 16), ("hardwareConcurrency", 16))),
)
SAFE_FIELD_COMBINATIONS = (
    (
        "safe_combo_x86_32",
        (
            {"kind": "navigator", "target": {"field": "deviceMemory", "value": 4}},
            {"kind": "navigator", "target": {"field": "hardwareConcurrency", "value": 12}},
            {"kind": "client_hint", "target": {"field": "platformVersion", "value": "15.0.0"}},
            {"kind": "client_hint", "target": {"field": "bitness", "value": "32"}},
        ),
    ),
    (
        "safe_combo_arm_64",
        (
            {"kind": "navigator", "target": {"field": "deviceMemory", "value": 8}},
            {"kind": "navigator", "target": {"field": "hardwareConcurrency", "value": 8}},
            {"kind": "client_hint", "target": {"field": "platformVersion", "value": "10.0.0"}},
            {"kind": "client_hint", "target": {"field": "architecture", "value": "arm"}},
        ),
    ),
)
MEGA_COMBINATION_TARGETS = (
    (
        "mega_windows_combo",
        (
            {"kind": "navigator", "target": {"field": "deviceMemory", "value": 8}},
            {"kind": "navigator", "target": {"field": "hardwareConcurrency", "value": 12}},
            {"kind": "build_version", "target": {"full_version": "158.0.8127.109"}},
            {"kind": "client_hint", "target": {"field": "platformVersion", "value": "15.0.0"}},
            {"kind": "client_hint", "target": {"field": "architecture", "value": "arm"}},
            {"kind": "brand_grease", "target": {}},
            {
                "kind": "connection",
                "target": {"downlink": 0.6, "effectiveType": "3g", "rtt": 350, "saveData": False},
            },
            {"kind": "browser_layout", "target": {"width": 1366, "height": 768}},
            {"kind": "interaction", "target": {"field": "device_pixel_ratio", "value": 2.0}},
            {"kind": "interaction", "target": {"field": "touch", "value": True}},
        ),
    ),
    (
        "mega_linux_combo",
        (
            {"kind": "navigator", "target": {"field": "deviceMemory", "value": 4}},
            {"kind": "navigator", "target": {"field": "hardwareConcurrency", "value": 16}},
            {"kind": "build_version", "target": {"full_version": "158.0.8127.100"}},
            {"kind": "platform", "target": {"update_user_agent": False}},
            {"kind": "worker_navigator_extra", "target": {"field": "platform", "value": "Linux x86_64"}},
            {"kind": "client_hint", "target": {"field": "architecture", "value": "arm"}},
            {"kind": "brand_grease", "target": {}},
            {
                "kind": "connection",
                "target": {"downlink": 0.05, "effectiveType": "2g", "rtt": 1500, "saveData": False},
            },
            {"kind": "browser_layout", "target": {"width": 1920, "height": 1080}},
            {"kind": "interaction", "target": {"field": "device_pixel_ratio", "value": 2.0}},
            {"kind": "interaction", "target": {"field": "touch", "value": True}},
        ),
    ),
)

HIGH_ENTROPY_KEYS = {
    "brands", "fullVersionList", "mobile", "model",
    "platform", "platformVersion", "architecture", "bitness",
}
BROWSER_BRANDS = {"Google Chrome", "Chromium"}
REPLAYED_PROBE_GROUPS = {
    "environment_audit": ("2",),
    "environment": ("35",),
    "high_entropy_user_agent": ("12",),
    "intl": ("14",),
    "keyboard_layout": ("13",),
    "font_enumeration": ("27",),
    "graphics": ("37",),
    "audio": ("38",),
}
ALLOWED_NAVIGATOR_FIELDS = {"hardwareConcurrency", "deviceMemory"}

# Semantic mappings for the current reference build. The field hashes are
# reference-build-specific; callers fail closed if the values no longer match.
LOCALE_EN_US_FIELD_CHANGES = {
    ("14", "_7cf0df6a7fc8281cec37f775"): ("zh-CN", "en-US"),
    ("14", "_4bab9309fce07a899aae3d6a"): (["zh-CN", "zh"], ["en-US", "en"]),
    ("14", "_fdc74a44419b9cc4c3a5b4e9"): (["zh-CN"], ["en-US"]),
    ("14", "_79ec0684e080787dc882812c"): ("zh-cn", "en-us"),
    ("14", "_17a81c0d36c074cd4b386d7e"): ("十二月 中国标准时间", "December at China Standard Time"),
    ("14", "_494088ea66c42bad2995c568"): ("世界语（乌克兰）", "Esperanto (Ukraine)"),
    ("14", "_f19cd18135ec769b63c40cd6"): (
        "_a7a33b724246c2cd76718b35、_0128a4afcd8a2d6c1c788473或_11266006f09b2c1528659a7e",
        "_a7a33b724246c2cd76718b35, _0128a4afcd8a2d6c1c788473, or _11266006f09b2c1528659a7e",
    ),
    ("14", "_11fb6d168eab8b8452404a5d"): ("21,000万亿", "21,000 trillion"),
    ("13", "_121fd68492b7fe72a897be54"): ("zh-cn", "en-us"),
}
LOCALE_EN_US_NAVIGATOR_LANGUAGES = (["zh-CN", "zh"], ["en-US", "en"])

GPU_MODEL_OLD = "NVIDIA GeForce RTX 4060 (0x00002882)"
GPU_MODEL_NEW = "NVIDIA GeForce RTX 4090 (0x00002684)"
ENVIRONMENT_PERMISSION_OLD = "denied"
ENVIRONMENT_PERMISSION_NEW = "default"
FONT_TOKEN_RE = re.compile(r"_[0-9a-f]{24}")
CLIENT_HINT_HEADERS = {
    "platformVersion": "sec-ch-ua-platform-version",
    "architecture": "sec-ch-ua-arch",
    "bitness": "sec-ch-ua-bitness",
}


class VariantError(RuntimeError):
    pass


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _relative_path(value: str | Path) -> str:
    path = Path(str(value))
    if path.is_absolute() or ".." in path.parts:
        raise VariantError(f"answer path must stay relative to the profile directory: {value}")
    return path.as_posix()


def load_baseline(
    profile_dir: str | Path | None = None,
    profile_filename: str = PROFILE_FILENAME,
    expected_reference: str | None = EXPECTED_REFERENCE,
) -> dict[str, Any]:
    directory = Path(profile_dir or DEFAULT_BASELINE).resolve()
    profile_path = directory / profile_filename
    if not profile_path.is_file():
        raise VariantError(f"baseline profile not found: {profile_path}")
    profile = json.loads(profile_path.read_text(encoding="utf-8"))

    answer_paths: dict[str, str] = {}
    for name in ("answers", "challenge_page_answers"):
        raw = profile.get(name)
        if not isinstance(raw, str) or not raw:
            raise VariantError(f"profile has no {name} path")
        answer_paths[name] = _relative_path(raw)

    answers: dict[str, Any] = {}
    files: dict[str, str] = {}
    references: dict[str, str] = {}
    for relative in sorted(set(answer_paths.values())):
        answer_path = directory / relative
        if not answer_path.is_file():
            raise VariantError(f"answer file not found: {answer_path}")
        obj = json.loads(answer_path.read_text(encoding="utf-8"))
        reference = obj.get("reference")
        if not isinstance(reference, str) or not reference:
            raise VariantError(f"answer file has no reference: {answer_path}")
        references[relative] = reference
        answers[relative] = obj
        files[relative] = sha256_file(answer_path)
    if len(set(references.values())) != 1:
        raise VariantError(f"answer files disagree on reference build: {references}")
    reference = next(iter(references.values()))
    if expected_reference is not None and reference != expected_reference:
        raise VariantError(
            f"baseline answer reference {reference} != expected {expected_reference}; "
            "the cfsolve build may have changed"
        )

    return {
        "directory": str(directory),
        "profile_filename": profile_filename,
        "profile_path": str(profile_path),
        "profile": profile,
        "answer_paths": answer_paths,
        "answers": answers,
        "reference": reference,
        "hashes": {
            "profile": sha256_file(profile_path),
            "answers": files,
        },
    }


def copy_baseline(baseline: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
    return copy.deepcopy(baseline["profile"]), copy.deepcopy(baseline["answers"])


def find_high_entropy_user_agent(answer: dict[str, Any]) -> tuple[str, str, dict[str, Any]]:
    matches: list[tuple[str, str, dict[str, Any]]] = []
    probes = answer.get("probes")
    if not isinstance(probes, dict):
        raise VariantError("answer file has no probes object")
    for probe_id, record in probes.items():
        if not isinstance(record, dict):
            continue
        fields = record.get("fields")
        if not isinstance(fields, dict):
            continue
        for field_name, value in fields.items():
            if isinstance(value, dict) and HIGH_ENTROPY_KEYS.issubset(value.keys()):
                matches.append((str(probe_id), str(field_name), value))
    if len(matches) != 1:
        raise VariantError(
            f"expected exactly one high-entropy user-agent answer object, found {len(matches)}"
        )
    return matches[0]


def _record(changes: list[dict[str, Any]], file_name: str, path: str, old: Any, new: Any) -> None:
    if old != new:
        changes.append({
            "file": file_name,
            "path": path,
            "old": copy.deepcopy(old),
            "new": copy.deepcopy(new),
        })


def _strip_quotes(value: str) -> str:
    if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
        return value[1:-1]
    return value


def _format_brand_list(pairs: list[tuple[str, str]]) -> str:
    return ", ".join(f'"{brand}";v="{version}"' for brand, version in pairs)


def _iter_paths(value: Any, parts: tuple[str | int, ...] = ()):
    if isinstance(value, dict):
        for key, item in value.items():
            yield from _iter_paths(item, parts + (str(key),))
    elif isinstance(value, list):
        for index, item in enumerate(value):
            yield from _iter_paths(item, parts + (index,))
    else:
        yield parts, value


def _iter_nodes(value: Any, parts: tuple[str | int, ...] = ()):
    yield parts, value
    if isinstance(value, dict):
        for key, item in value.items():
            yield from _iter_nodes(item, parts + (str(key),))
    elif isinstance(value, list):
        for index, item in enumerate(value):
            yield from _iter_nodes(item, parts + (index,))


def _format_json_path(parts: tuple[str | int, ...]) -> str:
    rendered = ""
    for part in parts:
        if isinstance(part, int):
            rendered += f"[{part}]"
        else:
            rendered += f".{part}" if rendered else part
    return rendered


def _discover_graphics(answer: dict[str, Any]) -> tuple[tuple[str | int, ...], list]:
    fields = answer.get("probes", {}).get("37", {}).get("fields")
    if not isinstance(fields, dict):
        raise VariantError("answer has no probes.37.fields graphics object")
    candidates: list[tuple[tuple[str | int, ...], list]] = []
    for parts, value in _iter_nodes(fields):
        if (
            isinstance(value, list)
            and len(value) == 2
            and all(isinstance(pair, list) and len(pair) == 2 for pair in value)
            and value[0] == ["WebKit", "WebKit WebGL"]
            and all(isinstance(item, str) for item in value[1])
            and value[1][1].startswith("ANGLE (")
        ):
            candidates.append((("probes", "37", "fields") + parts, value))
    if len(candidates) != 1:
        raise VariantError(
            f"expected one WebGL vendor/renderer pair, found {len(candidates)}"
        )
    return candidates[0]


def _discover_font_enumeration(answer: dict[str, Any]):
    fields = answer.get("probes", {}).get("27", {}).get("fields")
    if not isinstance(fields, dict):
        raise VariantError("answer has no probes.27.fields font object")
    font_lists = [
        (field_name, value)
        for field_name, value in fields.items()
        if isinstance(value, list)
        and value
        and all(isinstance(item, str) and FONT_TOKEN_RE.fullmatch(item) for item in value)
    ]
    candidates = []
    for list_field, fonts in font_lists:
        counts = [
            (field_name, value)
            for field_name, value in fields.items()
            if isinstance(value, int)
            and not isinstance(value, bool)
            and value == len(fonts)
            and field_name != list_field
        ]
        if len(counts) == 1:
            candidates.append((list_field, fonts, counts[0][0], counts[0][1]))
    if len(candidates) != 1:
        raise VariantError(
            f"expected one font-token list with matching count, found {len(candidates)}"
        )
    list_field, fonts, count_field, count = candidates[0]
    return (
        ("probes", "27", "fields", list_field),
        ("probes", "27", "fields", count_field),
        fonts,
        count,
    )


def _discover_environment_permission(answer: dict[str, Any]):
    fields = answer.get("probes", {}).get("2", {}).get("fields")
    if not isinstance(fields, dict):
        raise VariantError("answer has no probes.2.fields environment-audit object")
    matches = [
        (("probes", "2", "fields") + parts, value)
        for parts, value in _iter_paths(fields)
        if value == ENVIRONMENT_PERMISSION_OLD
    ]
    if len(matches) != 1:
        raise VariantError(
            f"expected one environment permission {ENVIRONMENT_PERMISSION_OLD!r}, found {len(matches)}"
        )
    return matches[0]


def describe_replay_answers(answer: dict[str, Any]) -> dict[str, Any]:
    graphics_parts, graphics_value = _discover_graphics(answer)
    font_list_parts, font_count_parts, fonts, font_count = _discover_font_enumeration(answer)
    permission_parts, permission_value = _discover_environment_permission(answer)
    return {
        "graphics_renderer": {
            "path": _format_json_path(graphics_parts + (1, 1)),
            "value": graphics_value[1][1],
            "target": graphics_value[1][1].replace(GPU_MODEL_OLD, GPU_MODEL_NEW),
        },
        "font_enumeration": {
            "list_path": _format_json_path(font_list_parts),
            "count_path": _format_json_path(font_count_parts),
            "font_count": font_count,
            "fonts": copy.deepcopy(fonts),
            "remove_last_target_count": font_count - 1,
        },
        "environment_permission": {
            "path": _format_json_path(permission_parts),
            "value": permission_value,
            "target": ENVIRONMENT_PERMISSION_NEW,
        },
        "derived_fields_note": (
            "Replay probes contain derived hashes/metrics whose recomputation is not "
            "implemented; replay variants are diagnostics unless every dependency is known."
        ),
    }


def _assert_no_string(profile: dict[str, Any], answers: dict[str, Any], needle: str, label: str) -> None:
    for name, obj in [("[profile]", profile)] + list(answers.items()):
        for path, value in _iter_paths(obj):
            if isinstance(value, str) and needle in value:
                raise VariantError(
                    f"{label} remains in {name} {_format_json_path(path)}"
                )


def _check_no_old_version(profile: dict[str, Any], answers: dict[str, Any], old_ua: str, old_full: str) -> None:
    def strings(value: Any):
        if isinstance(value, dict):
            for item in value.values():
                yield from strings(item)
        elif isinstance(value, list):
            for item in value:
                yield from strings(item)
        elif isinstance(value, str):
            yield value

    for value in strings(profile):
        if old_ua in value or old_full in value:
            raise VariantError(f"old version string remains in profile: {value[:120]!r}")
    for rel, answer in answers.items():
        for value in strings(answer):
            if old_ua in value or old_full in value:
                raise VariantError(f"old version string remains in {rel}: {value[:120]!r}")


def _assert_high_entropy_versions(
    he: dict[str, Any], expected_major: str, expected_full: str, context: str
) -> None:
    brands = he.get("brands")
    full_versions = he.get("fullVersionList")
    if not isinstance(brands, list) or not isinstance(full_versions, list):
        raise VariantError(f"{context}: high-entropy UA answer has no brands/fullVersionList")
    brand_items = [
        item for item in brands
        if isinstance(item, dict) and item.get("brand") in BROWSER_BRANDS
    ]
    full_items = [
        item for item in full_versions
        if isinstance(item, dict) and item.get("brand") in BROWSER_BRANDS
    ]
    if not brand_items or any(str(item.get("version")) != str(expected_major) for item in brand_items):
        raise VariantError(
            f"{context}: high-entropy brands must all carry major {expected_major}"
        )
    if not full_items or any(item.get("version") != expected_full for item in full_items):
        raise VariantError(
            f"{context}: high-entropy fullVersionList must all carry {expected_full}"
        )


def apply_http_identity_variant(
    profile: dict[str, Any],
    answers: dict[str, Any],
    target_major: int,
    profile_filename: str = PROFILE_FILENAME,
) -> list[dict[str, Any]]:
    """Change Chrome version across HTTP headers, navigator, high-entropy UA answers."""
    if not isinstance(target_major, int) or target_major <= 0:
        raise VariantError(f"invalid target Chrome major: {target_major!r}")
    headers = profile.get("transport", {}).get("headers")
    if not isinstance(headers, dict):
        raise VariantError("profile has no transport.headers object")
    old_ua = headers.get("User-Agent")
    if not isinstance(old_ua, str):
        raise VariantError("profile has no transport.headers.User-Agent")
    match = re.search(r"Chrome/(\d+)\.\d+\.\d+\.\d+", old_ua)
    if not match:
        raise VariantError(f"cannot parse Chrome version from User-Agent: {old_ua!r}")
    old_major = int(match.group(1))
    if target_major == old_major:
        raise VariantError("target Chrome major equals baseline major")
    if not all(key in headers for key in ("sec-ch-ua", "sec-ch-ua-full-version", "sec-ch-ua-full-version-list")):
        raise VariantError("profile is missing Chrome client-hint headers")
    old_full = _strip_quotes(str(headers["sec-ch-ua-full-version"]))
    if not re.fullmatch(rf"{old_major}(?:\.\d+){{3}}", old_full):
        raise VariantError(f"baseline full version {old_full!r} does not match major {old_major}")
    target_full = f"{target_major}.0.0.0"
    new_ua = re.sub(r"Chrome/\d+\.\d+\.\d+\.\d+", f"Chrome/{target_full}", old_ua, count=1)
    if new_ua == old_ua:
        raise VariantError("failed to build target User-Agent")
    changes: list[dict[str, Any]] = []

    # Validate every answer file before changing anything.
    for rel, answer in answers.items():
        nav = answer.get("navigator")
        if not isinstance(nav, dict) or nav.get("userAgent") != old_ua:
            raise VariantError(f"{rel}: navigator.userAgent is not synchronized with HTTP User-Agent")
        probe_id, field_name, he = find_high_entropy_user_agent(answer)
        _assert_high_entropy_versions(he, str(old_major), old_full, rel)

    # HTTP identity.
    old_sec = str(headers["sec-ch-ua"])
    new_sec = old_sec.replace(f'v="{old_major}"', f'v="{target_major}"')
    if new_sec == old_sec:
        raise VariantError("sec-ch-ua header does not contain the baseline major version")
    headers["User-Agent"] = new_ua
    _record(changes, profile_filename, "transport.headers.User-Agent", old_ua, new_ua)
    headers["sec-ch-ua"] = new_sec
    _record(changes, profile_filename, "transport.headers.sec-ch-ua", old_sec, new_sec)
    old_full_header = headers["sec-ch-ua-full-version"]
    new_full_header = f'"{target_full}"'
    headers["sec-ch-ua-full-version"] = new_full_header
    _record(changes, profile_filename, "transport.headers.sec-ch-ua-full-version", old_full_header, new_full_header)
    old_full_list = headers["sec-ch-ua-full-version-list"]
    new_full_list = str(old_full_list).replace(old_full, target_full)
    if new_full_list == str(old_full_list):
        raise VariantError("sec-ch-ua-full-version-list does not contain the baseline full version")
    headers["sec-ch-ua-full-version-list"] = new_full_list
    _record(changes, profile_filename, "transport.headers.sec-ch-ua-full-version-list", old_full_list, new_full_list)

    # Recorded answers: navigator UA and high-entropy UA probe.
    for rel, answer in sorted(answers.items()):
        nav = answer["navigator"]
        _record(changes, rel, "navigator.userAgent", nav["userAgent"], new_ua)
        nav["userAgent"] = new_ua
        probe_id, field_name, he = find_high_entropy_user_agent(answer)
        he_root = f"probes.{probe_id}.fields.{field_name}"
        for index, item in enumerate(he["brands"]):
            if (
                isinstance(item, dict)
                and item.get("brand") in BROWSER_BRANDS
                and str(item.get("version")) == str(old_major)
            ):
                path = f"{he_root}.brands[{index}].version"
                new_brand_version = str(target_major)
                _record(changes, rel, path, item["version"], new_brand_version)
                item["version"] = new_brand_version
        for index, item in enumerate(he["fullVersionList"]):
            if (
                isinstance(item, dict)
                and item.get("brand") in BROWSER_BRANDS
                and item.get("version") == old_full
            ):
                path = f"{he_root}.fullVersionList[{index}].version"
                _record(changes, rel, path, item["version"], target_full)
                item["version"] = target_full
        _assert_high_entropy_versions(he, str(target_major), target_full, rel)

    # The old strings must not survive anywhere in either profile or answers.
    _check_no_old_version(profile, answers, old_ua, old_full)
    return changes


def apply_client_hint_variant(
    profile: dict[str, Any],
    answers: dict[str, Any],
    field: str,
    target: str,
    profile_filename: str = PROFILE_FILENAME,
) -> list[dict[str, Any]]:
    """Change one high-entropy client-hint field in HTTP headers and recorded answers."""
    if field not in CLIENT_HINT_HEADERS:
        raise VariantError(f"unsupported client-hint field: {field!r}")
    header_name = CLIENT_HINT_HEADERS[field]
    headers = profile.get("transport", {}).get("headers")
    if not isinstance(headers, dict) or header_name not in headers:
        raise VariantError(f"profile has no transport.headers.{header_name}")
    target = str(target)
    if field == "platformVersion" and not re.fullmatch(r"\d+\.\d+\.\d+", target):
        raise VariantError(f"invalid Windows platformVersion: {target!r}")
    if field == "architecture" and target not in {"x86", "arm"}:
        raise VariantError(f"unsupported architecture target: {target!r}")
    if field == "bitness" and target not in {"32", "64"}:
        raise VariantError(f"unsupported bitness target: {target!r}")
    old = _strip_quotes(str(headers[header_name]))
    if target == old:
        raise VariantError(f"target {field} equals baseline value")
    changes: list[dict[str, Any]] = []
    headers[header_name] = f'"{target}"'
    _record(changes, profile_filename, f"transport.headers.{header_name}", old, target)
    for rel, answer in sorted(answers.items()):
        probe_id, field_name, he = find_high_entropy_user_agent(answer)
        if he.get(field) != old:
            raise VariantError(
                f"{rel}: high-entropy {field} is {he.get(field)!r}, expected {old!r}"
            )
        he[field] = target
        _record(
            changes, rel, f"probes.{probe_id}.fields.{field_name}.{field}", old, target
        )
    return changes


def apply_build_version_variant(
    profile: dict[str, Any],
    answers: dict[str, Any],
    target_full: str,
    profile_filename: str = PROFILE_FILENAME,
) -> list[dict[str, Any]]:
    """Change the full Chrome build version while keeping the major version fixed."""
    headers = profile.get("transport", {}).get("headers")
    if not isinstance(headers, dict):
        raise VariantError("profile has no transport.headers object")
    old_ua = headers.get("User-Agent")
    if not isinstance(old_ua, str):
        raise VariantError("profile has no transport.headers.User-Agent")
    match = re.search(r"Chrome/(\d+)\.\d+\.\d+\.\d+", old_ua)
    if not match:
        raise VariantError(f"cannot parse Chrome major version from User-Agent: {old_ua!r}")
    major = int(match.group(1))
    old_full = _strip_quotes(str(headers.get("sec-ch-ua-full-version", "")))
    target_full = str(target_full)
    if not re.fullmatch(r"\d+\.\d+\.\d+\.\d+", target_full):
        raise VariantError(f"invalid full Chrome version: {target_full!r}")
    if not target_full.startswith(f"{major}."):
        raise VariantError(
            f"target build {target_full!r} changes the major version {major}; "
            "use a major-version bundle for that"
        )
    if target_full == old_full:
        raise VariantError("target build version equals baseline")
    if "sec-ch-ua-full-version-list" not in headers:
        raise VariantError("profile has no sec-ch-ua-full-version-list header")
    changes: list[dict[str, Any]] = []
    for rel, answer in answers.items():
        probe_id, field_name, he = find_high_entropy_user_agent(answer)
        _assert_high_entropy_versions(he, str(major), old_full, rel)
        for index, item in enumerate(he["fullVersionList"]):
            if (
                isinstance(item, dict)
                and item.get("brand") in BROWSER_BRANDS
                and item.get("version") == old_full
            ):
                path = f"probes.{probe_id}.fields.{field_name}.fullVersionList[{index}].version"
                _record(changes, rel, path, item["version"], target_full)
                item["version"] = target_full
        _assert_high_entropy_versions(he, str(major), target_full, rel)
    old_header = headers["sec-ch-ua-full-version"]
    headers["sec-ch-ua-full-version"] = f'"{target_full}"'
    _record(changes, profile_filename, "transport.headers.sec-ch-ua-full-version", old_header, f'"{target_full}"')
    old_list = str(headers["sec-ch-ua-full-version-list"])
    new_list = old_list.replace(old_full, target_full)
    if new_list == old_list:
        raise VariantError("sec-ch-ua-full-version-list does not contain the baseline build")
    headers["sec-ch-ua-full-version-list"] = new_list
    _record(changes, profile_filename, "transport.headers.sec-ch-ua-full-version-list", old_list, new_list)
    _assert_no_string(profile, answers, old_full, "old build version")
    return changes


def apply_brand_grease_variant(
    profile: dict[str, Any],
    answers: dict[str, Any],
    profile_filename: str = PROFILE_FILENAME,
) -> list[dict[str, Any]]:
    """Swap brand order/GREASE brand while keeping versions unchanged."""
    headers = profile.get("transport", {}).get("headers")
    if not isinstance(headers, dict):
        raise VariantError("profile has no transport.headers object")
    old_ua = headers.get("User-Agent")
    if not isinstance(old_ua, str):
        raise VariantError("profile has no transport.headers.User-Agent")
    match = re.search(r"Chrome/(\d+)\.\d+\.\d+\.\d+", old_ua)
    if not match:
        raise VariantError("cannot parse Chrome major version from User-Agent")
    major = int(match.group(1))
    old_full = _strip_quotes(str(headers.get("sec-ch-ua-full-version", "")))
    old_low = [
        ("Chromium", str(major)),
        ("Not.A/Brand", "24"),
        ("Google Chrome", str(major)),
    ]
    old_full_list = [
        ("Chromium", old_full),
        ("Not.A/Brand", "24.0.0.0"),
        ("Google Chrome", old_full),
    ]
    if headers.get("sec-ch-ua") != _format_brand_list(old_low):
        raise VariantError("sec-ch-ua does not match the expected baseline brand order")
    if headers.get("sec-ch-ua-full-version-list") != _format_brand_list(old_full_list):
        raise VariantError("sec-ch-ua-full-version-list does not match the expected baseline brand order")
    target_low = [
        ("Google Chrome", str(major)),
        ("Chromium", str(major)),
        ("Not)A;Brand", "24"),
    ]
    target_full_list = [
        ("Google Chrome", old_full),
        ("Chromium", old_full),
        ("Not)A;Brand", "24.0.0.0"),
    ]
    changes: list[dict[str, Any]] = []
    for rel, answer in sorted(answers.items()):
        probe_id, field_name, he = find_high_entropy_user_agent(answer)
        old_brands = he.get("brands")
        old_versions = he.get("fullVersionList")
        if not isinstance(old_brands, list) or not isinstance(old_versions, list):
            raise VariantError(f"{rel}: high-entropy brand lists are missing")
        actual_low = [
            (item.get("brand"), item.get("version"))
            for item in old_brands if isinstance(item, dict)
        ]
        actual_full = [
            (item.get("brand"), item.get("version"))
            for item in old_versions if isinstance(item, dict)
        ]
        if actual_low != old_low or actual_full != old_full_list:
            raise VariantError(f"{rel}: high-entropy brand lists do not match the HTTP headers")
        he["brands"] = [{"brand": brand, "version": version} for brand, version in target_low]
        he["fullVersionList"] = [
            {"brand": brand, "version": version} for brand, version in target_full_list
        ]
        _record(
            changes, rel, f"probes.{probe_id}.fields.{field_name}.brands", old_brands, he["brands"]
        )
        _record(
            changes, rel, f"probes.{probe_id}.fields.{field_name}.fullVersionList",
            old_versions, he["fullVersionList"],
        )
    old_low_header = headers["sec-ch-ua"]
    headers["sec-ch-ua"] = _format_brand_list(target_low)
    _record(changes, profile_filename, "transport.headers.sec-ch-ua", old_low_header, headers["sec-ch-ua"])
    old_full_header = headers["sec-ch-ua-full-version-list"]
    headers["sec-ch-ua-full-version-list"] = _format_brand_list(target_full_list)
    _record(
        changes, profile_filename, "transport.headers.sec-ch-ua-full-version-list",
        old_full_header, headers["sec-ch-ua-full-version-list"],
    )
    _assert_no_string(profile, answers, "Not.A/Brand", "old GREASE brand")
    return changes


def apply_platform_variant(
    profile: dict[str, Any],
    answers: dict[str, Any],
    update_user_agent: bool = True,
    profile_filename: str = PROFILE_FILENAME,
) -> list[dict[str, Any]]:
    """Move the Windows platform to Linux, optionally updating the reduced UA OS token."""
    headers = profile.get("transport", {}).get("headers")
    if not isinstance(headers, dict):
        raise VariantError("profile has no transport.headers object")
    if _strip_quotes(str(headers.get("sec-ch-ua-platform", ""))) != "Windows":
        raise VariantError("baseline sec-ch-ua-platform is not Windows")
    if _strip_quotes(str(headers.get("sec-ch-ua-platform-version", ""))) != "19.0.0":
        raise VariantError("baseline sec-ch-ua-platform-version is not 19.0.0")
    old_ua = headers.get("User-Agent")
    if not isinstance(old_ua, str):
        raise VariantError("profile has no transport.headers.User-Agent")
    changes: list[dict[str, Any]] = []
    for rel, answer in sorted(answers.items()):
        probe_id, field_name, he = find_high_entropy_user_agent(answer)
        if he.get("platform") != "Windows" or he.get("platformVersion") != "19.0.0":
            raise VariantError(f"{rel}: baseline high-entropy platform fields do not match Windows")
        nav = answer.get("navigator")
        if not isinstance(nav, dict) or nav.get("platform") != "Win32":
            raise VariantError(f"{rel}: baseline navigator.platform is not Win32")
        he["platform"] = "Linux"
        he["platformVersion"] = ""
        _record(changes, rel, f"probes.{probe_id}.fields.{field_name}.platform", "Windows", "Linux")
        _record(
            changes, rel, f"probes.{probe_id}.fields.{field_name}.platformVersion",
            "19.0.0", "",
        )
        nav["platform"] = "Linux x86_64"
        _record(changes, rel, "navigator.platform", "Win32", "Linux x86_64")
        if update_user_agent:
            new_ua = re.sub(r"\(Windows NT [^)]*\)", "(X11; Linux x86_64)", old_ua, count=1)
            if new_ua == old_ua:
                raise VariantError(f"{rel}: cannot derive Linux User-Agent from baseline UA")
            if nav.get("userAgent") == old_ua:
                nav["userAgent"] = new_ua
                _record(changes, rel, "navigator.userAgent", old_ua, new_ua)
    old_platform_header = headers["sec-ch-ua-platform"]
    headers["sec-ch-ua-platform"] = '"Linux"'
    _record(
        changes, profile_filename, "transport.headers.sec-ch-ua-platform",
        old_platform_header, headers["sec-ch-ua-platform"],
    )
    old_version_header = headers["sec-ch-ua-platform-version"]
    headers["sec-ch-ua-platform-version"] = '""'
    _record(
        changes, profile_filename, "transport.headers.sec-ch-ua-platform-version",
        old_version_header, headers["sec-ch-ua-platform-version"],
    )
    if update_user_agent:
        new_ua = re.sub(r"\(Windows NT [^)]*\)", "(X11; Linux x86_64)", old_ua, count=1)
        if new_ua == old_ua:
            raise VariantError("cannot derive Linux User-Agent from baseline UA")
        headers["User-Agent"] = new_ua
        _record(changes, profile_filename, "transport.headers.User-Agent", old_ua, new_ua)
    nav_facts = profile.get("second", {}).get("facts", {}).get("navigator")
    if isinstance(nav_facts, dict):
        old = nav_facts.get("platform")
        nav_facts["platform"] = "Linux x86_64"
        _record(changes, profile_filename, "second.facts.navigator.platform", old, "Linux x86_64")
    return changes


def apply_navigator_variant(
    profile: dict[str, Any],
    answers: dict[str, Any],
    field: str,
    value: Any,
    profile_filename: str = PROFILE_FILENAME,
) -> list[dict[str, Any]]:
    if field not in ALLOWED_NAVIGATOR_FIELDS:
        raise VariantError(f"navigator field is not in the controlled set: {field}")
    if isinstance(value, bool) or not isinstance(value, (int, float)) or value <= 0:
        raise VariantError(f"navigator field {field} needs a positive number, got {value!r}")
    facts = profile.get("second", {}).get("facts")
    if not isinstance(facts, dict):
        raise VariantError("profile has no second.facts object")
    nav_facts = facts.get("navigator")
    if not isinstance(nav_facts, dict):
        raise VariantError("profile has no second.facts.navigator object")
    changes: list[dict[str, Any]] = []
    old = nav_facts.get(field)
    nav_facts[field] = copy.deepcopy(value)
    _record(changes, profile_filename, f"second.facts.navigator.{field}", old, value)
    for rel, answer in sorted(answers.items()):
        nav = answer.get("navigator")
        if not isinstance(nav, dict):
            raise VariantError(f"{rel}: answer has no navigator object")
        old = nav.get(field)
        nav[field] = copy.deepcopy(value)
        _record(changes, rel, f"navigator.{field}", old, value)
    return changes


def apply_connection_variant(
    profile: dict[str, Any],
    answers: dict[str, Any],
    values: dict[str, Any],
    profile_filename: str = PROFILE_FILENAME,
) -> list[dict[str, Any]]:
    second = profile.get("second")
    if not isinstance(second, dict):
        raise VariantError("profile has no second object")
    facts = second.get("facts")
    image = second.get("image")
    if not isinstance(facts, dict) or not isinstance(image, dict):
        raise VariantError("profile has no second.facts/second.image objects")
    connection = facts.get("connection")
    if not isinstance(connection, dict):
        raise VariantError("profile has no second.facts.connection object")
    old_effective = connection.get("effectiveType")
    old_image_effective = image.get("effective_type")
    if old_effective != old_image_effective:
        raise VariantError("baseline effectiveType and image.effective_type disagree")
    if not isinstance(values, dict) or "effectiveType" not in values:
        raise VariantError("connection variant needs an effectiveType value")
    changes: list[dict[str, Any]] = []
    for key, value in values.items():
        old = connection.get(key)
        connection[key] = copy.deepcopy(value)
        _record(changes, profile_filename, f"second.facts.connection.{key}", old, value)
    new_effective = connection.get("effectiveType")
    image["effective_type"] = new_effective
    _record(
        changes, profile_filename, "second.image.effective_type", old_image_effective, new_effective
    )
    if connection.get("effectiveType") != image.get("effective_type"):
        raise VariantError("connection effectiveType and image.effective_type disagree after mutation")
    return changes


def apply_browser_layout_variant(
    profile: dict[str, Any],
    answers: dict[str, Any],
    width: int,
    height: int,
    profile_filename: str = PROFILE_FILENAME,
) -> list[dict[str, Any]]:
    if not isinstance(width, int) or not isinstance(height, int) or width <= 0 or height <= 0:
        raise VariantError(f"invalid browser viewport: {width!r}x{height!r}")
    browser = profile.get("browser")
    if not isinstance(browser, dict):
        raise VariantError("profile has no browser layout object")
    changes: list[dict[str, Any]] = []
    for field, value in (("inner_width", width), ("inner_height", height)):
        old = browser.get(field)
        browser[field] = value
        _record(changes, profile_filename, f"browser.{field}", old, value)
    return changes


def apply_interaction_variant(
    profile: dict[str, Any],
    answers: dict[str, Any],
    field: str,
    value: Any,
    profile_filename: str = PROFILE_FILENAME,
) -> list[dict[str, Any]]:
    if field not in {"device_pixel_ratio", "touch"}:
        raise VariantError(f"unsupported interaction field: {field!r}")
    interaction = profile.get("interaction")
    if not isinstance(interaction, dict):
        raise VariantError("profile has no interaction object")
    if field == "device_pixel_ratio":
        if isinstance(value, bool) or not isinstance(value, (int, float)) or value <= 0:
            raise VariantError(f"invalid device_pixel_ratio: {value!r}")
    if field == "touch" and not isinstance(value, bool):
        raise VariantError(f"invalid touch value: {value!r}")
    old = interaction.get(field)
    interaction[field] = value
    changes: list[dict[str, Any]] = []
    _record(changes, profile_filename, f"interaction.{field}", old, value)
    return changes


def apply_worker_navigator_extra_variant(
    profile: dict[str, Any],
    answers: dict[str, Any],
    field: str,
    value: Any,
    profile_filename: str = PROFILE_FILENAME,
) -> list[dict[str, Any]]:
    if field not in {"platform", "languages"}:
        raise VariantError(f"unsupported worker navigator extra field: {field!r}")
    if field == "platform" and (not isinstance(value, str) or not value):
        raise VariantError(f"invalid worker platform: {value!r}")
    if field == "languages":
        if (
            not isinstance(value, list)
            or not value
            or any(not isinstance(item, str) or not item for item in value)
        ):
            raise VariantError(f"invalid worker languages: {value!r}")
    facts = profile.get("second", {}).get("facts")
    navigator = facts.get("navigator") if isinstance(facts, dict) else None
    if not isinstance(navigator, dict):
        raise VariantError("profile has no second.facts.navigator object")
    old = navigator.get(field)
    navigator[field] = copy.deepcopy(value)
    changes: list[dict[str, Any]] = []
    _record(changes, profile_filename, f"second.facts.navigator.{field}", old, value)
    return changes


def apply_transport_variant(
    profile: dict[str, Any],
    answers: dict[str, Any],
    target: dict[str, Any],
    profile_filename: str = PROFILE_FILENAME,
) -> list[dict[str, Any]]:
    transport = profile.get("transport")
    if not isinstance(transport, dict):
        raise VariantError("profile has no transport object")
    if not isinstance(target, dict) or not target:
        raise VariantError("transport variant needs profile/platform values")
    changes: list[dict[str, Any]] = []
    if "profile" in target:
        value = str(target["profile"])
        if value not in ALLOWED_TRANSPORT_PROFILES:
            raise VariantError(f"unsupported transport profile: {value!r}")
        old = transport.get("profile")
        if old == value:
            raise VariantError("transport profile equals baseline")
        transport["profile"] = value
        _record(changes, profile_filename, "transport.profile", old, value)
    if "platform" in target:
        value = str(target["platform"])
        if value not in ALLOWED_TRANSPORT_PLATFORMS:
            raise VariantError(f"unsupported transport platform: {value!r}")
        old = transport.get("platform")
        if old == value:
            raise VariantError("transport platform equals baseline")
        transport["platform"] = value
        _record(changes, profile_filename, "transport.platform", old, value)
    if not changes:
        raise VariantError("transport variant made no change")
    return changes


def apply_locale_variant(
    profile: dict[str, Any],
    answers: dict[str, Any],
    target_locale: str = "en-US",
    profile_filename: str = PROFILE_FILENAME,
) -> list[dict[str, Any]]:
    """Change navigator languages and the recorded locale/Intl answers to en-US."""
    if target_locale != "en-US":
        raise VariantError(f"unsupported locale target: {target_locale!r}")
    old_languages, new_languages = LOCALE_EN_US_NAVIGATOR_LANGUAGES
    facts = profile.get("second", {}).get("facts")
    if not isinstance(facts, dict) or not isinstance(facts.get("navigator"), dict):
        raise VariantError("profile has no second.facts.navigator object")
    nav_facts = facts["navigator"]
    changes: list[dict[str, Any]] = []
    old_value = nav_facts.get("languages")
    if old_value is not None and old_value != old_languages:
        raise VariantError(
            f"second.facts.navigator.languages {old_value!r} is not the baseline locale"
        )
    nav_facts["languages"] = copy.deepcopy(new_languages)
    _record(changes, profile_filename, "second.facts.navigator.languages", old_value, new_languages)

    for rel, answer in sorted(answers.items()):
        nav = answer.get("navigator")
        if not isinstance(nav, dict):
            raise VariantError(f"{rel}: answer has no navigator object")
        if nav.get("languages") != old_languages:
            raise VariantError(
                f"{rel}: navigator.languages {nav.get('languages')!r} is not the baseline locale"
            )
        _record(changes, rel, "navigator.languages", nav["languages"], new_languages)
        nav["languages"] = copy.deepcopy(new_languages)
        if "language" in nav:
            if nav["language"] != "zh-CN":
                raise VariantError(f"{rel}: navigator.language is not the baseline value")
            _record(changes, rel, "navigator.language", nav["language"], "en-US")
            nav["language"] = "en-US"

        probes = answer.get("probes")
        if not isinstance(probes, dict):
            raise VariantError(f"{rel}: answer has no probes object")
        for (probe_id, field_name), (old, new) in LOCALE_EN_US_FIELD_CHANGES.items():
            record = probes.get(probe_id)
            fields = record.get("fields") if isinstance(record, dict) else None
            if not isinstance(fields, dict) or field_name not in fields:
                raise VariantError(
                    f"{rel}: expected locale field probes.{probe_id}.fields.{field_name} is missing"
                )
            current = fields[field_name]
            if current != old:
                raise VariantError(
                    f"{rel}: locale field probes.{probe_id}.fields.{field_name} has "
                    f"{current!r}, expected {old!r}"
                )
            fields[field_name] = copy.deepcopy(new)
            _record(changes, rel, f"probes.{probe_id}.fields.{field_name}", current, new)
    return changes


def apply_graphics_variant(
    profile: dict[str, Any],
    answers: dict[str, Any],
) -> list[dict[str, Any]]:
    changes: list[dict[str, Any]] = []
    for rel, answer in sorted(answers.items()):
        parts, value = _discover_graphics(answer)
        renderer = value[1][1]
        if renderer.count(GPU_MODEL_OLD) != 1:
            raise VariantError(f"{rel}: expected exactly one baseline GPU model in renderer")
        new_renderer = renderer.replace(GPU_MODEL_OLD, GPU_MODEL_NEW, 1)
        value[1][1] = new_renderer
        _record(changes, rel, _format_json_path(parts + (1, 1)), renderer, new_renderer)

    for rel, answer in answers.items():
        for _parts, value in _iter_paths(answer):
            if isinstance(value, str) and GPU_MODEL_OLD in value:
                raise VariantError(f"{rel}: stale GPU model remains after mutation")
    return changes


def apply_fonts_variant(
    profile: dict[str, Any],
    answers: dict[str, Any],
) -> list[dict[str, Any]]:
    discoveries = {}
    for rel, answer in sorted(answers.items()):
        discoveries[rel] = _discover_font_enumeration(answer)
    lists = [item[2] for item in discoveries.values()]
    if not lists or any(item != lists[0] for item in lists[1:]):
        raise VariantError("answer files do not agree on the font-token list")
    if any(not fonts for _lp, _cp, fonts, _count in discoveries.values()):
        raise VariantError("font-token list is empty")
    changes: list[dict[str, Any]] = []
    for rel, answer in sorted(answers.items()):
        list_parts, count_parts, fonts, count = discoveries[rel]
        if len(fonts) != count:
            raise VariantError(f"{rel}: font list length does not match count")
        removed = fonts[-1]
        fonts.pop()
        fields = answer["probes"]["27"]["fields"]
        list_field = list_parts[-1]
        count_field = count_parts[-1]
        fields[count_field] = len(fonts)
        _record(changes, rel, _format_json_path(list_parts), fonts + [removed], fonts)
        _record(changes, rel, _format_json_path(count_parts), count, len(fonts))
    return changes


def apply_environment_permission_variant(
    profile: dict[str, Any],
    answers: dict[str, Any],
) -> list[dict[str, Any]]:
    changes: list[dict[str, Any]] = []
    for rel, answer in sorted(answers.items()):
        parts, value = _discover_environment_permission(answer)
        fields = answer["probes"]["2"]["fields"]
        # Resolve the tail path and update in place.
        target = fields
        for part in parts[3:-1]:
            target = target[int(part)] if isinstance(part, int) else target[part]
        last = parts[-1]
        if isinstance(last, int):
            target[last] = ENVIRONMENT_PERMISSION_NEW
        else:
            target[last] = ENVIRONMENT_PERMISSION_NEW
        _record(changes, rel, _format_json_path(parts), value, ENVIRONMENT_PERMISSION_NEW)
    return changes


COMBINATION_OPERATIONS = [
    {"kind": "navigator", "target": {"field": "deviceMemory", "value": 8}},
    {"kind": "graphics", "target": {"gpu_model": GPU_MODEL_NEW}},
    {"kind": "fonts", "target": {"remove_font_count": 1}},
    {"kind": "environment", "target": {"permission": ENVIRONMENT_PERMISSION_NEW}},
]


def apply_operation(
    profile: dict[str, Any],
    answers: dict[str, Any],
    kind: str,
    target: dict[str, Any],
    profile_filename: str = PROFILE_FILENAME,
) -> list[dict[str, Any]]:
    if kind == "http_identity":
        return apply_http_identity_variant(
            profile, answers, int(target["major"]), profile_filename
        )
    if kind == "client_hint":
        return apply_client_hint_variant(
            profile, answers, str(target["field"]), str(target["value"]), profile_filename
        )
    if kind == "build_version":
        return apply_build_version_variant(
            profile, answers, str(target["full_version"]), profile_filename
        )
    if kind == "brand_grease":
        return apply_brand_grease_variant(profile, answers, profile_filename)
    if kind == "platform":
        return apply_platform_variant(
            profile, answers, bool(target.get("update_user_agent", True)), profile_filename
        )
    if kind == "transport":
        return apply_transport_variant(profile, answers, target, profile_filename)
    if kind == "connection":
        return apply_connection_variant(
            profile, answers, target, profile_filename
        )
    if kind == "browser_layout":
        return apply_browser_layout_variant(
            profile, answers, int(target["width"]), int(target["height"]), profile_filename
        )
    if kind == "interaction":
        return apply_interaction_variant(
            profile, answers, str(target["field"]), target["value"], profile_filename
        )
    if kind == "worker_navigator_extra":
        return apply_worker_navigator_extra_variant(
            profile, answers, str(target["field"]), target["value"], profile_filename
        )
    if kind == "navigator":
        return apply_navigator_variant(
            profile, answers, str(target["field"]), target["value"], profile_filename
        )
    if kind == "locale_intl":
        return apply_locale_variant(
            profile, answers, str(target["locale"]), profile_filename
        )
    if kind == "graphics":
        return apply_graphics_variant(profile, answers)
    if kind == "fonts":
        return apply_fonts_variant(profile, answers)
    if kind == "environment":
        return apply_environment_permission_variant(profile, answers)
    raise VariantError(f"unsupported variant kind: {kind!r}")


def _experimental_stability_plans() -> list[dict[str, Any]]:
    plans: list[dict[str, Any]] = []
    all_operations = [
        {"kind": "browser_layout", "target": {"width": 1920, "height": 1080}},
        {"kind": "interaction", "target": {"field": "device_pixel_ratio", "value": 2.0}},
        {"kind": "interaction", "target": {"field": "touch", "value": True}},
        {"kind": "platform", "target": {"update_user_agent": False}},
        {"kind": "transport", "target": {"platform": "windows"}},
        {"kind": "transport", "target": {"profile": "chrome_146"}},
        {"kind": "graphics", "target": {"gpu_model": GPU_MODEL_NEW}},
        {"kind": "fonts", "target": {"remove_font_count": 1}},
        {"kind": "environment", "target": {"permission": ENVIRONMENT_PERMISSION_NEW}},
    ]
    plans.append({
        "id": "stability_all_experimental",
        "group": "experimental_random_stability",
        "kind": "combination",
        "target": {"operations": [copy.deepcopy(op) for op in all_operations]},
        "description": "all diagnostic experimental fields enabled at once",
        "diagnostic": True,
        "dependency_status": "all_diagnostic_fields_enabled",
    })
    rng = random.Random(EXPERIMENTAL_STABILITY_SEED)
    viewports = [(1280, 720), (1366, 768), (1920, 1080)]
    for index in range(1, 6):
        viewport = viewports[rng.randrange(len(viewports))]
        dpr = rng.choice([1, 2])
        touch = rng.choice([False, True])
        platform = rng.choice(["windows", "linux"])
        worker = rng.choice(["inherit", "linux"])
        transport_platform = rng.choice(["linux", "windows"])
        transport_profile = rng.choice(["chrome_149", "chrome_146"])
        gpu = rng.choice([False, True])
        fonts = rng.choice([False, True])
        environment = rng.choice([False, True])
        operations: list[dict[str, Any]] = []
        if viewport != (1280, 720):
            operations.append({
                "kind": "browser_layout",
                "target": {"width": viewport[0], "height": viewport[1]},
            })
        if dpr != 1:
            operations.append({
                "kind": "interaction",
                "target": {"field": "device_pixel_ratio", "value": dpr},
            })
        if touch:
            operations.append({
                "kind": "interaction",
                "target": {"field": "touch", "value": True},
            })
        if platform == "linux":
            operations.append({"kind": "platform", "target": {"update_user_agent": False}})
        elif worker == "linux":
            operations.append({
                "kind": "worker_navigator_extra",
                "target": {"field": "platform", "value": "Linux x86_64"},
            })
        if transport_platform != "linux":
            operations.append({
                "kind": "transport",
                "target": {"platform": transport_platform},
            })
        if transport_profile != "chrome_149":
            operations.append({
                "kind": "transport",
                "target": {"profile": transport_profile},
            })
        if gpu:
            operations.append({"kind": "graphics", "target": {"gpu_model": GPU_MODEL_NEW}})
        if fonts:
            operations.append({"kind": "fonts", "target": {"remove_font_count": 1}})
        if environment:
            operations.append({
                "kind": "environment",
                "target": {"permission": ENVIRONMENT_PERMISSION_NEW},
            })
        if not operations:
            operations.append({
                "kind": "interaction",
                "target": {"field": "touch", "value": True},
            })
        plans.append({
            "id": f"stability_random_{index:02d}",
            "group": "experimental_random_stability",
            "kind": "combination",
            "target": {"operations": operations},
            "description": (
                f"seeded random experimental profile {index} "
                f"(seed={EXPERIMENTAL_STABILITY_SEED})"
            ),
            "diagnostic": True,
            "dependency_status": "random_experimental_pool",
        })
    return plans


def variant_plan(group: str | None = None) -> list[dict[str, Any]]:
    plans: list[dict[str, Any]] = []
    for major in HTTP_IDENTITY_TARGETS:
        plans.append({
            "id": f"http_ua_{major}",
            "group": "http_identity",
            "kind": "http_identity",
            "target": {"major": major},
            "description": f"HTTP identity bundle targeting Chrome {major}.0.0.0",
        })
    for field, value in WORKER_NAVIGATOR_TARGETS:
        plans.append({
            "id": f"nav_{field.lower()}_{value}",
            "group": "worker_navigator",
            "kind": "navigator",
            "target": {"field": field, "value": value},
            "description": f"worker navigator {field}={value} synchronized into profile facts and answers",
        })
    for field, value, variant_id in WORKER_NAVIGATOR_EXPANSION_TARGETS:
        plans.append({
            "id": variant_id,
            "group": "worker_navigator_expansion",
            "kind": "navigator",
            "target": {"field": field, "value": value},
            "description": f"worker navigator {field}={value} expansion variant",
        })
    for field, target, variant_id in HTTP_HIGH_ENTROPY_EXPANSION_TARGETS:
        plans.append({
            "id": variant_id,
            "group": "http_high_entropy_expansion",
            "kind": "client_hint",
            "target": {"field": field, "value": target},
            "description": f"high-entropy client hint {field}={target} synchronized across HTTP and answers",
        })
    for variant_id, target_full in HTTP_BUILD_VERSION_TARGETS:
        plans.append({
            "id": variant_id,
            "group": "http_build_version_expansion",
            "kind": "build_version",
            "target": {"full_version": target_full},
            "description": f"Chrome build version {target_full} synchronized across HTTP and high-entropy answers",
        })
    plans.append({
        "id": "http_brand_grease_alt",
        "group": "http_brand_grease_expansion",
        "kind": "brand_grease",
        "target": {},
        "description": "alternate Chrome brand order and GREASE brand synchronized across HTTP and high-entropy answers",
    })
    for variant_id, update_user_agent in HTTP_PLATFORM_TARGETS:
        plans.append({
            "id": variant_id,
            "group": "http_platform_expansion",
            "kind": "platform",
            "target": {"update_user_agent": update_user_agent},
            "description": (
                "Windows to Linux platform bundle"
                + ("" if update_user_agent else " without changing the reduced User-Agent")
            ),
            "diagnostic": True,
            "dependency_status": "os_bundle_leaves_windows_gpu_font_answers",
        })
    for variant_id, target in TRANSPORT_TARGETS:
        plans.append({
            "id": variant_id,
            "group": "transport_expansion",
            "kind": "transport",
            "target": copy.deepcopy(target),
            "description": "transport/TLS profile field variant",
            "diagnostic": True,
            "dependency_status": "network_layer_only_no_answer_sync",
        })
    for variant_id, target in CONNECTION_TARGETS:
        plans.append({
            "id": variant_id,
            "group": "connection_facts_expansion",
            "kind": "connection",
            "target": copy.deepcopy(target),
            "description": "synchronized network connection facts and image effective type",
        })
    for variant_id, width, height in BROWSER_LAYOUT_TARGETS:
        plans.append({
            "id": variant_id,
            "group": "viewport_layout_expansion",
            "kind": "browser_layout",
            "target": {"width": width, "height": height},
            "description": f"browser viewport {width}x{height}",
            "diagnostic": True,
            "dependency_status": "profile_layout_affects_computed_page_signals",
        })
    for variant_id, field, value in INTERACTION_DISPLAY_TARGETS:
        plans.append({
            "id": variant_id,
            "group": "interaction_display_expansion",
            "kind": "interaction",
            "target": {"field": field, "value": value},
            "description": f"interaction {field}={value}",
            "diagnostic": True,
            "dependency_status": "interaction_values_need_answer_sync_check",
        })
    for variant_id, field, value in WORKER_NAVIGATOR_EXTRA_TARGETS:
        plans.append({
            "id": variant_id,
            "group": "worker_navigator_extra_expansion",
            "kind": "worker_navigator_extra",
            "target": {"field": field, "value": value},
            "description": f"worker navigator {field}={value} only",
            "diagnostic": True,
            "dependency_status": "worker_only_not_synced_with_main_navigator",
        })
    for variant_id, operations in WORKER_NAVIGATOR_COMBINATIONS:
        plans.append({
            "id": variant_id,
            "group": "worker_navigator_combination",
            "kind": "combination",
            "target": {
                "operations": [
                    {"kind": "navigator", "target": {"field": field, "value": value}}
                    for field, value in operations
                ],
            },
            "description": "worker navigator combination: " + ", ".join(
                f"{field}={value}" for field, value in operations
            ),
        })
    for variant_id, operations in SAFE_FIELD_COMBINATIONS:
        plans.append({
            "id": variant_id,
            "group": "safe_fields_combination",
            "kind": "combination",
            "target": {"operations": [copy.deepcopy(op) for op in operations]},
            "description": "combined worker navigator and HTTP high-entropy safe fields",
        })
    for variant_id, operations in MEGA_COMBINATION_TARGETS:
        plans.append({
            "id": variant_id,
            "group": "mega_combination",
            "kind": "combination",
            "target": {"operations": [copy.deepcopy(op) for op in operations]},
            "description": "combined new safe and diagnostic candidate fields",
            "diagnostic": True,
            "dependency_status": "mixed_fully_synced_and_diagnostic_fields",
        })
    plans.append({
        "id": "locale_en_us",
        "group": "locale_intl",
        "kind": "locale_intl",
        "target": {"locale": "en-US"},
        "description": "navigator languages plus recorded Intl and keyboard-layout locale values for en-US",
    })
    for descriptor in (
        {
            "id": "graphics_rtx_4090",
            "kind": "graphics",
            "target": {"gpu_model": GPU_MODEL_NEW},
            "description": "replace the direct WebGL renderer model string with RTX 4090",
        },
        {
            "id": "fonts_remove_one",
            "kind": "fonts",
            "target": {"remove_font_count": 1},
            "description": "remove the last recorded font token and decrement the font count",
        },
        {
            "id": "environment_permission_default",
            "kind": "environment",
            "target": {"permission": ENVIRONMENT_PERMISSION_NEW},
            "description": "change the unique environment-audit permission string from denied to default",
        },
    ):
        descriptor.update({
            "group": "replayed_device_answers",
            "diagnostic": True,
            "dependency_status": "partial_recorded_answer",
        })
        plans.append(descriptor)
    plans.append({
        "id": "combo_passed_fields",
        "group": "combination",
        "kind": "combination",
        "target": {"operations": copy.deepcopy(COMBINATION_OPERATIONS)},
        "description": (
            "single selected combination of deviceMemory=8 plus the three "
            "diagnostic replay changes that passed single-factor confirmation"
        ),
        "diagnostic": True,
        "dependency_status": "mixed_with_partial_recorded_fields",
    })
    plans.extend(_experimental_stability_plans())
    if group is not None:
        plans = [item for item in plans if item["group"] == group]
    return plans


def build_variant(baseline: dict[str, Any], descriptor: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any], list[dict[str, Any]]]:
    profile, answers = copy_baseline(baseline)
    kind = descriptor.get("kind")
    target = descriptor.get("target", {})
    if kind == "combination":
        operations = target.get("operations")
        if not isinstance(operations, list) or not operations:
            raise VariantError("combination variant needs a non-empty operations list")
        changes = []
        for operation in operations:
            changes.extend(
                apply_operation(
                    profile, answers, str(operation["kind"]), operation.get("target", {}),
                    baseline["profile_filename"],
                )
            )
    else:
        changes = apply_operation(
            profile, answers, str(kind), target, baseline["profile_filename"]
        )
    for answer in answers.values():
        if answer.get("reference") != baseline["reference"]:
            raise VariantError("variant changed the answer reference build")
    return profile, answers, changes


def write_profile_dir(
    directory: Path,
    profile: dict[str, Any],
    answers: dict[str, Any],
    profile_filename: str = PROFILE_FILENAME,
) -> None:
    directory.mkdir(parents=True, exist_ok=True)
    (directory / profile_filename).write_text(
        json.dumps(profile, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    for relative, answer in sorted(answers.items()):
        path = directory / _relative_path(relative)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(answer, ensure_ascii=False, indent=2), encoding="utf-8")


def _all_strings(value: Any, prefix: str = ""):
    if isinstance(value, dict):
        for key, item in value.items():
            yield from _all_strings(item, f"{prefix}.{key}" if prefix else str(key))
    elif isinstance(value, list):
        for index, item in enumerate(value):
            yield from _all_strings(item, f"{prefix}[{index}]")
    elif isinstance(value, str):
        yield prefix, value


def _probe_root_paths(answer: dict[str, Any], group: str) -> dict[str, Any]:
    result: dict[str, Any] = {}
    probes = answer.get("probes", {})
    for probe_id in REPLAYED_PROBE_GROUPS.get(group, ()):
        record = probes.get(probe_id)
        if not isinstance(record, dict):
            result[probe_id] = {"present": False}
            continue
        fields = record.get("fields")
        field_paths = []
        if isinstance(fields, dict):
            field_paths = [f"probes.{probe_id}.fields.{name}" for name in fields]
        result[probe_id] = {"present": True, "field_paths": field_paths}
    return result


def mapping_report(baseline: dict[str, Any]) -> dict[str, Any]:
    profile = baseline["profile"]
    headers = profile.get("transport", {}).get("headers", {})
    http_paths = {
        "user_agent": "transport.headers.User-Agent",
        "sec_ch_ua": "transport.headers.sec-ch-ua",
        "sec_ch_ua_full_version": "transport.headers.sec-ch-ua-full-version",
        "sec_ch_ua_full_version_list": "transport.headers.sec-ch-ua-full-version-list",
    }
    answer_map: dict[str, Any] = {}
    for rel, answer in sorted(baseline["answers"].items()):
        probe_id, field_name, he = find_high_entropy_user_agent(answer)
        answer_map[rel] = {
            "reference": answer.get("reference"),
            "navigator_path": "navigator",
            "navigator_current": copy.deepcopy(answer.get("navigator", {})),
            "high_entropy_user_agent": {
                "path": f"probes.{probe_id}.fields.{field_name}",
                "probe": probe_id,
                "field": field_name,
                "brands": copy.deepcopy(he.get("brands")),
                "fullVersionList": copy.deepcopy(he.get("fullVersionList")),
                "platform": he.get("platform"),
                "platformVersion": he.get("platformVersion"),
                "architecture": he.get("architecture"),
                "bitness": he.get("bitness"),
                "mobile": he.get("mobile"),
                "model": he.get("model"),
            },
            "replayed_probe_roots": {
                group: _probe_root_paths(answer, group)
                for group in (
                    "environment_audit", "environment", "intl", "keyboard_layout",
                    "font_enumeration", "graphics", "audio",
                )
            },
            "locale_intl_paths": {
                f"probes.{probe_id}.fields.{field_name}": {
                    "current": copy.deepcopy(old),
                    "en_us_target": copy.deepcopy(new),
                }
                for (probe_id, field_name), (old, new) in LOCALE_EN_US_FIELD_CHANGES.items()
            },
            "replayed_device_answers": describe_replay_answers(answer),
        }
    return {
        "schema": 1,
        "cfsolve_source_commit": CFSOLVE_SOURCE_COMMIT,
        "reference": baseline["reference"],
        "host_timezone": {
            "name": datetime.now().astimezone().tzname(),
            "utc_offset_seconds": datetime.now().astimezone().utcoffset().total_seconds(),
            "note": "The locale/Intl probe follows the host time zone; this run kept it fixed.",
        },
        "baseline": {
            "directory": baseline["directory"],
            "profile_filename": baseline["profile_filename"],
            "hashes": baseline["hashes"],
        },
        "profile": {
            "engine": profile.get("engine"),
            "transport_profile": profile.get("transport", {}).get("profile"),
            "transport_platform": profile.get("transport", {}).get("platform"),
            "http_identity_paths": http_paths,
            "http_identity_current": {key: copy.deepcopy(headers.get(key)) for key in (
                "User-Agent", "sec-ch-ua", "sec-ch-ua-full-version", "sec-ch-ua-full-version-list"
            )},
            "navigator_path": "second.facts.navigator",
            "navigator_current": copy.deepcopy(profile.get("second", {}).get("facts", {}).get("navigator", {})),
        },
        "answers": answer_map,
        "variant_plan": variant_plan(),
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="command", required=True)
    map_cmd = sub.add_parser("map", help="discover profile/answers identity paths")
    map_cmd.add_argument("--baseline", default=str(DEFAULT_BASELINE))
    map_cmd.add_argument("--profile-filename", default=PROFILE_FILENAME)
    map_cmd.add_argument("--output", required=True)
    map_cmd.add_argument("--expected-reference", default=EXPECTED_REFERENCE)
    args = parser.parse_args()
    try:
        baseline = load_baseline(args.baseline, args.profile_filename, args.expected_reference)
        report = mapping_report(baseline)
        output = Path(args.output)
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        print(json.dumps({"output": str(output), "reference": report["reference"]}, ensure_ascii=False))
    except VariantError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
