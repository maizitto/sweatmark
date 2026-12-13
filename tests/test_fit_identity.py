"""Synthetic FIT developer fields and privacy rules for shared exports."""
import gzip
import json
import struct
import unittest
import uuid
from concurrent.futures import ThreadPoolExecutor

from fitparse.records import Crc

from sweatmark.exports import export_workout, redact
from sweatmark.importers import ImportProblem, parse_upload
from sweatmark.mcp_server import assistant_view
from sweatmark.structured import steps_from_fit

SESSION = uuid.UUID("00ff1122-3344-4556-b788-99aabbccddee")


def fixture(name="SESSION UUID", raw=SESSION.bytes, definitions=True, kind=2):
    def message(number, fields, values, dev=b""):
        return (struct.pack("<BBBHB", 0x60 if dev else 0x40, 0, 0, number, len(fields))
                + b"".join(map(bytes, fields)) + dev + b"\0" + values)

    data = b""
    if definitions:
        data += message(207, [(3, 1, 2)], b"\0")
        label = name.encode() + b"\0"
        data += message(206, [(0, 1, 2), (1, 1, 2), (2, 1, 2), (3, len(label), 7)], bytes([0, 0, kind]) + label)
    fields = [(2, 4, 0x86), (5, 1, 0), (7, 4, 0x86), (8, 4, 0x86)]
    data += message(18, fields, struct.pack("<IBII", 1100000000, 1, 60000, 60000) + raw, bytes([1, 0, len(raw), 0]))
    buf = struct.pack("<BBHI4s", 12, 0x10, 100, len(data), b".FIT") + data
    return buf + struct.pack("<H", Crc.calculate(buf))


class FitIdentity(unittest.TestCase):
    def test_typed_uuid_is_private_and_not_part_of_the_library_key(self):
        for compressed in (True, False):
            raw = fixture()
            w, = parse_upload(gzip.compress(raw) if compressed else raw, "demo.fit.gz" if compressed else "demo.fit")
            self.assertEqual(w["source_data"]["session"]["SESSION UUID"], list(SESSION.bytes))
            for profile in ("compact", "detailed"):
                self.assertNotIn("SESSION UUID", json.dumps(export_workout(w, profile)))
            self.assertNotIn("SESSION UUID", json.dumps(assistant_view(w)))
            explicit = export_workout(w, "detailed", include_identifiers=True)
            self.assertEqual(explicit["source_data"]["session"]["SESSION UUID"], list(SESSION.bytes))
            different, = parse_upload(fixture(raw=bytes(range(16))), "other.fit")
            self.assertEqual(w["id"], different["id"])

    def test_no_guessing_from_unrelated_fields_or_invalid_uuids(self):
        for name, raw in [("OTHER", SESSION.bytes), ("SESSION UUID", b"\xff" * 16), ("SESSION UUID", SESSION.bytes[:10])]:
            w, = parse_upload(fixture(name, raw), "demo.fit")
            self.assertIn(None, w["source_data"]["session"][name])
        data = {"fields": ["t_s", "session-uuid", "fc"], "rows": [[1, "private", 130]], "nested": {"SESSION UUID": "private"}}
        self.assertEqual(redact(data), {"fields": ["t_s", "fc"], "rows": [[1, 130]], "nested": {}})

    def test_developer_fields_cannot_carry_over_after_a_read_or_failure(self):
        parse_upload(fixture(), "valid.fit")
        steps_from_fit(fixture())
        bad = fixture()
        with self.assertRaises(ImportProblem):
            parse_upload(bad[:-1] + bytes([bad[-1] ^ 1]), "bad.fit")
        with self.assertRaises(ImportProblem):
            parse_upload(fixture(definitions=False), "missing-definitions.fit")

    def test_parallel_files_may_reuse_the_same_field_number(self):
        def read(name):
            w, = parse_upload(fixture(name), "test.fit")
            return name in w["source_data"]["session"]

        with ThreadPoolExecutor(max_workers=4) as pool:
            self.assertTrue(all(pool.map(read, ["SESSION UUID", "OTHER"] * 16)))
