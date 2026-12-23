# Implementation log

Record changes, compatibility, tests and release status here. Use synthetic examples only.

## 4.3.0 · 2026-12-23 · Dark theme, phone layout and analysis fixes

No database change: a 4.2.0 library opens as it is. Best efforts and cardiac drift are recomputed once.

- Inbox folder: with no settle time, a file whose modification time is a few milliseconds ahead of the system clock (coarse clock on Windows) is imported at once instead of skipped. This made the watcher test fail now and then on Windows CI. 247 tests.

### Fixes from the 22 December review

- Best efforts: a distance sample that jumps ahead and comes back no longer removes everything recorded after it. Only the wrong samples are left out, and they count as one jump. A jump that stays is still a break, also when the distance steps back a few metres later.
- Cardiac drift: heart-rate coverage is measured against all the moving time with speed or power. A run with 20 minutes of missing heart rate out of 60 is now reported as `low_coverage` instead of a valid percentage. Thresholds and the calculation are unchanged. Cached results are recomputed once (`METHOD` 5).
- Cadence: trail and treadmill runs get steps per minute like other runs, and every kind of ride is labelled `rpm`. Workouts already in the library keep their previous values.
- Apple Health: distance records out of time order no longer put a zero distance and a negative speed in the middle of a workout.
- Daily health: a value missing from a newer export no longer erases the stored one. A value deleted in Health therefore stays in the library.
- Watched folder: one unreadable path no longer stops the scan and is reported once. An archive in which nothing can be read is marked as an error and tried once more after an hour, instead of being recorded as a duplicate.
- Restore: the MCP token, the MCP server settings and the watched folder stay as they are on this computer. On a new computer the assistant needs the new token.
- MCP over HTTP: stopping the server closes its library connection.
- Calendar export: any line break in a session's text is escaped and other control characters are dropped.
- Memory: the number of lengths declared by a swim lap and the size of a stored compressed FIT file are bounded.

### Dashboard: dark theme and phone layout

- Dark theme with the same colours as Sweatmark Cloud. It follows the device; Settings has a new Appearance panel to choose System, Light or Dark. The choice stays in the browser (`sweatmark-theme`), applies before the first paint and is not part of the library or of the backup.
- Phone: sessions, plan, suggestions and gear are stacked rows instead of wide tables, the training load table fits in 320 px, the export button is full width, and the navigation brings the current section into view. No view scrolls sideways at 320, 375, 768 and 1440 px, in English and Italian.
- Charts are drawn at the width of their panel, so labels keep their size on a phone and are thinned out instead of overlapping. They are redrawn when the window changes size.
- Touch areas of at least 44 px on phones for buttons, links and checkboxes. The checkbox cell is now a label: a tap next to the box selects the session.
- Text of at least 12 px, except the EXAMPLE and badge labels at 11 px and chart labels at 320 px (11.4 to 11.7 px). Text contrast of at least 4.5:1 in both themes, 3:1 for large titles; disabled controls are not measured.
- Column titles, panel titles and icons follow one style: no numbered panels, coloured side stripes or Unicode arrows used as icons.
- Italian: the heart-rate zones button reads "Modifica" again (the key "Change" was defined twice), checkbox labels for screen readers are translated and the efficiency axis uses the decimal comma.

No change to calculations, storage, API or MCP tools. One new browser test covers the theme choice and the 320 px layout. Not checked on screen: the sleep and recovery table with real rows, because the example data has none.

271 tests on Python 3.11, 3.12 and 3.13, 16 browser tests, ruff and mypy clean. Checked opening a 4.2.0 library with the example data.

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
