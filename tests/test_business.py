from copy import deepcopy

import pytest

from packloop.flow import sample_run,run_search
from packloop.settings import case_records,source_records
from packloop.sheet_neighbors.matching import cut_fit, cutting_plan


def test_business_counterexample():
    assert cut_fit(191,95,2)==1
    assert cut_fit(192,95,2)==2
    sheet={'w':180,'h':310,'kerf':0,'grain':'h'}
    order={'width':150,'height':300,'aligned':True}
    assert cutting_plan(sheet,order)==(0,False,0,2)
    assert cutting_plan(sheet,{**order,'aligned':False})[0]==1


def test_secondary_case_retrieves_alternative():
    receipt=sample_run('secondary').receipt()
    assert 'S-5' in receipt['audit']['selection_order']
    assert receipt['audit']['status']=='可复核'


def test_primary_has_explainable_rejection():
    receipt=sample_run('primary').receipt()
    reason='箱片无法完整下料'
    assert any(reason in item['reasons'] for item in receipt['rejections'])


def test_future_payload_cannot_change_current_business_result():
    events=source_records(); request=case_records()[0]['request']
    adjusted=deepcopy(events)
    for row in adjusted:
        if row.get('future_fixture'):
            row['facts']={}
            row['title']='尚未公布的替换记录'
    assert run_search(request,events).receipt()==run_search(request,adjusted).receipt()


def test_all_review_cases_produce_stable_outputs():
    for entry in case_records():
        initial=run_search(entry['request'],source_records()).receipt()
        flipped=run_search(entry['request'],source_records()[::-1]).receipt()
        assert initial==flipped
