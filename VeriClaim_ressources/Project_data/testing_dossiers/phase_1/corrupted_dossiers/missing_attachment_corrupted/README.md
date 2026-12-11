# Missing Attachment File (`missing_attachment_corrupted`)

Valid `claim.json` and valid `damage-bumper-scrape.jpg`, **but `repair-estimate.pdf` is declared in `attachments` and missing on disk**.

## Expected Phase 1 Result
- Fails explicitly in `TOOL_file_reader.verify_attachments` with `FileNotFoundError("invalid_input: missing file ...")`.
