from math import isclose, log2

import pytest

from packloop.flow import sample_run, replay
from packloop.material_receipt.contracts import MaterialFunnel
from packloop.material_receipt.metrics import (annotation_book,consolidate,label_queue,prefix,
                                                range_metrics,switch_verdict,version_gap)
from packloop.material_receipt.service import aggregate,evaluate_results,judgments,measure,review_versions
from packloop.settings import source_records,case_records


def gap_point(production,baseline,grades,count,valid=None):
    return version_gap(production,baseline,grades,count,valid)


def test_empty_truth_kept_as_separate_slice():
    # TRAP-43
    empty=measure(['x'],['z'],judgments('无正例',{'x':0}),2)
    assert empty['nDCG'] is None
    assert empty['status']=='无正例'
    report=aggregate([empty])
    assert report['empty_truth']==1
    assert report['averages']['recall'] is None


def test_ndcg_matches_manual_metric():
    score=measure(['b','a'],['a','b'],judgments('参考',{'a':3,'b':1}),2)
    assert isclose(score['nDCG'],(1+7/log2(3))/(7+1/log2(3)))
    assert score['baseline_nDCG']==1
    assert score['precision']==1


def test_deduplication_does_not_consume_cutoff():
    result=measure(['x','x','y'],[],judgments('重复召回',{'x':2,'y':2}),2)
    assert result['recall']==1.0
    assert result['nDCG']==1.0


def test_funnel_conserves_recalled_candidates():
    receipt=sample_run('primary').receipt(); audit=receipt['audit']; counts=audit['counts']
    assert counts['recalled']==counts['admitted']+len(receipt['rejections'])
    assert counts['shown']+audit['not_shown']==counts['admitted']
    assert sum(audit['first_causes'].values())==len(receipt['rejections'])
    assert audit['selection_order']==[v['id'] for v in receipt['results']]


def test_funnel_rejects_impossible_progression():
    with pytest.raises(ValueError,match='守恒'):
        MaterialFunnel(10,4,5,3,0).verify()


def test_batch_does_not_change_short_request():
    # TRAP-53
    cases=case_records(); history=source_records()
    individual=replay(cases[:1],history)
    together=replay(cases[::-1],history)
    assert individual['per_case'][0]==together['per_case'][-1]
    assert individual['funnel_by_case']['primary']==together['funnel_by_case']['primary']


def test_empty_inventory_is_explicit():
    receipt=run_search(case_records()[0]['request'],[]).receipt()
    assert receipt['audit']['status']=='快照为空'
    assert receipt['audit']['counts']['available']==0
    assert receipt['results']==[]

from packloop.flow import run_search


def test_invalidated_batch_dropped_from_both_versions_and_positives():
    # Upstream stock update retires a batch: it must leave both ranks and stop
    # counting as a positive, without a zero standing in for it.
    grades={'a':3,'dead':3}
    verdict=switch_verdict(['a','dead'],['dead','a'],grades,5,valid={'a'})
    assert verdict['production']['shown']==['a']
    assert verdict['baseline']['shown']==['a']
    assert verdict['invalidated']==['dead']
    assert verdict['verdict']=='两版持平'
    assert all('dead' not in (entry['production']['shown']+entry['baseline']['shown']) for entry in [verdict])


def test_invalidated_only_positive_leaves_no_positive_slice():
    # If the only positive is retired upstream, the case is "无正例", not a
    # zero-scored positive that drags both versions down.
    grades={'dead':3}
    verdict=switch_verdict(['dead','a'],['a','dead'],grades,5,valid={'a'})
    assert verdict['verdict']=='无正例'
    assert verdict['switch_permitted'] is False
    assert verdict['production']['shown']==['a']
    assert verdict['baseline']['shown']==['a']


def test_prefix_collapses_after_invalidation():
    assert prefix(['a','dead','b'],2,{'a','b'})==['a','b']
    assert prefix(['a','a','b'],2)==['a','b']


def test_unjudged_never_scored_as_zero():
    # A single unknown at rank 1 differs from a judged 0 at rank 1.
    judged_zero=range_metrics(['x','a'],{'x':0,'a':2},2)
    unknown=range_metrics(['x','a'],{'a':2},2)
    assert judged_zero['dcg_low']==judged_zero['dcg_high']
    assert unknown['dcg_low']<unknown['dcg_high']
    assert unknown['judged']==1 and unknown['unjudged']==1


