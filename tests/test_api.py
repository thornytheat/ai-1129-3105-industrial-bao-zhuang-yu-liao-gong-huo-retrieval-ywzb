from fastapi.testclient import TestClient

from packloop.api import app
from packloop.settings import case_records

client=TestClient(app)


def test_openapi_document_exposes_business_domains():
    routes=client.get('/openapi.json').json()['paths']
    assert {'/api/v1/blank_spec', '/api/v1/stock_manifest', '/api/v1/sheet_neighbors', '/api/v1/flute_direction', '/api/v1/cut_yield', '/api/v1/material_receipt'}<=routes.keys()
    assert client.get('/docs').status_code==200


def test_case_and_post_serve_same_receipt():
    sample=client.get('/api/v1/cases/primary/result')
    actual=client.post('/api/v1/search',json=case_records()[0]['request'])
    assert sample.status_code==actual.status_code==200
    assert sample.json()==actual.json()
    assert sample.json()['results']


def test_typed_error_is_http_422():
    payload=case_records()[0]['request'].copy(); payload['criteria']={}
    response=client.post('/api/v1/search',json=payload)
    assert response.status_code==422
    assert response.json()['code']=='REQUEST_INVALID'
    assert set(response.json()['fields'])=={'aligned', 'deadline', 'grade', 'height', 'units', 'width'}


def test_unknown_case_returns_404():
    response=client.get('/api/v1/cases/unknown/result')
    assert response.status_code==404


def test_evaluate_keeps_empty_truth_count():
    response=client.get('/api/v1/evaluate?cutoff=2')
    assert response.status_code==200
    assert response.json()['cases']==3
    assert response.json()['empty_truth']==1


def test_version_gate_endpoint_reports_switch_decision():
    response=client.post('/api/v1/version_review?decision_at=2026-11-29T11:00:00%2B08:00',
                         json=[{'id':'S-8','grade':0,'received_at':'2026-11-29T12:30:00+08:00'}])
    assert response.status_code==200
    body=response.json()
    assert body['switch_permitted'] is False
    assert [entry['id'] for entry in body['late_annotations']]==['S-8']


def test_evaluate_can_embed_version_review():
    response=client.get('/api/v1/evaluate?version=true')
    assert response.status_code==200
    assert 'version_review' in response.json()


def test_version_gate_rejects_bad_timestamp():
    response=client.post('/api/v1/version_review?decision_at=not-a-time',json=[])
    assert response.status_code==422


def test_version_gate_drops_invalidated_batch_from_both_versions():
    response=client.post('/api/v1/version_review?invalid=S-8&decision_at=2026-11-29T11%3A00%3A00%2B08%3A00',json=[])
    assert response.status_code==200
    body=response.json()
    assert 'S-8' in body['invalidated']
    for case in body['per_case']:
        assert 'S-8' not in case['production']['shown']
        assert 'S-8' not in case['baseline']['shown']
