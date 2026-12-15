#!/usr/bin/env python3
"""Generate a temporary cfsolve Chrome profile from validated randomization lists.

The safe tier changes only fully synchronized fields.  The diagnostic tier
changes only the experimental/diagnostic fields while keeping safe fields at
baseline.  The full tier combines both with compatibility constraints.
"""
from __future__ import annotations

import argparse
import copy
import json
import random
import secrets
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
import profile_field_variants as pfv  # noqa: E402

FORBIDDEN_TARGETS = (
    "http major version bundle (149/146)",
    "locale/Intl en-US",
    "worker navigator languages en-US",
    "full Windows-to-Linux bundle including User-Agent",
    "deviceMemory=16 (one network timeout; not an automatic value)",
)

EMPIRICAL_SUCCESS_EVIDENCE = {
    "source": "cf/docs/cf-chrome-profile-randomizable-fields-20261215-matrix.json",
    "network_timeouts_excluded": True,
    "pool_eligible_variant_trials": {
        "successes": 421,
        "trials": 421,
        "rate": 1.0,
        "by_tier": {
            "safe": {"successes": 185, "trials": 185},
            "diagnostic": {"successes": 206, "trials": 206},
            "mixed": {"successes": 30, "trials": 30},
        },
        "note": (
            "Variant trials only, excluding controls, network timeouts, deliberate "
            "failed-field tests, and deviceMemory=16-related variants."
        ),
    },
    "stability_campaign_variant_trials": {
        "primary": {"successes": 82, "trials": 82},
        "retest": {"successes": 14, "trials": 14},
    },
    "controls": {"successes": 40, "trials": 40},
    "all_variant_trials_excluding_timeouts": {
        "successes": 437, "trials": 447, "rate": 0.97763,
    },
    "all_trial_data_context": {
        "trials_including_timeouts": 490,
        "successes": 477,
        "failures": 13,
        "network_timeouts": 3,
        "answer_failures": 10,
        "all_trials_excluding_timeouts": {"successes": 477, "trials": 487, "rate": 0.97947},
    },
    "excluded_from_randomization_pool": [
        "Chrome major version 149/146 bundles",
        "locale/Intl en-US",
        "worker navigator languages en-US",
        "full Windows-to-Linux bundle including User-Agent",
        "deviceMemory=16",
    ],
}

SAFE_FIELD_VALUES = {
    "worker_navigator.hardwareConcurrency": [8, 12, 16],
    "worker_navigator.deviceMemory": [4, 8],
    "http_high_entropy.platformVersion": ["10.0.0", "15.0.0", "19.0.0"],
    "http_high_entropy.architecture_bitness": [
        {"architecture": "x86", "bitness": "64"},
        {"architecture": "arm", "bitness": "64"},
        {"architecture": "x86", "bitness": "32"},
    ],
    "chrome_build_version": ["158.0.8127.108", "158.0.8127.109", "158.0.8127.100"],
    "connection": [
        {"name": "4g", "values": {"downlink": 1.5, "effectiveType": "4g", "rtt": 100, "saveData": False}},
        {"name": "3g", "values": {"downlink": 0.6, "effectiveType": "3g", "rtt": 350, "saveData": False}},
        {"name": "2g", "values": {"downlink": 0.05, "effectiveType": "2g", "rtt": 1500, "saveData": False}},
    ],
    "http_brand_grease": ["baseline", "alternate"],
}
EXPERIMENTAL_FIELD_VALUES = {
    "browser_viewport": [[1280, 720], [1366, 768], [1920, 1080]],
    "interaction.device_pixel_ratio": [1, 2],
    "interaction.touch": [False, True],
    "transport.platform": ["linux", "windows"],
    "transport.profile": ["chrome_149", "chrome_146"],
    "graphics_gpu": ["baseline", "rtx_4090"],
    "font_list": ["baseline", "remove_one"],
    "environment_permission": ["denied", "default"],
}
PLATFORM_STATES = [
    {"id": "windows", "main_platform": "windows", "worker_platform": "baseline"},
    {"id": "windows_worker_linux", "main_platform": "windows", "worker_platform": "Linux x86_64"},
    {"id": "linux_partial", "main_platform": "linux", "worker_platform": "Linux x86_64"},
]
BASELINE_PLATFORM_VERSION = "19.0.0"
BASELINE_BUILD_VERSION = "158.0.8127.108"
BASELINE_CONNECTION = "4g"
BASELINE_BRAND = "baseline"


