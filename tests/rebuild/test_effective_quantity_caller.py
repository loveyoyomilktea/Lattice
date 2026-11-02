from pathlib import Path


def test_shared_caller_passes_effective_inventory_without_legacy_normalization():
    source = Path('strategies/netting_service.py').read_text()
    call = source.split('quantity = self.native.netting_quantity(', 1)[1].split('if quantity.get', 1)[0]
    assert "q_eff=output['q_eff']" in call
    assert 'normalization=self.normalization' not in call
