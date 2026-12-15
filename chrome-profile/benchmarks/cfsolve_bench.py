#!/usr/bin/env python3
"""Concurrent cfsolve handshake/solve benchmark (request-based, Chrome profile).

Every trial runs in its own Docker container with a fresh cookie jar and a unique
output directory. Raw logs are private (they can contain cf_clearance/token);
only redacted summary data is printed and written to summary.json.
"""
from __future__ import annotations

import argparse
import concurrent.futures
import json
import os
import re
import shutil
import statistics
import subprocess
import sys
import threading
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_PROFILE = Path(__file__).resolve().parents[1] / "current"
SITES = {
    "nopecha": "https://nopecha.com/demo/cloudflare",
    "exitlag": "https://www.exitlag.com/",
    "esports": "https://esports.gg/guides/",
    "rustclash": "https://rustclash.com/",
}
PRINT_LOCK = threading.Lock()


def redact(text: str) -> str:
    text = re.sub(r"cf_clearance=\S+", "cf_clearance=<redacted>", text)
    text = re.sub(r"(?i)\btoken\s+\S+", "token <redacted>", text)
    text = re.sub(r"(?i)\btoken\s*[:=]\s*\S+", "token=<redacted>", text)
    return text


def parse_result(stdout: str, stderr: str, returncode: int, duration: float, barrier: bool) -> dict:
    combined = stdout + "\n" + stderr
    clearance = bool(re.search(r"(?m)^cf_clearance=\S+", stdout))
    token = bool(re.search(r"(?m)^\S+\.\S+", stdout.strip())) and not clearance
    cleared = "Cleared the challenge:" in combined
    challenge_seen = "with a challenge page" in combined or "challenge page" in combined
    widget_seen = "renders widget" in combined or "Turnstile" in combined
    bytes_match = re.findall(r"with the page \((\d+) bytes\)", combined)
    final_bytes = int(bytes_match[-1]) if bytes_match else None
    outcome = "success" if returncode == 0 and (clearance or token or cleared) else (
        "success" if returncode == 0 and not challenge_seen else "failure"
    )
    if returncode != 0:
        outcome = "failure"
    # Keep only a short, redacted tail for failures; do not include cookie values.
    tail = ""
    if outcome != "success":
        lines = [line.strip() for line in combined.splitlines() if line.strip()]
        tail = redact("\n".join(lines[-8:]))
    return {
        "outcome": outcome,
        "returncode": returncode,
        "duration_seconds": round(duration, 3),
        "clearance_present": clearance,
        "token_present": token,
        "cleared_message": cleared,
        "challenge_seen": challenge_seen,
        "widget_seen": widget_seen,
        "final_page_bytes": final_bytes,
        "error_tail": tail,
    }


def run_trial(image: str, work_root: Path, profile_dir: Path, site_name: str, url: str, trial: int, timeout: float, stamp: str) -> dict:
    run_id = f"{site_name}-t{trial}-{stamp}"
    container = f"cfsolve-bench-{run_id}"
    host_out = work_root / "runs" / run_id
    log_path = work_root / "logs" / (run_id + ".raw.txt")
    docker_cmd = [
        "docker", "run", "--rm", "--name", container,
        "-v", f"{work_root}:/work", image,
        "/src/target/release/challenge",
        "--page", url, f"/work/runs/{run_id}", "--solve",
        "--fingerprint", "/work/profile/chrome-149-linux.json",
    ]
    started = time.monotonic()
    stdout = ""
    stderr = ""
    returncode = None
    timeout_hit = False
    try:
        proc = subprocess.run(
            docker_cmd, capture_output=True, text=True, encoding="utf-8", errors="replace",
            timeout=timeout,
        )
        stdout = proc.stdout or ""
        stderr = proc.stderr or ""
        returncode = proc.returncode
    except subprocess.TimeoutExpired as exc:
        timeout_hit = True
        stdout = exc.stdout.decode("utf-8", "replace") if isinstance(exc.stdout, bytes) else (exc.stdout or "")
        stderr = exc.stderr.decode("utf-8", "replace") if isinstance(exc.stderr, bytes) else (exc.stderr or "")
        subprocess.run(["docker", "rm", "-f", container], capture_output=True, text=True)
    finally:
        elapsed = time.monotonic() - started
        if timeout_hit:
            subprocess.run(["docker", "rm", "-f", container], capture_output=True, text=True)
    log_path.parent.mkdir(parents=True, exist_ok=True)
    log_path.write_text(redact(stdout + "\n--- stderr ---\n" + stderr), encoding="utf-8")
    result = parse_result(stdout, stderr, returncode if not timeout_hit else -9, elapsed, timeout_hit)
    if timeout_hit:
        result["outcome"] = "timeout"
        result["returncode"] = -9
    result.update({
        "site": site_name,
        "url": url,
        "trial": trial,
        "container": container,
        "log": str(log_path),
    })
    return result