def _safe_core_choices() -> dict[str, list[Any]]:
    return {
        "hardwareConcurrency": SAFE_FIELD_VALUES["worker_navigator.hardwareConcurrency"],
        "deviceMemory": SAFE_FIELD_VALUES["worker_navigator.deviceMemory"],
        "architectureBitness": SAFE_FIELD_VALUES["http_high_entropy.architecture_bitness"],
        "buildVersion": SAFE_FIELD_VALUES["chrome_build_version"],
        "connection": SAFE_FIELD_VALUES["connection"],
        "brand": SAFE_FIELD_VALUES["http_brand_grease"],
    }


def _diagnostic_choices() -> dict[str, list[Any]]:
    return {
        "viewport": EXPERIMENTAL_FIELD_VALUES["browser_viewport"],
        "dpr": EXPERIMENTAL_FIELD_VALUES["interaction.device_pixel_ratio"],
        "touch": EXPERIMENTAL_FIELD_VALUES["interaction.touch"],
        "transportPlatform": EXPERIMENTAL_FIELD_VALUES["transport.platform"],
        "transportProfile": EXPERIMENTAL_FIELD_VALUES["transport.profile"],
        "gpu": EXPERIMENTAL_FIELD_VALUES["graphics_gpu"],
        "fonts": EXPERIMENTAL_FIELD_VALUES["font_list"],
        "environment": EXPERIMENTAL_FIELD_VALUES["environment_permission"],
    }


def possible_counts() -> dict[str, int]:
    core = 1
    for values in _safe_core_choices().values():
        core *= len(values)
    safe = core * len(_platform_combinations("safe"))
    other_diagnostic = 1
    for values in _diagnostic_choices().values():
        other_diagnostic *= len(values)
    diagnostic = other_diagnostic * len(_platform_combinations("diagnostic"))
    full = core * len(_platform_combinations("full")) * other_diagnostic
    return {"safe": safe, "diagnostic": diagnostic, "full": full}


def _platform_combinations(tier: str) -> list[tuple[dict[str, Any], str]]:
    if tier == "safe":
        return [
            (copy.deepcopy(PLATFORM_STATES[0]), version)
            for version in SAFE_FIELD_VALUES["http_high_entropy.platformVersion"]
        ]
    if tier == "diagnostic":
        return [
            (
                copy.deepcopy(state),
                BASELINE_PLATFORM_VERSION if state["main_platform"] == "windows" else "",
            )
            for state in PLATFORM_STATES
        ]
    if tier == "full":
        choices: list[tuple[dict[str, Any], str]] = []
        for state in PLATFORM_STATES:
            if state["main_platform"] == "windows":
                choices.extend(
                    (copy.deepcopy(state), version)
                    for version in SAFE_FIELD_VALUES["http_high_entropy.platformVersion"]
                )
            else:
                choices.append((copy.deepcopy(state), ""))
        return choices
    raise ValueError(f"unsupported tier: {tier!r}")


def _choose_safe_core(rng: random.Random) -> dict[str, Any]:
    choices = _safe_core_choices()
    return {
        "hardwareConcurrency": rng.choice(choices["hardwareConcurrency"]),
        "deviceMemory": rng.choice(choices["deviceMemory"]),
        "architectureBitness": copy.deepcopy(rng.choice(choices["architectureBitness"])),
        "buildVersion": rng.choice(choices["buildVersion"]),
        "connection": copy.deepcopy(rng.choice(choices["connection"])),
        "brand": rng.choice(choices["brand"]),
    }


def _choose_diagnostic(rng: random.Random) -> dict[str, Any]:
    choices = _diagnostic_choices()
    return {
        "viewport": list(rng.choice(choices["viewport"])),
        "dpr": rng.choice(choices["dpr"]),
        "touch": rng.choice(choices["touch"]),
        "transportPlatform": rng.choice(choices["transportPlatform"]),
        "transportProfile": rng.choice(choices["transportProfile"]),
        "gpu": rng.choice(choices["gpu"]),
        "fonts": rng.choice(choices["fonts"]),
        "environment": rng.choice(choices["environment"]),
    }


