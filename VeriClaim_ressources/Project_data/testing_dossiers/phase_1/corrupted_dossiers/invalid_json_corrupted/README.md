# Invalid JSON Syntax (`invalid_json_corrupted`)

Tests malformed `claim.json` syntax (unclosed string quote and missing closing brace).

## Expected Phase 1 Result
- Fails explicitly in `TOOL_file_reader.read_json_file` with `ValueError("invalid_input: invalid JSON ...")`.
