# Chrome profile for request-based cfsolve

This directory is a fork-local asset, not part of upstream `chris124567/cfsolve`.
It stores the Chrome profile / recorded answers used for the request-based
solver (no browser at solve time).

## Use

From a built cfsolve checkout:

```sh
./target/release/challenge \
  --page https://nopecha.com/demo/cloudflare /tmp/solve \
  --solve --fingerprint chrome-profile/current/chrome-149-linux.json
```

## Files

- `current/chrome-149-linux.json` — ready-to-solve profile (engine `chromium`,
  transport `chrome_149` / `linux`).
- `current/answers/answers.json` and
  `current/answers/challenge-page-answers.json` — current reference-build probe
  answers (reference `f60d35ea941bf6cb`).
- `base/chrome-149-linux.json` (+ old answers) — capture-time base profile only.
  Its answers are for an older reference build; use it with `capture-proxy`, not
  for direct solving.
- `reference.json` — provenance and limitations.
- `CAPTURE.md` — detailed capture/rebuild workflow copied from the author's local
  workspace.

## Provenance

- Captured 2026-12-15 with a local, headed Chrome 158.0.8127.108 (Windows),
  `navigator.webdriver=false`.
- The challenge was solved automatically once by that browser; no manual click
  was used. A capture-proxy recorded the session.
- `fill_profile` and `build_profile` (cfsolve source commit
  `044267b64ebf52c35fd0e8d1779e701b4d8a45cc`) generated the current profile and
  answers.
- Validated request-based with cfsolve on:
  `https://nopecha.com/demo/cloudflare` (39 probes) and
  `https://www.exitlag.com/` (38 probes); both ended in HTTP 200 pages.

## Important limitations

- The network transport is Chrome 149/Linux (`wreq-util 0.2.0` maximum), while
  the capture browser was Chrome 158 Windows. The target accepted this
  combination, but it is not a byte-for-byte Chrome 158 network fingerprint.
- Static engine/facts/layout fields still come from the base profile; captures
  refreshed the measurable sections and answers.
- Answers depend on cfsolve's embedded **reference build**. If upstream later
  changes cfsolve and its reference build, the current answers will be rejected
  until the profile is recaptured. This directory is preserved by the mirror
  workflow, but it is not automatically regenerated.
- CSSOM measurement was not needed for this validated build.
- No cookies, raw capture sessions, or solve logs are included.

## Auto-mirror protection

`UPSTREAM_SYNC.md` documents the auto-mirror policy. `.github/workflows/upstream-sync.yml`
preserves this directory (along with `.github/workflows/` and `UPSTREAM_SYNC.md`)
across upstream merges, so an upstream update cannot overwrite these files.

## Concurrent benchmark (2026-12-15)

The same profile was also tested with 4 sites × 3 trials at concurrency 4:

- 12 / 12 exits succeeded; every run solved a challenge and returned a clearance.
- End-to-end wall time per solve (including container startup): mean 12.253s,
  median 12.110s, min 10.594s, max 13.938s.
- Sites: nopecha.com/demo/cloudflare, www.exitlag.com, esports.gg/guides/,
  rustclash.com.
- The reusable script is `benchmarks/cfsolve_bench.py`; the compact results are
  `benchmarks/20261215-summary.json`.