def sample_selection(tier: str, rng: random.Random) -> dict[str, Any]:
    if tier not in {"safe", "diagnostic", "full"}:
        raise ValueError(f"unsupported tier: {tier!r}")
    safe_core = _choose_safe_core(rng) if tier in {"safe", "full"} else None
    platform_state, platform_version = copy.deepcopy(rng.choice(_platform_combinations(tier)))
    diagnostic = _choose_diagnostic(rng) if tier in {"diagnostic", "full"} else None
    return {
        "tier": tier,
        "safe_core": safe_core,
        "platform_state": platform_state,
        "platform_version": platform_version,
        "diagnostic": diagnostic,
    }


def selection_to_operations(selection: dict[str, Any]) -> list[dict[str, Any]]:
    operations: list[dict[str, Any]] = []
    safe_core = selection.get("safe_core")
    if safe_core:
        operations.append({
            "kind": "navigator",
            "target": {"field": "hardwareConcurrency", "value": safe_core["hardwareConcurrency"]},
        })
        operations.append({
            "kind": "navigator",
            "target": {"field": "deviceMemory", "value": safe_core["deviceMemory"]},
        })
        arch = safe_core["architectureBitness"]
        if arch["architecture"] != "x86":
            operations.append({
                "kind": "client_hint",
                "target": {"field": "architecture", "value": arch["architecture"]},
            })
        if arch["bitness"] != "64":
            operations.append({
                "kind": "client_hint",
                "target": {"field": "bitness", "value": arch["bitness"]},
            })
        if selection["platform_version"] and selection["platform_version"] != BASELINE_PLATFORM_VERSION:
            operations.append({
                "kind": "client_hint",
                "target": {"field": "platformVersion", "value": selection["platform_version"]},
            })
        if safe_core["buildVersion"] != BASELINE_BUILD_VERSION:
            operations.append({
                "kind": "build_version",
                "target": {"full_version": safe_core["buildVersion"]},
            })
        connection = safe_core["connection"]
        if connection["name"] != BASELINE_CONNECTION:
            operations.append({"kind": "connection", "target": copy.deepcopy(connection["values"])})
        if safe_core["brand"] != BASELINE_BRAND:
            operations.append({"kind": "brand_grease", "target": {}})
    diagnostic = selection.get("diagnostic")
    if diagnostic:
        viewport = diagnostic["viewport"]
        if viewport != [1280, 720]:
            operations.append({
                "kind": "browser_layout",
                "target": {"width": viewport[0], "height": viewport[1]},
            })
        if diagnostic["dpr"] != 1:
            operations.append({
                "kind": "interaction",
                "target": {"field": "device_pixel_ratio", "value": diagnostic["dpr"]},
            })
        if diagnostic["touch"]:
            operations.append({
                "kind": "interaction",
                "target": {"field": "touch", "value": True},
            })
        state_id = selection["platform_state"]["id"]
        if state_id == "windows_worker_linux":
            operations.append({
                "kind": "worker_navigator_extra",
                "target": {"field": "platform", "value": "Linux x86_64"},
            })
        elif state_id == "linux_partial":
            operations.append({"kind": "platform", "target": {"update_user_agent": False}})
        if diagnostic["transportPlatform"] != "linux":
            operations.append({
                "kind": "transport",
                "target": {"platform": diagnostic["transportPlatform"]},
            })
        if diagnostic["transportProfile"] != "chrome_149":
            operations.append({
                "kind": "transport",
                "target": {"profile": diagnostic["transportProfile"]},
            })
        if diagnostic["gpu"] != "baseline":
            operations.append({"kind": "graphics", "target": {"gpu_model": pfv.GPU_MODEL_NEW}})
        if diagnostic["fonts"] != "baseline":
            operations.append({"kind": "fonts", "target": {"remove_font_count": 1}})
        if diagnostic["environment"] != "denied":
            operations.append({
                "kind": "environment",
                "target": {"permission": pfv.ENVIRONMENT_PERMISSION_NEW},
            })
    return operations


