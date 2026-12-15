# Proposal

## Why

We have only one captured Chrome cfsolve profile and cannot collect a large pool of full browser profiles from different devices. Reusing that identical profile across many solves creates a correlation risk, while the previous investigation showed that the solver merges only some profile fields and replays most device probe answers from captured `answers` files. We need empirical evidence about which profile and answers fields can be changed coherently in temporary variants while the current cfsolve build still clears Cloudflare challenges, so a later runtime generator can use only validated mutations.

## What Changes

- Add a controlled experiment harness that creates temporary profile/answers variants from the existing single Chrome profile and runs them through the existing request-based cfsolve binary.
- Map identity-bearing fields across HTTP headers, solver facts, computed probes, and recorded answers into explicit mutation bundles.
- Run a staged trial matrix (control, single-bundle variants, then selected combinations) against a fixed site set, using sequential direct runs and fresh container/cookie state.
- Record exact mutation paths, expected synchronized dependencies, success/failure stage, timings, and outcomes, and produce a build-specific field safety matrix usable by a future temporary-profile generator.
- Do not change cfsolve source, do not add proxy behavior in this change, and do not permanently modify the tracked current Chrome profile. All experiment variants are temporary copies until a field group is proven safe.

## Capabilities

### New Capabilities

- `cfsolve-profile-variants`: temporary, dependency-aware Chrome profile/answers variants and field-safety evidence for request-based cfsolve.

### Modified Capabilities

- None.

## Impact

- Adds experiment scripts under the local diagnostics area, a results document, and private runtime experiment artifacts.
- Depends on the existing `cfsolve-latest` Docker image, the captured Chrome profile, and the current cfsolve reference build (currently `f60d35ea941bf6cb`).
- No changes to cfsolve upstream code, entrypoints, proxy handling, or the fork's auto-mirror behavior.
- Results are coupled to the current cfsolve commit and reference build; they must be re-established after upstream changes that rotate the embedded reference build.
