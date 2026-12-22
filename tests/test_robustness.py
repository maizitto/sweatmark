"""Bad samples, partial files and unreadable paths must not cost the good data around them."""
import gzip
import sqlite3
import sys
import tempfile
import time
import unittest
import zipfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sweatmark import importers, mcp_http  # noqa: E402
from sweatmark.analysis import decoupling  # noqa: E402
from sweatmark.applehealth import to_workout  # noqa: E402
from sweatmark.cleaning import distance_segments, rising_distance  # noqa: E402
from sweatmark.planexport import plan_calendar  # noqa: E402
from sweatmark.records import _with_steps, best_distances, workout_bests  # noqa: E402
from sweatmark.store import LibraryStore  # noqa: E402
from sweatmark.watcher import FolderWatcher  # noqa: E402

T0 = datetime(2026, 12, 1, 8, tzinfo=timezone.utc)


def run(minutes=60, step=5, hr=lambda t: 140 + t / 360):
    """A steady run at 3 m/s."""
    rows = [[t, hr(t), 3.0, 3.0 * t] for t in range(0, minutes * 60 + 1, step)]
    return {"sport": "running", "samples": {"fields": ["t_s", "fc", "speed_mps", "distance_m"], "rows": rows}}


class DistanceSpikeTests(unittest.TestCase):
    def spiked(self, *indices, metres=50_000.0):
        workout = run()
        for index in indices:
            workout["samples"]["rows"][index][3] = metres + index
        return workout

    def test_a_spike_costs_only_itself(self):
        clean = best_distances(run())
        self.assertEqual(set(clean), {"1000", "1609.344", "5000", "10000"})
        for where in [(144,), (144, 145, 146), (0,), (720,)]:
            with self.subTest(samples=where):
                best = best_distances(self.spiked(*where))
                self.assertEqual(set(best), set(clean))
                for distance, seconds in clean.items():
                    self.assertAlmostEqual(best[distance], seconds, delta=6)

    def test_two_separate_spikes(self):
        jumps = []
        best = best_distances(self.spiked(100, 400), jumps)
        self.assertAlmostEqual(best["10000"], best_distances(run())["10000"], delta=6)
        self.assertEqual(jumps, [2])

    def test_the_spike_is_counted_once(self):
        self.assertEqual(workout_bests(self.spiked(144))["clean"]["distance_jumps"], 1)

    def test_a_jump_that_stays_is_still_a_break(self):
        points = [(t, 3.0 * t + (2000 if t >= 600 else 0)) for t in range(0, 1200, 5)]
        kept, spikes = rising_distance(points, "running")
        self.assertEqual((kept, spikes), (points, 0))

    def test_a_small_step_back_after_a_jump_that_stays_does_not_undo_it(self):
        for metres in (100, 2000):
            with self.subTest(jump=metres):
                rows = [[t, 140, 3.0, 3.0 * t + (metres if t >= 600 else 0)] for t in range(0, 1801, 5)]
                clean = {"sport": "running", "samples": {"fields": ["t_s", "fc", "speed_mps", "distance_m"], "rows": rows}}
                expected = best_distances(clean)
                self.assertEqual(set(expected), {"1000", "1609.344"})  # neither side of the jump covers 5 km
                for index in (125, 200, 330):  # seconds and minutes after the jump
                    stepped = [list(row) for row in rows]
                    stepped[index][3] = rows[index - 1][3] - 5
                    points = [(row[0], row[3]) for row in stepped]
                    kept, spikes = rising_distance(points, "running")
                    self.assertEqual((kept, spikes), (points[:index] + points[index + 1:], 0))
                    self.assertEqual(distance_segments(kept, "running")[1], 1)
                    self.assertEqual(best_distances({**clean, "samples": {**clean["samples"], "rows": stepped}}), expected)

    def test_a_spike_after_a_jump_that_stays_costs_only_itself(self):
        points = [(t, 3.0 * t + (2000 if t >= 600 else 0)) for t in range(0, 1200, 5)]
        spiked = [*points[:200], (1000, 60_000.0), *points[201:]]
        self.assertEqual(rising_distance(spiked, "running"), (points[:200] + points[201:], 1))

    def test_a_spike_that_ends_higher_than_it_began_is_still_a_break(self):
        points = [(t, 3.0 * t + (2600 if t >= 600 else 0)) for t in range(0, 1800, 5)]
        spiked = [*points[:120], (600, 24_000.0), (605, 24_015.0), *points[122:]]
        kept, spikes = rising_distance(spiked, "running")
        self.assertEqual((kept, spikes), (points[:120] + points[122:], 1))
        self.assertEqual(distance_segments(kept, "running")[1], 1)

    def test_a_spike_reached_in_two_steps(self):
        points = [(t, 3.0 * t) for t in range(0, 1200, 5)]
        spiked = [*points[:100], (500, 25_000.0), (505, 50_000.0), *points[102:]]
        self.assertEqual(rising_distance(spiked, "running"), (points[:100] + points[102:], 1))

    def test_a_spike_with_two_heights_does_not_reach_an_earlier_jump(self):
        points = [(t, 3.0 * t + (2000 if t >= 600 else 0)) for t in range(0, 1800, 5)]
        spiked = [*points[:200], (1000, 60_000.0), (1005, 40_000.0), *points[202:]]
        self.assertEqual(rising_distance(spiked, "running"), (points[:200] + points[202:], 1))

    def test_a_restarted_counter_does_not_erase_the_first_part(self):
        points = [(t, 3.0 * t) for t in range(0, 600, 5)] + [(t, 3.0 * (t - 600)) for t in range(600, 900, 5)]
        kept, spikes = rising_distance(points, "running")
        self.assertEqual((kept, spikes), (points[:120], 0))


