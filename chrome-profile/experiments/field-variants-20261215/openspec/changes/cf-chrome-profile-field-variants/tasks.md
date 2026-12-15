# Tasks

## 1. Experiment foundation

- [x] 1.1 Map the current profile and both answers files into identity bundles (HTTP identity, worker navigator facts, locale/Intl, replayed device answers), including structural discovery of the high-entropy UA answer; verify the mapping JSON finds the required objects in the current reference build and reports the exact probe/field paths.
- [x] 1.2 Implement a temporary variant generator that copies the baseline profile and answers, enforces the reference digest, applies synchronized bundle mutations, and never writes to the canonical profile; verify generated variants in temporary directories and reference-mismatch/partial-mutation rejection tests.
- [x] 1.3 Implement a sequential experiment runner with control-first behavior, fresh Docker/cookie state per trial, fixed direct egress, stage screening (nopecha + exitlag, one trial each) and confirmation (four sites, two trials each), plus sanitized result recording; verify it by recording the baseline control results and parsing pass/failure/timeout outcomes.

## 2. HTTP identity and worker navigator experiments

- [x] 2.1 Build synchronized HTTP identity variants for multiple target Chrome versions across `transport.headers` UA/client hints, `answers.navigator.userAgent`, and the recorded high-entropy UA answer; verify the mutation manifest lists all dependent paths and changes no unselected fields.
- [x] 2.2 Run the baseline control and HTTP identity variants through screening and confirmation; verify every trial result is recorded with stage, duration, outcome, failure detail, and the safe/unstable/failed classification.
- [x] 2.3 Build worker navigator fact variants (at minimum `hardwareConcurrency` and `deviceMemory`, synchronized between `second.facts.navigator` and `answers.navigator`) and run them through screening/confirmation; verify the experiments record both passes and failures and identify their dependency paths.
- [x] 2.4 Add the HTTP identity and worker navigator results to the public field-safety matrix and a reproducible experiment report; verify the report matches the machine-readable results.

## 3. Locale/Intl and replayed device answers

- [x] 3.1 Map and test locale/Intl variants synchronized across `answers.navigator.languages` and the recorded Intl probe fields, while recording the host-timezone limitation; verify the mapping rejects missing Intl structure and records whether the variant passed screening/confirmation.
- [x] 3.2 Map and implement targeted representative variants for the replayed graphics, fonts, and environment-audit answers; verify the generator discovers the answer structures and fails closed when reference/shape assumptions do not hold.
- [x] 3.3 Run screening/confirmation for the locale/Intl and replayed-device variants; verify every variant has stage results and a build-specific safe/unstable/failed/deferred classification.
- [x] 3.4 Run one selected combination of the single-factor passes (`deviceMemory=8` plus the graphics/fonts/environment diagnostic changes) and record its screening/confirmation classification and limitations.
- [x] 3.5 Add the locale/Intl, replayed-device, and combination results and limitations to the field-safety matrix/report; verify the documented commands reproduce the recorded experiment setup.

## 4. Verification and wrap-up

- [x] 4.1 Add automated tests for variant generation and runner edge cases (missing reference, missing answer structure, partial identity mutation, timeout/failure parsing) and verify the tests pass.
- [x] 4.2 Verify the canonical Chrome profile/answers and cfsolve source commit are unchanged, result files contain no cookies/tokens, and `openspec validate cf-chrome-profile-field-variants` passes.
- [x] 4.3 Review the final field-safety matrix and experiment limitations, and verify the canonical profile/runner docs give a clear handoff for a future runtime temporary-profile generator.
