# Ambiguous Courtyard Storm (`CLM-H-008`) — Healthy

Zero-shot domain boundary stress test:
- **No `"domain"` field** in `claim.json`
- Description uses words often associated with property claims (`"apartment complex"`, `"roof"`, `"water"`) alongside vehicle terms (`"parked vehicle"`, `"hood"`, `"panoramic glass sunroof"`, `"car seats"`).

## Expected Phase 1 Result
- `status`: `ok`
- `classification.domain`: `auto` *(must NOT be tricked into `habitation`)*
- `domain_mismatch`: `false`
