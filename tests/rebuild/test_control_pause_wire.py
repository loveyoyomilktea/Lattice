from pathlib import Path
import pytest
from tools.runtime_universe_command import send_command


def test_pause_uses_canonical_versioned_command_not_legacy_wire(tmp_path):
    # Validation must accept the current protocol and reach socket discovery.
    with pytest.raises(FileNotFoundError):
        send_command(tmp_path / 'missing.sock', 'pause', 'SPYUSDT',
                     operation_id='pause-test', expected_version=20)
