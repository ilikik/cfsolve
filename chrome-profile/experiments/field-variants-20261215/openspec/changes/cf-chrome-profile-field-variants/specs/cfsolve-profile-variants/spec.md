# Spec Delta

## Purpose

Controlled, temporary derivation and validation of request-based cfsolve Chrome profile variants, so individual browser identity fields can be tested for safe mutation without altering the canonical profile.

## ADDED Requirements

### Requirement: Temporary variant isolation
The project SHALL generate every experiment variant from copies of the baseline profile and its answer files in an isolated temporary directory. The canonical Chrome profile and answer files MUST remain unmodified by variant generation or execution.

#### Scenario: Generate a variant without touching canonical files
- **WHEN** the experiment creates a variant from the baseline profile
- **THEN** the modified profile and answers exist only in that variant's temporary directory and the canonical profile files remain unchanged

#### Scenario: Failed or timed-out trial
- **WHEN** a variant trial fails or times out
- **THEN** the failure is recorded and no mutation is written back to canonical profile assets

### Requirement: Reference-build preservation
Each generated variant SHALL preserve the baseline answers' reference digest and MUST reject a variant whose answer files contain a different or missing reference. Information needed to mutate recorded answers MUST be mapped against the current reference build before generation.

#### Scenario: Valid reference
- **WHEN** the baseline answers carry the currently embedded reference digest
- **THEN** the variant generator copies that digest unchanged into both answer files

#### Scenario: Reference mismatch
- **WHEN** an answer file's reference digest does not match the current cfsolve build
- **THEN** variant generation stops with an explicit error and runs no trials

### Requirement: Synchronized identity mutation
When a variant changes an identity property, the generator SHALL update every known dependent representation of that property in the selected field group, across profile and recorded answer files. A variant that changes only a partial set MUST be rejected or explicitly labeled as a diagnostic, never counted as a coherent field variant.

#### Scenario: HTTP identity update
- **WHEN** a variant changes the browser version in the HTTP identity group
- **THEN** the user agent, client-hint headers, relevant navigator value, and recorded high-entropy user-agent answer fields are updated as one bundle

#### Scenario: Partial mutation
- **WHEN** a requested mutation leaves a known dependent representation unchanged
- **THEN** generation fails or marks the variant as diagnostic and excludes it from safe-field classification

### Requirement: Ordered field-group coverage
The experiment SHALL evaluate field groups in this order: HTTP identity and high-entropy UA, worker navigator facts, locale/Intl, then large replayed device-answer groups such as graphics, fonts, and environment audit. Every tested group SHALL carry the exact changed paths.

#### Scenario: Test sequence
- **WHEN** the experiment proceeds from one group to the next
- **THEN** results identify the field group, changed paths, old values, and new values for each variant

### Requirement: Control, screening, and confirmation trials
The experiment SHALL run a baseline control and screen each variant sequentially against the screening sites with a fresh cfsolve process, cookie state, and fixed direct egress IP. A variant that passes screening SHALL be retried on the confirmation sites until the required trial count or the first failure.

#### Scenario: Screening
- **WHEN** a variant is screened against nopecha and exitlag, one trial each
- **THEN** each trial uses a fresh container and the result is recorded as pass, fail, or timeout with duration and failure stage

#### Scenario: Confirmation
- **WHEN** a variant passes both screening sites
- **THEN** it is run on nopecha, exitlag, esports, and rustclash for two trials each, and is classified as safe only if all confirmation trials pass

### Requirement: Build-specific field safety record
The experiment SHALL record a field-safety result per tested group and variant, including the cfsolve commit, reference digest, exact mutations, trials, pass rate, timings, and failure information. The result MUST be marked as specific to the tested cfsolve build and MUST NOT represent itself as a guarantee for later builds.

#### Scenario: Produce safety matrix
- **WHEN** trials for a field group finish
- **THEN** a result row records the group, variant, mutation paths, old and new values, trial outcomes, durations, and a safe, unstable, or failed classification

#### Scenario: Upstream reference changes
- **WHEN** a future cfsolve build embeds a different reference digest from the recorded experiment
- **THEN** the recorded matrix is treated as stale for that build and no variant is offered as validated without rerunning

### Requirement: Experiment boundary
The experiment SHALL NOT change cfsolve source code, generated challenge logic, proxy capability, or permanent profile assets. Temporary variant profiles are experimental outputs and their runtime generator is outside this change.

#### Scenario: No persistent profile update
- **WHEN** the experiment concludes
- **THEN** the canonical profile and cfsolve binary remain unchanged and only experiment scripts, results, and documentation are added
