# Design

## Context

See `proposal.md` for motivation and `specs/cfsolve-profile-variants/spec.md` for requirements.

The current baseline is one captured Chrome profile at `cf/runtime/cfsolve-chrome/current/`:

- `chrome-149-linux.json`: engine `chromium`, transport profile `chrome_149`, transport platform `linux`, HTTP headers captured from a local Chrome 158 Windows session;
- `answers/answers.json` and `answers/challenge-page-answers.json`: reference build `f60d35ea941bf6cb`;
- solver code at cfsolve commit `044267b64ebf52c35fd0e8d1779e701b4d8a45cc`.

The source shows that identity data is split. The solver overwrites worker `navigator.userAgent` with the HTTP `User-Agent` header and overlays `second.facts.navigator` onto the stored navigator capabilities. Most other device checks are replayed from the stored answers (`HighEntropyUserAgent`, `Environment`, `Graphics`, `FontEnumeration`, `Intl`, `Audio`, and others). In the current reference build:

- the recorded high-entropy user-agent data is inside `answers.probes["12"]`, below a hash-named field object with `brands`, `fullVersionList`, `platformVersion`, and architecture fields;
- `answers.navigator` contains `platform`, `languages`, `hardwareConcurrency`, `deviceMemory`, and `userAgent`;
- `answers.probes["14"]` carries Intl/locale values;
- `answers.probes["37"]` carries graphics/WebGL values;
- `answers.probes["27"]` carries font-enumeration values;
- `answers.probes["2"]` carries the large environment audit.

These index/field mappings are tied to the reference build and cannot be assumed stable after an upstream update.

## Goals / Non-Goals

**Goals:**

- Establish empirical, repeatable dependency bundles for HTTP identity, worker navigator facts, locale/Intl, and replay-only device answer groups.
- Produce a machine-readable and human-readable field safety matrix for the current cfsolve build.
- Keep all experiment variants isolated from canonical profile assets.
- Reuse the existing request-based cfsolve binary and profile/answers format without modifying cfsolve source.

**Non-Goals:**

- Shipping the runtime temporary-profile generator for production solves.
- Mutating transport/TLS profiles or browser engines in the first pass; these are separate identity layers and may be tested after the field groups.
- Changing proxy behavior, using proxies during field experiments, or binding profile geography to proxy geography.
- Writing a new deobfuscation or challenge solver.
- Claiming long-term safety independent of the cfsolve build.

## Decisions

### D1. Keep the experiment outside cfsolve and mutate copies only

The generator and runner will be local diagnostics around the existing Dockerized cfsolve binary. For every variant, it copies the baseline profile and answer files into a temporary directory, applies mutations there, starts a fresh container, and discards the temporary material after recording results. The canonical profile, answer files, and cfsolve binary never change.

Alternatives rejected: patching cfsolve internals for profile rotation (upstream merge burden, violates the agreed first phase) and editing the tracked canonical profile (poor auditability and rollback).

### D2. Model variants as identity bundles, not isolated fields

Mutations are grouped by semantic identity and required dependent fields:

1. **HTTP identity / high-entropy UA**: user-agent, client-hint headers in `transport.headers`, `answers.navigator.userAgent`, and the recorded high-entropy user-agent answer object. A change to just one representation is a diagnostic, not a safe variant.
2. **Worker navigator facts**: `second.facts.navigator` overrides plus the corresponding `answers.navigator` fields.
3. **Locale / Intl**: `answers.navigator.languages` and the recorded Intl-related answer values. The date probe uses the host/system time zone, which is not a profile field; this limitation is recorded rather than silently implied to vary.
4. **Replayed device/answer groups**: graphics, fonts, environment audit, and similar values. These require structural discovery of the stored answer fields and careful dependency edits.

The first pass would test each bundle with one controlled change at a time. After fields within a bundle are proven, combinations can be added.

### D3. Discover mutable answer structures by shape and fail closed

The answers schema uses reference-build field names and hash-generated names. For the high-entropy UA object, shape recognition is preferred over hardcoding the hash-named field. For groups without a reliable shape marker, the experiment mapping is explicitly versioned to the current reference build. If the current reference digest, expected probe structure, or expected field count no longer matches, variant generation fails before starting a trial.

