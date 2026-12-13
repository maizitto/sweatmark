# Implementation log

Record changes, compatibility, tests and release status here. Use synthetic examples only.

## Unreleased

- Inbox folder: with no settle time, a file whose modification time is a few milliseconds ahead of the system clock (coarse clock on Windows) is imported at once instead of skipped. This made the watcher test fail now and then on Windows CI. 247 tests.

## 4.2.0 · 2026-12-13 · FIT sensor data and session handling

### Sensor channels

- Detailed exports add optional FIT sample columns after the original nine, only when the file has them: ground contact time, step length, vertical oscillation, vertical ratio, ground contact balance, right-side power share, sensor temperature, grade and GPS accuracy. `samples.fields` lists the columns of each session.
- Cadence keeps its fractional part. Out-of-range values and power balance without a known side stay missing. `quality.sensor_sample_count` and `quality.sensor_rejected_count` count usable and rejected readings.
- The session adds recorded peak speed and power, average and maximum sensor temperature, average cadence and running dynamics, also for files without individual samples.
- Rebuilt splits use time-weighted running dynamics when samples cover at least 70% of the active interval.
- File-level device descriptors stay out of default exports and MCP responses.

Existing library entries keep their previous extraction. Re-import a FIT file to get the new channels. Original files are unchanged.

### FIT session handling


- Keep developer field definitions local to the file being decoded, including reads of stored workout steps.
- Recover masked HealthFit UUID bytes only in a typed session field. Preserve existing library keys and duplicate review.
- Remove session UUIDs from shared exports unless the user includes identifiers explicitly.

The importer and the structured workout reader now share `sweatmark/fit_decoder.py`. The library still uses content-derived workout IDs. Unknown or invalid developer values remain missing. UUID recovery only applies to a 16-byte uint8 SESSION UUID that decodes as a version 4 UUID. FIT files without that field remain supported.

The detailed export also removes UUID columns from nested tables. The explicit identifier option still preserves them. Existing files on disk are unchanged.

All 246 unit tests passed on Python 3.12. The synthetic cases include concurrent file reads, gzip, CRC failure, missing developer definitions, explicit identifier export and the default assistant view. Ruff passed for the changed Python files.

A clean source copy passed all 246 tests. A local offline wheel build included the decoder. A synthetic import from the wheel recovered the typed session UUID and the default detailed export removed it. Released as 4.2.0: 246 tests on Python 3.12, ruff and mypy clean, CI green on Linux, macOS and Windows.
