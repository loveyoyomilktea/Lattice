"""Loaded AccountState original payload proof, not complete financing acceptance."""
def test_account_wire_retention_is_registered_in_loaded_native_client():
    from pathlib import Path
    import nautilus_trader._libnautilus as native
    binary=Path(native.__file__).read_bytes()
    assert b'financing_account_json' in binary
    assert b'NT_EXECUTION_REPORTED_ACCOUNT' in binary
