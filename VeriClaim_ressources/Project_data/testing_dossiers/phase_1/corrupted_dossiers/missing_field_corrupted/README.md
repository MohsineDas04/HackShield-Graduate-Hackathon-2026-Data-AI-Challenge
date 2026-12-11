# Missing Required Fields (`missing_field_corrupted`)

Valid JSON syntax, but missing `claim_id`, missing `incident.date`, and blank `incident.description` (`"   "`).

## Expected Phase 1 Result
- Fails explicitly in `MID_dossier_validator` / `Claim.model_validate` with `ValueError("invalid_input: claim validation failed ...")`.
