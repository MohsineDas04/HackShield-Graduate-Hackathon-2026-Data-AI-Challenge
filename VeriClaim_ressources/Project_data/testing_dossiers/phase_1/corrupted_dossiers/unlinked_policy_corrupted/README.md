# Unlinked Policy ID (`unlinked_policy_corrupted`)

`claim.json` references `"policy_id": "POL-MISSING-999"`, while `policies.json` only contains `POL-C-601` and `POL-C-602`.

## Expected Phase 1 Result
- Fails explicitly in `MID_dossier_validator.link_claim_policy` with `ValueError("invalid_input: policy_id 'POL-MISSING-999' not found in 'policies.json'")`.
