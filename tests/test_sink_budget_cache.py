"""Conservative namespace caching must never hide external budget usage."""
import importlib.util
from pathlib import Path
from unittest import mock

import pytest

_SPEC = importlib.util.spec_from_file_location(
    'budget_cache_sink', Path(__file__).parents[1] / 'runtime_support/bounded_event_sink.py')
_MODULE = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(_MODULE)
_LocalAppendWriter = _MODULE._LocalAppendWriter
ROW = b'{"contract":"OBSERVATION_QUEUE_V1","kind":"quote"}\n'


def test_unchanged_directory_does_not_rescan_on_each_append(tmp_path):
    writer = _LocalAppendWriter(tmp_path / 'events', 100000, 100000)
    try:
        writer.append(ROW)
        with mock.patch.object(_MODULE.os, 'scandir', wraps=_MODULE.os.scandir) as scan:
            for _ in range(20):
                writer.append(ROW)
        assert scan.call_count == 0
    finally:
        writer.close()


def test_external_new_protected_file_is_counted_before_next_write(tmp_path):
    path = tmp_path / 'events'
    writer = _LocalAppendWriter(path, 100000, len(ROW) * 2)
    try:
        writer.append(ROW)
        protected = tmp_path / 'events.external'
        protected.write_bytes(b'x' * len(ROW))
        before = path.read_bytes()
        with pytest.raises(OSError, match='budget exhausted'):
            writer.append(ROW)
        assert path.read_bytes() == before
        assert protected.read_bytes() == b'x' * len(ROW)
        assert sum(p.stat().st_size for p in tmp_path.iterdir()) == len(ROW) * 2
    finally:
        writer.close()


def test_external_append_without_directory_change_is_counted(tmp_path):
    path = tmp_path / 'events'
    protected = tmp_path / 'events.legacy'
    protected.write_bytes(b'x')
    writer = _LocalAppendWriter(path, 100000, len(ROW) * 3)
    try:
        writer.append(ROW)
        stamp = tmp_path.stat()
        with protected.open('ab') as stream:
            stream.write(b'x' * (len(ROW) * 2 - 1))
        assert tmp_path.stat().st_mtime_ns == stamp.st_mtime_ns
        with pytest.raises(OSError, match='budget exhausted'):
            writer.append(ROW)
        assert path.read_bytes() == ROW
        assert protected.stat().st_size == len(ROW) * 2
        assert sum(p.stat().st_size for p in tmp_path.iterdir()) == len(ROW) * 3
    finally:
        writer.close()


def test_rotation_eviction_restart_keep_hard_budget_and_history(tmp_path):
    path = tmp_path / 'events'
    protected = tmp_path / 'events.history'
    protected.write_bytes(b'old evidence\n')
    budget = len(ROW) * 3 + protected.stat().st_size
    for _ in range(2):
        writer = _LocalAppendWriter(path, len(ROW), budget)
        try:
            for _ in range(12):
                writer.append(ROW)
                assert sum(p.stat().st_size for p in tmp_path.iterdir()) <= budget
                assert protected.read_bytes() == b'old evidence\n'
            assert writer.evicted_segments > 0
        finally:
            writer.close()


def test_unrelated_directory_activity_during_scan_does_not_fail(tmp_path):
    writer = _LocalAppendWriter(tmp_path / 'events', 100000, 100000)
    original = _MODULE.os.scandir

    def unrelated(directory):
        entries = original(directory)
        (tmp_path / 'other-runtime.log').write_bytes(b'not our namespace')
        return entries

    try:
        with mock.patch.object(_MODULE.os, 'scandir', side_effect=unrelated):
            writer.append(ROW)
        assert (tmp_path / 'events').read_bytes() == ROW
    finally:
        writer.close()


def test_watch_unavailable_falls_back_to_full_scan(tmp_path):
    writer = _LocalAppendWriter(tmp_path / 'events', 100000, len(ROW) * 2)
    try:
        if writer._watch_fd is not None:
            _MODULE.os.close(writer._watch_fd)
            writer._watch_fd = None
        writer.append(ROW)
        (tmp_path / 'events.protected').write_bytes(b'x' * len(ROW))
        with pytest.raises(OSError, match='budget exhausted'):
            writer.append(ROW)
        assert (tmp_path / 'events').read_bytes() == ROW
    finally:
        writer.close()


def test_directory_mutation_during_scan_fails_closed(tmp_path):
    writer = _LocalAppendWriter(tmp_path / 'events', 100000, 100000)
    original = _MODULE.os.scandir

    def mutate(directory):
        entries = original(directory)
        (tmp_path / 'events.external').write_bytes(b'protected')
        return entries

    try:
        with mock.patch.object(_MODULE.os, 'scandir', side_effect=mutate):
            with pytest.raises(OSError, match='directory changed'):
                writer.append(ROW)
        assert (tmp_path / 'events').read_bytes() == b''
        assert (tmp_path / 'events.external').read_bytes() == b'protected'
    finally:
        writer.close()
