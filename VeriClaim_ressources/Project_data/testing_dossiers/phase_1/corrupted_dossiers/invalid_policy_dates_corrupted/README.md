# Invalid Policy Dates & Negative Deductible (`invalid_policy_dates_corrupted`)

All claim fields and attachments are valid, **but the inline `policy` has `effective_to` before `effective_from` and a negative deductible (`-150`)**.

## Expected Phase 1 Result
- Fails explicitly in `Policy` Pydantic validation with `ValueError("invalid_input: claim validation failed ...")`.