def create_profile(
    tier: str,
    seed: int | None = None,
    baseline_dir: str | Path | None = None,
    profile_filename: str = pfv.PROFILE_FILENAME,
    expected_reference: str | None = pfv.EXPECTED_REFERENCE,
) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
    if seed is None:
        seed = secrets.randbits(63)
    rng = random.Random(seed)
    baseline = pfv.load_baseline(
        baseline_dir or pfv.DEFAULT_BASELINE, profile_filename, expected_reference
    )
    selection = sample_selection(tier, rng)
    operations = selection_to_operations(selection)
    profile, answers = pfv.copy_baseline(baseline)
    changes: list[dict[str, Any]] = []
    for operation in operations:
        changes.extend(
            pfv.apply_operation(
                profile, answers, operation["kind"], operation["target"], baseline["profile_filename"]
            )
        )
    for answer in answers.values():
        if answer.get("reference") != baseline["reference"]:
            raise RuntimeError("randomizer changed the answer reference")
    result = {
        "schema": 1,
        "tier": tier,
        "seed": seed,
        "possible_profiles": possible_counts()[tier],
        "baseline_reference": baseline["reference"],
        "baseline_hashes": baseline["hashes"],
        "cfsolve_source_commit": pfv.CFSOLVE_SOURCE_COMMIT,
        "selection": selection,
        "operations": operations,
        "changes": changes,
        "includes_diagnostic_fields": tier in {"diagnostic", "full"},
    }
    return result, profile, answers


def spec(tier: str | None = None) -> dict[str, Any]:
    counts = possible_counts()
    result: dict[str, Any] = {
        "schema": 1,
        "build": {
            "cfsolve_source_commit": pfv.CFSOLVE_SOURCE_COMMIT,
            "baseline_reference": pfv.EXPECTED_REFERENCE,
        },
        "counts": counts,
        "safe_field_values": SAFE_FIELD_VALUES,
        "diagnostic_field_values": EXPERIMENTAL_FIELD_VALUES,
        "platform_states": PLATFORM_STATES,
        "forbidden_targets": list(FORBIDDEN_TARGETS),
        "empirical_success_evidence": copy.deepcopy(EMPIRICAL_SUCCESS_EVIDENCE),
        "notes": [
            "safe = fully synchronized fields only",
            "diagnostic = experimental fields only; safe fields fixed at baseline",
            "full = safe + experimental with platform compatibility constraints",
        ],
    }
    if tier is not None:
        result["selected_tier"] = tier
        result["possible_profiles"] = counts[tier]
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    spec_cmd = sub.add_parser("spec", help="print field lists and combination counts")
    spec_cmd.add_argument("--tier", choices=("safe", "diagnostic", "full"), default=None)
    gen_cmd = sub.add_parser("generate", help="write one randomized profile")
    gen_cmd.add_argument("--tier", choices=("safe", "diagnostic", "full"), default="full")
    gen_cmd.add_argument("--seed", type=int, default=None)
    gen_cmd.add_argument("--out", required=True)
    gen_cmd.add_argument("--baseline", default=str(pfv.DEFAULT_BASELINE))
    gen_cmd.add_argument("--profile-filename", default=pfv.PROFILE_FILENAME)
    args = parser.parse_args()
    if args.command == "spec":
        print(json.dumps(spec(args.tier), ensure_ascii=False, indent=2))
        return 0
    try:
        out_dir = Path(args.out).resolve()
        if out_dir.exists() and any(out_dir.iterdir()):
            raise RuntimeError(f"output directory is not empty: {out_dir}")
        result, profile, answers = create_profile(
            args.tier, args.seed, args.baseline, args.profile_filename
        )
        out_dir.mkdir(parents=True, exist_ok=True)
        pfv.write_profile_dir(out_dir, profile, answers, args.profile_filename)
        (out_dir / "randomizer-manifest.json").write_text(
            json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        print(json.dumps({
            "out": str(out_dir),
            "tier": args.tier,
            "seed": result["seed"],
            "possible_profiles": result["possible_profiles"],
            "operations": len(result["operations"]),
            "includes_diagnostic_fields": result["includes_diagnostic_fields"],
        }, ensure_ascii=False, indent=2))
    except (pfv.VariantError, RuntimeError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
