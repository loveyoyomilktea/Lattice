"""Client refuses partial, corrupt or cross-snapshot status evidence."""
import pytest
from tools.runtime_universe_command import assemble_status_pages


def test_status_pages_require_exact_snapshot_count_and_unique_members():
    pages = [dict(status_contract='STATUS_V2', snapshot_id='same', page=i, page_count=2,
                  member_count=2, complete=False, members={s: {'state':'Active'}},
                  universe_version=4, captured_at_ns=1) for i,s in enumerate(['ETHUSDT','SPYUSDT'])]
    assert set(assemble_status_pages(pages)['members']) == {'ETHUSDT','SPYUSDT'}
    with pytest.raises(ValueError): assemble_status_pages(pages[:1])
    pages[1]['snapshot_id'] = 'other'
    with pytest.raises(ValueError): assemble_status_pages(pages)


def test_diagnostic_reassembly_checks_digest_and_encoding(monkeypatch, tmp_path):
    import base64, hashlib, json
    import tools.runtime_universe_command as client
    raw=json.dumps({'detail':'x'*100000}).encode()
    chunks=[raw[:50000],raw[50000:]]
    replies=[dict(snapshot_id='fixed',page=i,page_count=2,encoding='base64',
        sha256=hashlib.sha256(raw).hexdigest(),chunk=base64.b64encode(c).decode()) for i,c in enumerate(chunks)]
    monkeypatch.setattr(client,'send_command',lambda *a,**kw:replies[kw.get('page',0)])
    assert client.read_status(tmp_path/'ignored',diagnostic='ETHUSDT')['detail']=='x'*100000
    replies[1]['sha256']='wrong'
    with pytest.raises(ValueError,match='mixed'):
        client.read_status(tmp_path/'ignored',diagnostic='ETHUSDT')