class DriftCoverageTests(unittest.TestCase):
    def test_a_long_heart_rate_gap_is_low_coverage(self):
        for low, high in [(15, 35), (35, 55)]:
            with self.subTest(gap=(low, high)):
                result = decoupling(run(hr=lambda t, low=low, high=high: None if low * 60 <= t < high * 60 else 140))
                self.assertEqual((result["valid"], result["reasons"]), (False, ["low_coverage"]))
                self.assertNotIn("pct", result)

    def test_a_short_gap_is_still_valid(self):
        result = decoupling(run(hr=lambda t: None if 900 <= t < 1020 else 140 + t / 360))
        self.assertTrue(result["valid"])
        self.assertAlmostEqual(result["pct"], decoupling(run())["pct"], delta=0.2)

    def test_a_long_run_with_little_heart_rate_is_not_called_short(self):
        self.assertEqual(decoupling(run(hr=lambda t: 140 if t < 1200 else None))["reasons"], ["low_coverage"])


class CadenceTests(unittest.TestCase):
    def test_every_kind_of_run_and_ride(self):
        moments = [T0 + timedelta(seconds=5 * i) for i in range(100)]
        records = [{"timestamp": t, "cadence": 85, "heart_rate": 140, "distance": 15.0 * i} for i, t in enumerate(moments)]
        lap = {"start_time": T0, "timestamp": moments[-1], "total_timer_time": 495, "total_distance": 1485, "avg_cadence": 85}
        for sport, cadence, unit in [("run", 170, "steps/min"), ("trail_run", 170, "steps/min"),
                                     ("treadmill_running", 170, "steps/min"), ("ride", 85, "rpm"),
                                     ("mountain_bike_ride", 85, "rpm"), ("indoor_cycling", 85, "rpm")]:
            with self.subTest(sport=sport):
                session = {"sport": sport, "start_time": T0, "total_timer_time": 495, "total_distance": 1485, "avg_cadence": 85}
                out = importers.from_messages(session, [lap], records, [], "x.fit", "0" * 64, "fit", [])
                self.assertEqual(out["metric_units"]["cadence"], unit)
                self.assertEqual(out["samples"]["rows"][5][out["samples"]["fields"].index("cad")], cadence)
                self.assertEqual(out["laps"][0][out["lap_fields"].index("cad")], cadence)
                self.assertEqual((out["session"]["cad_avg"], out["metric_units"]["cad_avg"]), (cadence, unit))