Recorded answer values can also contain reference tokens rather than literal localized strings; locale target generation therefore preserves those tokens and validates their expected baseline form. Replayed-answer variants whose derived hashes or measurements cannot be recomputed are marked `diagnostic` in the result schema.

### D4. Control-first, sequential experiment runner

- Every group begins with a baseline control run on the screening sites; a failing control aborts that group rather than hiding background CF drift.
- Variants run sequentially with `cfsolve` in a fresh Docker container, fresh cookies, direct internet, and no proxy. This isolates the mutation from IP, concurrency, and cookie carryover.
- Screening uses `nopecha.com/demo/cloudflare` and `www.exitlag.com/`, one trial each. Variants that pass both are confirmed on nopecha, exitlag, esports.gg/guides/, and rustclash.com with two trials per site.
- The existing benchmark result parser is adapted to record exit code, challenge recognition, cleared-page/clearance state, duration, final page bytes, and a short sanitized failure stage/tail. Raw logs containing solver output stay in private runtime directories; public result files never contain cookies or tokens.
- Each trial has a hard timeout (initially 120 seconds) and no hidden retry. A timed-out container is killed and recorded.

### D5. Build-specific result classification

Each variant gets an explicit classification:

- `safe`: passed both screening trials and all confirmation trials;
- `unstable`: mixed outcomes or a screening pass followed by confirmation failure;
- `failed`: failed screening, generation validation, or transport;
- `deferred`: not yet tested in this phase.

Diagnostic variants retain their trial outcome but are not counted as fully synchronized safe fields. Every result records the cfsolve source commit, embedded reference digest, baseline profile/answers hashes, Docker image digest, exact mutation paths and old/new values, and the screening/confirmation matrices. The matrix is explicitly marked as tied to that build.

### D6. Structural answer mappings are recorded separately from the runner

The reusable generator mapping (field-group name, profile paths, answer structures, target-value generator) is kept separate from the runner so later runtime-profile generation can reuse it without the experiment harness. This change produces the mapping and evidence; a later change decides whether and how to deploy it in a production solve flow.

### D7. Test one selected combination after single-factor passes

After the single-factor matrix, this change runs one selected combination of fields that passed their single-factor confirmation: `deviceMemory=8` plus the three diagnostic replay changes. Failed fields (Chrome version and locale) and the unstable `hardwareConcurrency` variant are excluded. The combination keeps the `diagnostic` label because it includes replay changes with unresolved derived dependencies.

## Risks / Trade-offs

- **[Test-passing variants may still be internally inconsistent]** → Synchronize known dependent fields, prefer realistic target values, and record exact mutation bundles; reject partial bundles from safe classification.
- **[Results tied to current CF/cfsolve build]** → Store commit/reference hashes and treat all results as stale after a reference change; re-run before reuse.
- **[Recorded-answer editing can corrupt semantics]** → Discover structure, validate reference and field shapes first, fail closed, and compare baseline control before each group.
- **[Small sample sizes]** → Screening is only two sites/one trial each; confident classification requires the full confirmation matrix; failures are recorded with stage evidence rather than guessed causes.
- **[Host timezone and transport/TLS remain fixed]** → Document them as fixed variables in this experiment and keep transport/TLS and geographical coherence for a separate experiment.
- **[Simulated identity diversity is not the same as capture from another machine]** → Report which layers remain shared across variants and avoid claiming full device independence.

## Migration Plan

1. Add the experiment harness and mapping module under the diagnostics area.
2. Start a private experiment run directory under `cf/runtime/` and record trial outputs there.
3. Add tested results to a public (sanitized) field-safety document.
4. If a group is later promoted to runtime use, a follow-up change will wire it into the solve wrapper; nothing is promoted by this experiment.
5. Rollback is removal of experiment artifacts; no canonical profile or cfsolve source change is involved.

## Open Questions

- The exact number and target values of UA versions and device values will be expanded after the first pass; this does not change the bundle model or trial protocol.
