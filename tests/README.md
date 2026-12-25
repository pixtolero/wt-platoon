# Parser fixtures

These fixtures provide offline regression tests for the War Thunder squadron and season parsers. They use fictional or anonymized data; tests must never fetch live pages.

## Layout

- `fixtures/squadron/table.html`: member rows in a table, including formatted numbers and raw rank keys.
- `fixtures/squadron/fallback.html`: the same members without table markup, for the text fallback parser.
- `fixtures/squadron/description.html`: description markup without a known description container.
- `fixtures/squadron/incomplete.html`: a malformed member row between valid rows.
- `fixtures/squadron/unexpected.html`: markup with no readable members, used to check the error path and debug-page saving.
- `fixtures/squadron/expected.json`: expected squadron data shared by the table and fallback fixtures.
- `fixtures/season/schedule.rss`: a season feed with a newer reply and the opening schedule post.
- `fixtures/season/expected.json`: expected dates and weeks, with dates serialized as ISO strings.

## Adding a fixture

1. Add a sanitized HTML or RSS file under `fixtures/`.
2. Add or update the corresponding expected JSON file.
3. Add a test in `test_fixtures.py`, mocking `requests.get` and any URL-resolution helper.
4. Run the full suite with `python -m unittest discover -s tests -v`.

The expected JSON files contain stable data only. Dynamic fields such as `fetched_at` are excluded from comparisons.

## UI smoke tests

`test_ui.py` exercises history dialogs, the recruitment-note dialog and keyboard callbacks with the lightweight GTK stubs. No display server or real GTK installation is required.