class AppleDistanceTests(unittest.TestCase):
    def test_records_out_of_order(self):
        base = T0.timestamp()
        workout = {"start": base, "end": base + 600, "sport": "running", "distance": 550, "duration": 600, "hr_avg": None,
                   "hr_max": None, "ascent": None, "power_avg": None, "pool": None, "energy": None, "events": [], "hr": [], "power": [],
                   "dist": [(base + 150, base + 180, 100), (base, base + 60, 200), (base + 60, base + 150, 250)]}
        samples = to_workout(workout, [], "x.zip", "0" * 64)["samples"]
        column = {name: [row[i] for row in samples["rows"]] for i, name in enumerate(samples["fields"])}
        self.assertEqual(column["t_s"], [0, 60, 150, 180])
        self.assertEqual(column["distance_m"], [0, 200, 450, 550])
        self.assertTrue(all(speed >= 0 for speed in column["speed_mps"]))


class WatchedFolderTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(folder.cleanup)
        self.inbox = Path(folder.name, "inbox")
        self.inbox.mkdir()
        self.store = LibraryStore(Path(folder.name, "library"))
        self.addCleanup(self.store.close)
        self.watcher = FolderWatcher(self.store, self.inbox)

    def run_file(self, day=1):
        return ('{"v": 1, "sport": "running", "ts": "2026-03-%02dT07:00:00Z", "session": {"dist_m": 5000, "dur_s": 1500}}' % day).encode()

    def outcomes(self):
        return {Path(row[0]).name: row[1] for row in self.store.db.execute("SELECT path, outcome FROM watched_files")}

    def archive(self, **members):
        with zipfile.ZipFile(self.inbox / "week.zip", "w") as archive:
            for name, data in members.items():
                archive.writestr(name.replace("_", "."), data)

    def test_an_archive_with_nothing_readable_is_an_error_and_is_tried_again(self):
        self.archive(a_fit=b"not a workout", b_gpx=b"<gpx>")
        self.assertEqual(self.watcher.scan(settle=0), 0)
        self.assertEqual(self.outcomes(), {"week.zip": "error"})
        self.store.db.execute("UPDATE watched_files SET seen_at='2026-01-01T00:00:00+00:00'")
        self.assertEqual(FolderWatcher(self.store, self.inbox).scan(settle=0), 0)
        self.assertEqual(self.outcomes(), {"week.zip": "error_final"})

    def test_an_archive_with_one_readable_file_is_imported(self):
        self.archive(a_fit=b"not a workout", b_json=self.run_file())
        self.assertEqual(self.watcher.scan(settle=0), 1)
        self.assertEqual(self.outcomes(), {"week.zip": "imported"})

    def test_an_archive_already_in_the_library_is_a_duplicate(self):
        (self.inbox / "run.json").write_bytes(self.run_file())
        self.watcher.scan(settle=0)
        self.archive(a_fit=b"not a workout", b_json=self.run_file())
        self.assertEqual(self.watcher.scan(settle=0), 0)
        self.assertEqual(self.outcomes()["week.zip"], "duplicate")

    def test_one_unreadable_path_does_not_stop_the_others(self):
        (self.inbox / "locked.json").write_bytes(self.run_file(2))
        (self.inbox / "run.json").write_bytes(self.run_file())
        real = Path.stat

        def stat(path, **options):
            if path.name == "locked.json":
                raise PermissionError(13, "Permission denied", str(path))
            return real(path, **options)

        with mock.patch.object(Path, "stat", stat), mock.patch.object(Path, "is_file", lambda path: bool(stat(path))):
            self.assertEqual(self.watcher.scan(settle=0), 1)
            self.assertEqual(self.watcher.scan(settle=0), 0)
        errors = [(e["file"], e["message"]) for e in self.watcher.state["errors"]]
        self.assertEqual(errors, [("locked.json", "Cannot read the file: Permission denied")])  # said once
        self.assertEqual(self.watcher.scan(settle=0), 1)  # readable again


class RestoreTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)

    def library(self, name, **settings):
        store = LibraryStore(self.folder / name)
        self.addCleanup(store.close)
        for key, value in settings.items():
            store.set_setting(key, value)
        return store

    def test_a_backup_does_not_bring_another_computers_access(self):
        other = self.library("other", mcp_token="theirs", mcp_http_enabled=True, watch_folder="/theirs", max_hr=186)
        backup = other.backup_to(self.folder / "backup.sqlite3")
        mine = self.library("mine", mcp_token="mine", watch_folder="/mine", max_hr=170)
        mine.restore(backup)
        self.assertEqual([mine.setting(key) for key in ("mcp_token", "mcp_http_enabled", "watch_folder")], ["mine", None, "/mine"])
        self.assertEqual(mine.setting("max_hr"), 186)  # what belongs to the library is restored
        fresh = self.library("fresh")
        fresh.restore(backup)
        self.assertIsNone(fresh.setting("mcp_token"))


class HttpServerTests(unittest.TestCase):
    def test_stopping_closes_the_library(self):
        opened = []
        build = mcp_http.build_http_app

        def remember(*args, **options):
            app, store = build(*args, **options)
            opened.append(store)
            return app, store

        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder, \
                mock.patch.object(mcp_http, "build_http_app", remember), mcp_http_port() as port:
            server = mcp_http.HttpMcp(folder)
            server.start(port)
            deadline = time.time() + 10
            while not server.running and time.time() < deadline:
                time.sleep(0.02)
            self.assertTrue(server.running, server.error)
            server.stop()
            with self.assertRaises(sqlite3.ProgrammingError):
                opened[0].setting("mcp_token")


class mcp_http_port:
    """A port that was free a moment ago."""

    def __enter__(self):
        import socket
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", 0))
            return probe.getsockname()[1]

    def __exit__(self, *_):
        return False


class HostileFileTests(unittest.TestCase):
    def test_calendar_text_cannot_start_a_new_line(self):
        for separator in ["\r", "\n", "\r\n", "\x0b", "\x0c", "\x85", "\u2028", "\u2029"]:
            with self.subTest(separator=repr(separator)):
                plan = {"version": 1, "content": {"sessions": [{"date": "2026-12-24", "sport": "running", "minutes": 40,
                                                                "description": f"Easy{separator}ATTENDEE:x\x00\x1b"}]}}
                text = plan_calendar(plan)
                self.assertFalse(any(line.startswith("ATTENDEE") for line in text.splitlines()))
                self.assertIn("Easy\\nATTENDEE:x\r\n", text)

    def test_a_huge_declared_number_of_lengths(self):
        lengths = [{"message_index": i, "length_type": "active", "total_timer_time": 30, "total_strokes": 20} for i in range(4)]
        lap = {"start_time": T0, "timestamp": T0 + timedelta(seconds=60), "total_timer_time": 60, "total_distance": 50,
               "first_length_index": 0, "num_lengths": 2}
        self.assertEqual(importers.swim_sets([lap], lengths)[0][8], 50)
        began = time.perf_counter()
        rows = importers.swim_sets([dict(lap, num_lengths=20_000_000)], lengths)
        self.assertEqual(rows[0][8], 50)
        self.assertLess(time.perf_counter() - began, 0.5)

    def test_a_stored_file_that_expands_too_much_is_not_read(self):
        workout = {"id": "a", "source_data": {"lap": [{"wkt_step_index": 0}]}}
        store = mock.Mock()
        store.source.return_value = ("a.fit.gz", gzip.compress(b"\0" * 100_000))
        with mock.patch("sweatmark.formats.MAX_GZIP_BYTES", 1000), mock.patch("gzip.decompress", side_effect=AssertionError):
            self.assertIs(_with_steps(store, workout), workout)
        store.source.return_value = ("a.fit.gz", b"\x1f\x8bbroken")
        self.assertIs(_with_steps(store, workout), workout)


if __name__ == "__main__":
    unittest.main()
