# Empty 0-Byte Attachment (`empty_attachment_corrupted`)

All declared files exist on disk, **but `damage-corrupted.jpg` is 0 bytes** (corrupted/truncated upload).

## Expected Phase 1 Result
- Fails explicitly in `TOOL_file_reader.read_readable_file` with `ValueError("invalid_input: file is empty ...")`.
