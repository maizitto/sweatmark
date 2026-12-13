"""Decode one FIT independently of the files that came before it."""
from __future__ import annotations

import io
import threading
import uuid
from contextlib import contextmanager

import fitparse
from fitparse import records

_LOCK = threading.RLock()


@contextmanager
def developer_fields():
    """fitparse 1.2 keeps developer field definitions in a process-wide dictionary."""
    with _LOCK:
        previous = records.DEV_TYPES
        records.DEV_TYPES = {}
        try:
            yield
        finally:
            records.DEV_TYPES = previous


def read_fit(data: bytes):
    # Force the lazy decoder to finish under the lock, including the CRC check.
    with developer_fields():
        fit = fitparse.FitFile(io.BytesIO(data), check_crc=True)
        for _ in fit.get_messages():
            pass
        return fit


def session_values(message) -> dict:
    """HealthFit stores 16 UUID bytes as uint8, where fitparse masks 0xff as missing."""
    session = message.get_values()
    values = session.get("SESSION UUID")
    if not isinstance(values, (tuple, list)) or len(values) != 16 or None not in values:
        return session
    fields = [f for f in message.fields if f.name == "SESSION UUID"]
    if len(fields) != 1 or fields[0].base_type.name != "uint8" or not hasattr(fields[0].field_def, "dev_data_index"):
        return session
    restored = bytes(255 if v is None else v for v in values)
    if uuid.UUID(bytes=restored).version == 4:
        session["SESSION UUID"] = list(restored)
    return session
