def test_compact_status_preserves_actual_operation_outcomes():
    from pathlib import Path
    text = Path('strategies/control_socket.py').read_text()
    assert 'operations={}' not in text
    assert "'blocked_reason'" in text
