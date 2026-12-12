"""Small binary activities built from scratch, including CRC, never recorded device data."""
import gzip
import json
import struct
import unittest

from fitparse.records import Crc

from sweatmark.exports import export_workout
from sweatmark.importers import SAMPLE_FIELDS, ImportProblem, parse_upload
from sweatmark.mcp_server import assistant_view
from sweatmark.splits import custom_splits

BASE = 1_100_000_000


def message(number, fields, values):
    return struct.pack("<BBBHB", 0x40, 0, 0, number, len(fields)) + b"".join(map(bytes, fields)) + b"\x00" + values


def activity(sport=1, extra=True, records=True):
    data = message(0, [(1, 2, 0x84), (2, 2, 0x84), (3, 4, 0x8C)], struct.pack("<HHI", 1, 500, 45120991))
    session = [(2, 4, 0x86), (5, 1, 0), (7, 4, 0x86), (8, 4, 0x86), (9, 4, 0x86),
               (57, 1, 1), (58, 1, 1), (21, 2, 0x84), (125, 4, 0x86), (133, 2, 0x84),
               (89, 2, 0x84), (91, 2, 0x84), (132, 2, 0x84), (134, 2, 0x84), (18, 1, 2), (92, 1, 2)]
    data += message(18, session, struct.pack("<IBIIIbbHIHHHHHBB", BASE, sport, 60000, 60000, 20000, 16, 22, 385, 4000, 5025,
                                            770, 2300, 715, 11000, 82, 64))
    core = [(253, 4, 0x86), (4, 1, 2), (5, 4, 0x86), (53, 1, 2)]
    channels = [(31, 1, 2), (39, 2, 0x84), (41, 2, 0x84), (83, 2, 0x84), (84, 2, 0x84),
                (85, 2, 0x84), (13, 1, 1), (9, 2, 0x83), (30, 1, 2)]
    for i in (0, 2, 1, 3, 4, 5, 6) if records else ():
        fields = core
        values = struct.pack("<IBIB", BASE + 10 * i, 82, round(20000 * i / 6), 64)
        if extra and i != 4:
            fields = core + channels
            values += struct.pack("<BHHHHHbhB", 6, 770, 2300, 715, 4990, 11000 if i != 3 else 5, i - 1, -320, (128 if i else 0) + 52)
        data += message(20, fields, values)
    raw = struct.pack("<BBHI4s", 12, 0x10, 100, len(data), b".FIT") + data
    return raw + struct.pack("<H", Crc.calculate(raw))


class FitSensors(unittest.TestCase):
    def test_dynamic_fields_units_and_order(self):
        workout, = parse_upload(activity(), "activity.fit")
        fields, rows = workout["samples"]["fields"], workout["samples"]["rows"]
        self.assertEqual(fields[:len(SAMPLE_FIELDS)], SAMPLE_FIELDS)
        self.assertEqual(len(fields), len(set(fields)))
        samples = [dict(zip(fields, row, strict=True)) for row in rows]
        self.assertEqual([r["temp_c"] for r in samples], [-1, 0, 1, 2, None, 4, 5])
        self.assertEqual(samples[1]["cad"], 165)
        self.assertEqual(samples[1]["stance_ms"], 230)
        self.assertEqual(samples[1]["step_mm"], 1100)
        self.assertEqual(samples[1]["vosc_mm"], 77)
        self.assertEqual(samples[1]["vr_pct"], 7.15)
        self.assertEqual(samples[1]["stance_balance_pct"], 49.9)
        self.assertEqual(samples[1]["grade_pct"], -3.2)
        self.assertEqual(samples[1]["accuracy_m"], 6)
        self.assertEqual(workout["metric_units"]["stance_ms"], "ms")
        self.assertEqual(workout["session"]["sensor_temp_c"], 16)
        self.assertEqual(workout["session"]["sensor_temp_max_c"], 22)
        self.assertEqual(workout["session"]["power_max"], 385)
        self.assertEqual(workout["session"]["speed_max_mps"], 4)
        self.assertEqual(workout["session"]["stance_balance_pct"], 50.25)

    def test_missing_outliers_and_splits(self):
        workout, = parse_upload(activity(), "activity.fit")
        quality = workout["quality"]
        self.assertEqual(quality["sensor_sample_count"]["step_mm"], 5)
        self.assertEqual(quality["sensor_rejected_count"]["step_mm"], 1)
        self.assertEqual(workout["source_data"]["record"][3]["step_length"], 0.5)
        fields = workout["lap_fields"]
        self.assertIsNone(workout["laps"][0][fields.index("step_mm")])  # below 70% coverage
        self.assertEqual(workout["laps"][0][fields.index("stance_ms")], 230)
        split = custom_splits(workout, every_s=30)
        self.assertEqual(split["rows"][0][split["fields"].index("step_mm")], 1100)
        self.assertIsNone(split["rows"][1][split["fields"].index("step_mm")])

    def test_cycling_cadence_and_unknown_side(self):
        workout, = parse_upload(activity(sport=2), "ride.fit")
        fields, rows = workout["samples"]["fields"], workout["samples"]["rows"]
        self.assertEqual(rows[1][fields.index("cad")], 82.5)
        self.assertIsNone(rows[0][fields.index("right_power_pct")])
        self.assertEqual(rows[1][fields.index("right_power_pct")], 52)

    def test_summary_does_not_create_samples(self):
        workout, = parse_upload(activity(records=False), "summary.fit")
        self.assertEqual(workout["samples"], {"fields": SAMPLE_FIELDS, "rows": []})
        session = workout["session"]
        self.assertEqual(session["cad_avg"], 165)
        self.assertEqual(session["stance_ms"], 230)
        self.assertEqual(session["step_mm"], 1100)
        self.assertEqual(session["vr_pct"], 7.15)
        self.assertEqual(session["vosc_mm"], 77)

    def test_device_privacy_and_exports(self):
        workout, = parse_upload(activity(), "activity.fit")
        self.assertTrue(workout["provenance"]["devices"])
        self.assertNotIn("45120991", json.dumps(workout))
        self.assertNotIn("devices", export_workout(workout)["provenance"])
        self.assertNotIn("samples", export_workout(workout))
        detailed = export_workout(workout, "detailed")
        self.assertNotIn("lat", detailed["samples"]["fields"])
        self.assertIn("stance_ms", detailed["samples"]["fields"])
        self.assertNotIn("devices", detailed["provenance"])
        self.assertNotIn("provenance", assistant_view(workout))
        self.assertNotIn("samples", assistant_view(workout))

    def test_backwards_compatible_columns_and_compression(self):
        original, = parse_upload(activity(extra=False), "base.fit")
        self.assertEqual(original["samples"]["fields"], SAMPLE_FIELDS)
        raw = activity()
        plain, = parse_upload(raw, "full.fit")
        compressed, = parse_upload(gzip.compress(raw), "full.fit.gz")
        self.assertEqual(plain["id"], original["id"])
        self.assertEqual(plain["samples"], compressed["samples"])
        self.assertEqual(compressed["provenance"]["compressed"], "gzip")
        with self.assertRaises(ImportProblem):
            parse_upload(raw[:-1] + bytes([raw[-1] ^ 1]), "bad.fit")
