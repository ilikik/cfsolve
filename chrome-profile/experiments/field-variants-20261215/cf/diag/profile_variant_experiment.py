#!/usr/bin/env python3
"""Run the controlled Chrome profile field-variant experiment.

The runner is intentionally sequential and direct (no proxy): each trial gets a
fresh cfsolve Docker container and a fresh output directory. It starts a group
with an unmodified baseline control, screens each variant on nopecha/exitlag,
and only confirms screening passers on the four-site matrix.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import subprocess
import sys
import tempfile
import time
import uuid
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import profile_field_variants as pfv  # noqa: E402

DEFAULT_IMAGE = "cfsolve-latest"
SITES = {
    "nopecha": "https://nopecha.com/demo/cloudflare",
    "exitlag": "https://www.exitlag.com/",
    "esports": "https://esports.gg/guides/",
    "rustclash": "https://rustclash.com/",
}
SCREENING_SITES = ("nopecha", "exitlag")
CONFIRMATION_SITES = ("nopecha", "exitlag", "esports", "rustclash")
CONFIRMATION_TRIALS = 2


def redact(text: str) -> str:
    text = re.sub(r"cf_clearance=\S+", "cf_clearance=<redacted>", text)
    text = re.sub(r"(?i)\btoken\s+[^\s]+", "token <redacted>", text)
    text = re.sub(
        r"(__cf_chl_(?:tk|rt_tk|f_tk)|__cf_bm)=([^&\s]+)",
        r"\1=<redacted>",
        text,
    )
    return text


def parse_solver_output(stdout: str, stderr: str, returncode: int, duration: float, timed_out: bool = False) -> dict:
    combined = (stdout or "") + "\n" + (stderr or "")
    clearance = bool(re.search(r"(?m)^cf_clearance=\S+", stdout or ""))
    cleared = "Cleared the challenge:" in combined
    challenge_seen = "with a challenge page" in combined or "renders widget" in combined
    bytes_matches = re.findall(r"with the page \((\d+) bytes\)", combined)
    final_bytes = int(bytes_matches[-1]) if bytes_matches else None
    if timed_out:
        outcome = "timeout"
        success = False
    else:
        success = returncode == 0 and (clearance or cleared)
        outcome = "success" if success else "failure"

    markers = (
        ("challenge_fetch", "answered HTTP"),
        ("orchestrator", "running its orchestrator"),
        ("widget", "Fetched "),
        ("first_payload", "Built a "),
        ("probes", "Recovered "),
        ("second_response", "Second response:"),
        ("third_response", "Third response:"),
        ("cleared", "Cleared the challenge:"),
    )
    last_stage = None
    for label, needle in markers:
        if needle in combined:
            last_stage = label
    if timed_out:
        failure_stage = "timeout"
    elif success:
        failure_stage = None
    elif returncode != 0:
        failure_stage = f"{last_stage or 'start'}_failed"
    else:
        failure_stage = "missing_clearance"

    tail = ""
    if not success:
        lines = [line.strip() for line in combined.splitlines() if line.strip()]
        tail = redact("\n".join(lines[-10:]))
    return {
        "outcome": outcome,
        "success": success,
        "returncode": returncode,
        "duration_seconds": round(duration, 3),
        "clearance_present": clearance,
        "cleared_message": cleared,
        "challenge_seen": challenge_seen,
        "final_page_bytes": final_bytes,
        "failure_stage": failure_stage,
        "failure_tail": tail,
    }


def classify_variant(
    screening: list[dict], confirmation: list[dict], confirmation_trials: int = CONFIRMATION_TRIALS
) -> str:
    if len(screening) < len(SCREENING_SITES):
        return "incomplete"
    if not all(row.get("success") for row in screening):
        return "failed"
    if not confirmation:
        return "incomplete"
    if any(not row.get("success") for row in confirmation):
        return "unstable"
    if len(confirmation) < len(CONFIRMATION_SITES) * confirmation_trials:
        return "unstable"
    return "safe"


def run_trial(
    image: str,
    work_root: Path,
    variant_id: str,
    profile_rel: str,
    site_name: str,
    stage: str,
    trial: int,
    timeout: float,
) -> dict:
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    slug = re.sub(r"[^a-zA-Z0-9_.-]+", "-", f"cfvar-{variant_id}-{site_name}-{stage}-{trial}")[:48]
    container = f"{slug}-{uuid.uuid4().hex[:8]}"
    output_rel = Path("outputs") / variant_id / stage / f"{site_name}-t{trial}"
    host_output = work_root / output_rel
    if host_output.exists():
        raise RuntimeError(f"trial output already exists: {host_output}")
    # cfsolve creates the final output directory; its parents must exist.
    host_output.parent.mkdir(parents=True, exist_ok=True)
    command = [
        "docker", "run", "--rm", "--name", container,
        "-v", f"{work_root}:/work", image,
        "/src/target/release/challenge",
        "--page", SITES[site_name], f"/work/{output_rel.as_posix()}",
        "--solve", "--fingerprint", f"/work/{profile_rel}",
    ]
    started = time.monotonic()
    stdout = ""
    stderr = ""
    returncode: int | None = None
    timed_out = False
    try:
        proc = subprocess.run(
            command, capture_output=True, text=True, encoding="utf-8", errors="replace",
            timeout=timeout,
        )
        stdout, stderr = proc.stdout or "", proc.stderr or ""
        returncode = proc.returncode
    except subprocess.TimeoutExpired as exc:
        timed_out = True
        stdout = exc.stdout.decode("utf-8", "replace") if isinstance(exc.stdout, bytes) else (exc.stdout or "")
        stderr = exc.stderr.decode("utf-8", "replace") if isinstance(exc.stderr, bytes) else (exc.stderr or "")
        returncode = -9
        subprocess.run(["docker", "rm", "-f", container], capture_output=True, text=True)
    finally:
        duration = time.monotonic() - started
    result = parse_solver_output(stdout, stderr, returncode if returncode is not None else -9, duration, timed_out)
    result.update({
        "site": site_name,
        "stage": stage,
        "trial": trial,
        "variant_id": variant_id,
        "container": container,
    })
    log_path = work_root / "logs" / f"{slug}-{stamp}.log"
    log_path.parent.mkdir(parents=True, exist_ok=True)
    log_path.write_text(redact(stdout + "\n--- stderr ---\n" + stderr), encoding="utf-8")
    return result


def load_image_id(image: str) -> str:
    proc = subprocess.run(
        ["docker", "image", "inspect", "--format", "{{.Id}}", image],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
    )
    if proc.returncode != 0:
        return ""
    return proc.stdout.strip()


def save_summary(path: Path, summary: dict) -> None:
    summary["updated_at"] = datetime.now().astimezone().isoformat(timespec="seconds")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")


def run_group(args: argparse.Namespace) -> int:
    if args.confirmation_trials < 1:
        print("--confirmation-trials must be at least 1", file=sys.stderr)
        return 2
    baseline = pfv.load_baseline(args.baseline, args.profile_filename)
    descriptors = pfv.variant_plan(args.group)
    if args.variants:
        wanted = set(args.variants)
        descriptors = [item for item in descriptors if item["id"] in wanted]
    if not descriptors:
        print(f"no matching variants in group {args.group!r}", file=sys.stderr)
        return 2

    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    if args.work_root:
        work_root = Path(args.work_root).resolve()
        if work_root.exists() and any(work_root.iterdir()):
            print(f"work root is not empty: {work_root}", file=sys.stderr)
            return 2
        work_root.mkdir(parents=True, exist_ok=True)
    else:
        work_root = Path(tempfile.mkdtemp(prefix="cfsolve-variant-exp-"))
    for name in ("variants", "outputs", "logs"):
        (work_root / name).mkdir(parents=True, exist_ok=True)
    summary_path = Path(args.summary_out).resolve() if args.summary_out else work_root / "summary.json"

    summary = {
        "schema": 1,
        "created_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "group": args.group,
        "protocol": {
            "screening_sites": list(SCREENING_SITES),
            "screening_trials_per_site": 1,
            "confirmation_sites": list(CONFIRMATION_SITES),
            "confirmation_trials_per_site": args.confirmation_trials,
            "selected_variants": list(args.variants) if args.variants else None,
            "timeout_seconds": args.timeout,
            "proxy": None,
            "sequential": True,
            "fresh_container_and_cookies_per_trial": True,
        },
        "cfsolve": {
            "source_commit": pfv.CFSOLVE_SOURCE_COMMIT,
            "image": args.image,
            "image_id": load_image_id(args.image),
        },
        "baseline": {
            "reference": baseline["reference"],
            "directory": baseline["directory"],
            "profile_filename": baseline["profile_filename"],
            "hashes": baseline["hashes"],
        },
        "canonical_unchanged_at_end": None,
        "control": {"id": "control", "profile_rel": None, "screening": [], "passed": False},
        "variants": [],
        "notes": [],
    }

    # The control is an unmodified copy of the baseline.
    control_profile_rel = Path("variants") / "control" / "profile" / baseline["profile_filename"]
    shutil.copytree(Path(baseline["directory"]), work_root / "variants" / "control" / "profile")
    summary["control"]["profile_rel"] = control_profile_rel.as_posix()
    summary["work_root"] = str(work_root)

    # Generate every variant before any network activity.
    for descriptor in descriptors:
        record = {
            "id": descriptor["id"],
            "group": descriptor["group"],
            "kind": descriptor["kind"],
            "target": descriptor["target"],
            "description": descriptor.get("description", ""),
            "diagnostic": bool(descriptor.get("diagnostic", False)),
            "dependency_status": descriptor.get("dependency_status"),
            "profile_rel": None,
            "mutations": [],
            "screening": [],
            "confirmation": [],
            "classification": "failed",
            "generation_error": None,
        }
        try:
            profile, answers, changes = pfv.build_variant(baseline, descriptor)
            profile_dir = work_root / "variants" / descriptor["id"] / "profile"
            pfv.write_profile_dir(profile_dir, profile, answers, baseline["profile_filename"])
            record["profile_rel"] = (Path("variants") / descriptor["id"] / "profile" / baseline["profile_filename"]).as_posix()
            record["mutations"] = changes
            record["classification"] = "deferred"
        except Exception as exc:  # record generation failure, keep other variants running
            record["generation_error"] = f"{type(exc).__name__}: {exc}"
        summary["variants"].append(record)
    save_summary(summary_path, summary)

    baseline_hashes = baseline["hashes"]
    changed = []
    for path in [Path(baseline["profile_path"])] + [
        Path(baseline["directory"]) / rel for rel in baseline["answers"]
    ]:
        if path.is_relative_to(Path(baseline["directory"])):
            rel = path.relative_to(Path(baseline["directory"])).as_posix()
        else:
            rel = None
        import hashlib as _hashlib
        current = _hashlib.sha256(path.read_bytes()).hexdigest()
        if rel == baseline["profile_filename"]:
            expected = baseline_hashes["profile"]
        elif rel:
            expected = baseline_hashes["answers"].get(rel)
        else:
            expected = None
        if expected is not None and current != expected:
            changed.append(rel)
    if changed:
        print(f"baseline files changed unexpectedly: {changed}", file=sys.stderr)
        return 1

    if args.dry_run:
        print(json.dumps({
            "work_root": str(work_root),
            "group": args.group,
            "variants": [v["id"] for v in summary["variants"]],
            "summary": str(summary_path),
        }, ensure_ascii=False, indent=2))
        return 0

    # Control-first: every group starts with the untouched baseline.
    for site in SCREENING_SITES:
        result = run_trial(
            args.image, work_root, "control", control_profile_rel.as_posix(),
            site, "control_screening", 0, args.timeout,
        )
        summary["control"]["screening"].append(result)
        save_summary(summary_path, summary)
        print(
            f"[control] {site} outcome={result['outcome']} duration={result['duration_seconds']}s",
            flush=True,
        )
    control_passed = all(item["success"] for item in summary["control"]["screening"])
    summary["control"]["passed"] = control_passed
    save_summary(summary_path, summary)
    if not control_passed:
        summary["notes"].append("control failed screening; variant trials were not started")
        save_summary(summary_path, summary)
        print("control failed; aborting group", file=sys.stderr)
        return 1

    for record in summary["variants"]:
        if record["generation_error"] or record["classification"] == "failed":
            continue
        # Screening: both sites, one trial each, even if one site fails.
        for site in SCREENING_SITES:
            result = run_trial(
                args.image, work_root, record["id"], record["profile_rel"],
                site, "screening", 0, args.timeout,
            )
            record["screening"].append(result)
            save_summary(summary_path, summary)
            print(
                f"[{record['id']}] screening {site} outcome={result['outcome']} "
                f"duration={result['duration_seconds']}s",
                flush=True,
            )
        screening_passed = all(item["success"] for item in record["screening"])
        if screening_passed:
            stop = False
            for site in CONFIRMATION_SITES:
                for trial in range(args.confirmation_trials):
                    result = run_trial(
                        args.image, work_root, record["id"], record["profile_rel"],
                        site, "confirmation", trial, args.timeout,
                    )
                    record["confirmation"].append(result)
                    save_summary(summary_path, summary)
                    print(
                        f"[{record['id']}] confirmation {site} t{trial} outcome={result['outcome']} "
                        f"duration={result['duration_seconds']}s",
                        flush=True,
                    )
                    if not result["success"]:
                        stop = True
                        break
                if stop:
                    break
            record["classification"] = classify_variant(
                record["screening"], record["confirmation"], args.confirmation_trials
            )
        else:
            record["classification"] = "failed"
        save_summary(summary_path, summary)

    # Verify the canonical baseline did not change.
    import hashlib as _hashlib
    final_hashes = {"profile": _hashlib.sha256(Path(baseline["profile_path"]).read_bytes()).hexdigest(), "answers": {}}
    for rel in baseline["answers"]:
        final_hashes["answers"][rel] = _hashlib.sha256((Path(baseline["directory"]) / rel).read_bytes()).hexdigest()
    unchanged = final_hashes == baseline["hashes"]
    summary["canonical_unchanged_at_end"] = unchanged
    save_summary(summary_path, summary)
    print(f"summary={summary_path}", flush=True)
    if not unchanged:
        print("canonical baseline changed during the experiment", file=sys.stderr)
        return 1
    if not all(record["generation_error"] is None for record in summary["variants"]):
        summary["notes"].append("at least one variant failed generation; see variants[].generation_error")
        save_summary(summary_path, summary)
    return 0


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--group", required=True,
        choices=(
            "http_identity", "http_high_entropy_expansion",
            "http_build_version_expansion", "connection_facts_expansion",
            "http_brand_grease_expansion",
            "http_platform_expansion",
            "transport_expansion",
            "worker_navigator", "worker_navigator_expansion", "worker_navigator_combination",
            "worker_navigator_extra_expansion",
            "safe_fields_combination",
            "mega_combination",
            "locale_intl", "replayed_device_answers", "combination",
            "viewport_layout_expansion", "interaction_display_expansion",
            "experimental_random_stability",
        ),
    )
    parser.add_argument("--baseline", default=str(pfv.DEFAULT_BASELINE))
    parser.add_argument("--profile-filename", default=pfv.PROFILE_FILENAME)
    parser.add_argument("--image", default=DEFAULT_IMAGE)
    parser.add_argument("--timeout", type=float, default=120.0)
    parser.add_argument("--confirmation-trials", type=int, default=CONFIRMATION_TRIALS)
    parser.add_argument("--variants", nargs="+", default=None)
    parser.add_argument("--work-root", default=None)
    parser.add_argument("--summary-out", default=None)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    try:
        return run_group(args)
    except pfv.VariantError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