def summarize(results: list[dict]) -> dict:
    by_site = {}
    for name, url in SITES.items():
        rows = [r for r in results if r["site"] == name]
        if not rows:
            continue
        durations = [r["duration_seconds"] for r in rows]
        successes = sum(r["outcome"] == "success" for r in rows)
        by_site[name] = {
            "attempts": len(rows),
            "successes": successes,
            "success_rate": round(successes / len(rows), 3),
            "challenge_seen": sum(r["challenge_seen"] for r in rows),
            "clearance_present": sum(r["clearance_present"] for r in rows),
            "duration_seconds": {
                "min": round(min(durations), 3),
                "median": round(statistics.median(durations), 3),
                "mean": round(statistics.mean(durations), 3),
                "max": round(max(durations), 3),
            },
        }
    overall_success = sum(r["outcome"] == "success" for r in results)
    return {
        "attempts": len(results),
        "successes": overall_success,
        "success_rate": round(overall_success / len(results), 3) if results else None,
        "by_site": by_site,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--trials", type=int, default=3)
    parser.add_argument("--concurrency", type=int, default=4)
    parser.add_argument("--timeout", type=float, default=120.0)
    parser.add_argument("--sites", default=",".join(SITES))
    parser.add_argument("--profile-dir", default=str(DEFAULT_PROFILE))
    parser.add_argument("--image", default=os.environ.get("CFSOLVE_IMAGE", "cfsolve-latest"))
    parser.add_argument("--out-dir", default=None)
    args = parser.parse_args()

    profile_dir = Path(args.profile_dir).resolve()
    if not (profile_dir / "chrome-149-linux.json").exists():
        print(f"profile missing: {profile_dir}", file=sys.stderr)
        return 2
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    work_root = Path(args.out_dir).resolve() if args.out_dir else Path(os.environ.get("TEMP", ".")) / f"cfsolve-bench-{stamp}"
    if work_root.exists():
        shutil.rmtree(work_root)
    shutil.copytree(profile_dir, work_root / "profile")
    (work_root / "runs").mkdir()
    (work_root / "logs").mkdir()
    print(f"work_root={work_root} profile={profile_dir} trials={args.trials} concurrency={args.concurrency} timeout={args.timeout}s", flush=True)

    selected = [s.strip() for s in args.sites.split(",") if s.strip()]
    unknown = [s for s in selected if s not in SITES]
    if unknown:
        print(f"unknown sites: {unknown}", file=sys.stderr)
        return 2
    tasks = []
    for trial in range(args.trials):
        for name in selected:
            tasks.append((name, SITES[name], trial))
    results = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=args.concurrency) as pool:
        futures = {
            pool.submit(run_trial, args.image, work_root, work_root / "profile", name, url, trial, args.timeout, stamp): (name, trial)
            for name, url, trial in tasks
        }
        for future in concurrent.futures.as_completed(futures):
            name, trial = futures[future]
            try:
                result = future.result()
            except Exception as exc:
                result = {"site": name, "trial": trial, "outcome": "error", "error": repr(exc)}
            results.append(result)
            with PRINT_LOCK:
                print(
                    f"done site={result.get('site')} trial={result.get('trial')} outcome={result.get('outcome')} "
                    f"duration={result.get('duration_seconds')}s returncode={result.get('returncode')} "
                    f"challenge_seen={result.get('challenge_seen')} clearance={result.get('clearance_present')}",
                    flush=True,
                )
    results.sort(key=lambda r: (r["site"], r["trial"]))
    summary = summarize(results)
    (work_root / "summary.json").write_text(json.dumps({"summary": summary, "results": results}, ensure_ascii=False, indent=2), encoding="utf-8")
    print("SUMMARY", json.dumps(summary, ensure_ascii=False), flush=True)
    for row in results:
        print(
            f"RESULT site={row['site']} trial={row['trial']} outcome={row['outcome']} "
            f"duration={row['duration_seconds']}s challenge={row['challenge_seen']} "
            f"clearance={row['clearance_present']} final_bytes={row.get('final_page_bytes')}",
            flush=True,
        )
    print(f"summary_file={work_root / 'summary.json'}", flush=True)
    return 0 if summary["successes"] == len(results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