def test_switch_blocked_while_unknown_can_flip():
    # One unjudged batch sits at rank 1 in production but rank 2 in baseline:
    # its label alone can move the gap across zero.
    verdict=switch_verdict(['x','a'],['a','x'],{'a':2},5)
    assert verdict['verdict']=='待补标'
    assert verdict['switch_permitted'] is False
    assert verdict['delta_low']<0<verdict['delta_high']
    assert verdict['verdict']!='生产版胜出'


def test_switch_allowed_when_unknown_cannot_lose():
    # Unjudged batch sits below both judged ones; it cannot overturn the lead.
    verdict=switch_verdict(['a','x'],['x','a'],{'a':3},5)
    assert verdict['verdict']=='待补标'
    assert verdict['delta_high']>0
    # Once backfilled as a positive, the lead holds despite it sitting lower.
    verdict=switch_verdict(['a','x'],['x','a'],{'a':3,'x':1},5)
    assert verdict['verdict']=='生产版胜出'
    assert verdict['switch_permitted'] is True


def test_switch_blocked_when_unknown_only_in_baseline_can_win():
    # Production leads with judged positives; the baseline also surfaces an
    # unjudged batch that could itself be a top positive and close the gap.
    verdict=switch_verdict(['a'],['x','a'],{'a':2},5)
    assert verdict['verdict']=='待补标'
    assert verdict['delta_low']<0<verdict['delta_high']
    assert verdict['label_queue'][0]['id']=='x'
    assert verdict['label_queue'][0]['direction']=='favours_baseline'


def test_backfill_priority_names_pivotal_batch():
    queue,priority=label_queue(['x','y','a'],['a','x','y'],{'a':2},5,budget=1)
    assert [entry['id'] for entry in priority]==['x']
    assert priority[0]['pivotal'] is True


def test_late_annotation_does_not_rewrite_verdict():
    decision='2026-11-29T11:00:00+08:00'
    early={'id':'x','grade':3,'received_at':'2026-11-29T10:00:00+08:00'}
    late={'id':'x','grade':0,'received_at':'2026-11-29T12:00:00+08:00'}
    only_early=annotation_book([early],decision)
    with_late=annotation_book([early,late],decision)
    assert only_early['grades']==with_late['grades']=={'x':3}
    assert with_late['late']==[{'id':'x','grade':0,'received_at':'2026-11-29T04:00:00+00:00'}]


def test_same_instant_conflicting_annotations_dropped():
    stamp='2026-11-29T10:00:00+08:00'
    book=annotation_book([{'id':'x','grade':0,'received_at':stamp},{'id':'x','grade':3,'received_at':stamp}])
    assert book['grades']=={}
    assert book['disputed']==['x']


def test_annotations_are_versioned_by_arrival():
    decision='2026-11-29T11:00:00+08:00'
    book=annotation_book([{'id':'x','grade':1,'received_at':'2026-11-29T09:00:00+08:00'},
                          {'id':'x','grade':2,'received_at':'2026-11-29T10:30:00+08:00'}],decision)
    assert book['grades']=={'x':2}


def test_consolidate_gates_on_all_cases():
    base=dict(verdict='生产版胜出',switch_permitted=True)
    assert consolidate([base,base])['conclusion']=='准予换版'
    assert consolidate([base,dict(verdict='待补标',switch_permitted=False)])['conclusion']=='补标后再议'
    assert consolidate([base,dict(verdict='基线版胜出',switch_permitted=False)])['conclusion']=='不予换版'
    assert consolidate([dict(verdict='两版持平',switch_permitted=False)])['conclusion']=='维持现版'
    assert consolidate([base,dict(verdict='无正例',switch_permitted=False)])['conclusion']=='准予换版'
    assert consolidate([dict(verdict='无正例',switch_permitted=False)])['conclusion']=='无法判定'


def test_review_versions_keeps_shift_cutoff_snapshot():
    kwargs=dict(annotations=[{'id':'S-8','grade':0,'received_at':'2026-11-29T12:30:00+08:00'}],
                decision_at='2026-11-29T11:00:00+08:00')
    first=review_versions(case_records(),source_records(),5,**kwargs)
    replay_late=review_versions(case_records(),source_records(),5,
                  annotations=[{'id':'S-8','grade':3,'received_at':'2026-11-29T19:00:00+08:00'}],
                  decision_at='2026-11-29T11:00:00+08:00')
    assert first['conclusion']==replay_late['conclusion']=='维持现版'
    assert first['switch_permitted'] is False
    assert [entry['id'] for entry in replay_late['late_annotations']]==['S-8']
