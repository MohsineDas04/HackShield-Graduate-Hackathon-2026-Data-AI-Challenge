# Bilingual Policy Lookup (`CLM-H-007`) — Healthy

Stress-tests Phase 1 with:
- **No `"domain"` field** and **no `"declared_at"` field** in `claim.json`
- **`policy_id` lookup** against a multi-entry `policies.json` (no inline `policy`)
- **Plain string paths** in `attachments` (`list[str]`)
- **French + English** incident description

## Expected Phase 1 Result
- `status`: `ok`
- `policy_id`: `POL-H-007`
- `classification.domain`: `auto`
- `domain_mismatch`: `false`
