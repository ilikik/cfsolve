# Chrome profile field-variant experiments (2026-12-15)

This branch snapshots the field-variant and randomizer work from the
`cloudflare` workspace at commit `7dca04b`.

- cfsolve build: `044267b64ebf52c35fd0e8d1779e701b4d8a45cc`
- answers reference: `f60d35ea941bf6cb`
- No cfsolve source code was changed by this experiment snapshot.

Layout inside this directory:

- `cf/diag/profile_field_variants.py` — variant/field mapping library
- `cf/diag/profile_variant_experiment.py` — serial control/screening/confirmation runner
- `cf/diag/profile_randomizer.py` — runtime random profile generator
- `cf/docs/` — reports, field safety matrices, randomizer guide
- `tests/` — unit tests for the field variants and randomizer
- `openspec/` — planning/change records from the cloudflare workspace

The scripts retain their original default baseline path from the cloudflare
workspace. To run the randomizer from a cfsolve checkout, pass the existing
profile as `--baseline chrome-profile/current`, for example:

```powershell
python chrome-profile/experiments/field-variants-20261215/cf/diag/profile_randomizer.py `
  spec --tier full
python chrome-profile/experiments/field-variants-20261215/cf/diag/profile_randomizer.py `
  generate --tier full --seed 42 --baseline chrome-profile/current `
  --out "$env:TEMP\cfsolve-random-profile"
```

See `cf/docs/cf-chrome-profile-randomizer-20261215.md` for field lists,
combination counts, and observed success rates.
