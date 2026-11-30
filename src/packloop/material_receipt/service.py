from collections import Counter
from dataclasses import asdict
from hashlib import blake2b
from json import dumps
from .contracts import MaterialFunnel
from .metrics import aggregate,annotation_book,clock,consolidate,judgments,measure,switch_verdict


def decision_keys(eligible):
    candidates=Counter(x.key for x in eligible.admitted)+Counter(x.key for x in eligible.rejected)
    if any(value!=1 for value in candidates.values()):
        raise ValueError('存在重复复核记录')
    return candidates


def trace(order,view,fusion,review,final):
    tally=MaterialFunnel(len(view.rows),len(fusion.results),len(review.admitted),len(final.ordered),len(view.isolated))
    tally.verify()
    if decision_keys(review)!=Counter(entry.key for entry in fusion.results):
        raise ValueError('裁决与召回不一致')
    picked=tuple(entry.key for entry in final.ordered)
    ordering=Counter(picked)+Counter(entry.key for entry in final.alternatives)
    if ordering!=Counter(entry.key for entry in review.admitted):
        raise ValueError('排名与放行集不一致')
    violations=Counter(supply_quote.reasons[0] for supply_quote in review.rejected)
    data=dict(source=view.stamp,when=order.as_of.isoformat(),query=order.text,cut_dimensions=order.cut_dimensions,accepted=picked,limit=order.top_k)
    serial=blake2b(dumps(data,ensure_ascii=False,sort_keys=True).encode(),digest_size=8).hexdigest()
    return dict({'material_pick_id':serial},status=tally.status,counts=asdict(tally),first_causes=dict(violations),
                not_recalled=tally.available-tally.recalled,not_shown=len(final.alternatives),selection_order=list(picked),snapshot_stamp=view.stamp)


def evaluate_results(searches,fixtures,limit,valid=None,decision_at=None):
    labels=[judgments(entry['label'],entry['judgments']) for entry in fixtures]
    receipts=(searches[fixture['key']] for fixture in fixtures)
    def evaluate(receipt,gold,key):
        shown=list(map(lambda entry:entry['id'],receipt['results']))
        narrow=None if valid is None else valid.get(key)
        return measure(shown,receipt['baseline'],gold,limit,narrow)
    return aggregate([evaluate(run,gold,fittest['key']) for run,gold,fittest in zip(receipts,labels,fixtures)])


def review_versions(cases,history=None,cutoff=5,annotations=None,valid=None,decision_at=None,budget=None,receipts=None):
    """Combine both ranking versions and the annotation book into a verdict.

    ``history`` supplies the upstream snapshot; a batch no longer live at a
    case's ``as_of`` is dropped from *both* versions' ranks and from the judged
    positives. ``annotations`` are time-stamped records folded into the book
    visible at ``decision_at`` (by default the latest case's ``as_of``, i.e. the
    shift decision); later arrivals are audited but never rewrite the recorded
    conclusion. The release gate is the per-case DCG-gap bracket: the new
    version may replace the incumbent only when that gap stays positive for
    every possible completion of the unjudged batches.
    """
    from ..flow import run_search  # local import avoids a circular module load
    from ..settings import source_records
    from ..stock_manifest.service import snapshot
    from ..blank_spec.service import parse
    history_records=source_records() if history is None else history
    if cutoff not in range(1,31):
        raise ValueError('评估长度应大于零')
    if decision_at is None and cases:
        decision_at=max(clock(doc['request']['as_of']) for doc in cases).isoformat()
    decision_clock=None if decision_at is None else clock(decision_at)
    active_cases=[]; receipts=dict(receipts or {})
    for doc in cases:
        if decision_clock is not None and clock(doc['request']['as_of'])>decision_clock:
            continue
        active_cases.append(doc)
        if doc['key'] not in receipts:
            receipts[doc['key']]=run_search(doc['request'],history_records).receipt()
    book=annotation_book(annotations or (),decision_at)
    live_by_case={doc['key']:{row.key for row in snapshot(history_records,parse(doc['request']).as_of).rows} for doc in active_cases}
    if valid is None:
        rows_by_case=dict(live_by_case)
    elif isinstance(valid,dict):
        rows_by_case={key:(None if value is None else set(value)) for key,value in valid.items() if key in receipts}
        for key in receipts:
            rows_by_case.setdefault(key,None)
    else:
        # A flat set is only a "drop these" list; everything else live at the
        # case's snapshot stays in play so the two versions share a population.
        rows_by_case={key:live_by_case.get(key,set())-set(valid) for key in receipts}
    version_cases=[]
    for doc in active_cases:
        key=doc['key']; receipt=receipts[key]; living=rows_by_case.get(key)
        book_grades={candidate:book['grades'][candidate] for candidate in book['grades'] if living is None or candidate in living}
        # The live annotation book covers any re-annotated batch; the static
        # fixture seeds batches that have not been annotated yet.
        seeded=dict(doc.get('judgments') or {})
        seeded.update(book_grades)
        sorted_by_rank=[entry['id'] for entry in receipt['results']+receipt['alternatives']]
        side=switch_verdict(sorted_by_rank,receipt['baseline'],seeded,cutoff,valid=living,budget=budget)
        side.update(case=doc['label'],key=key)
        version_cases.append(side)
    report=consolidate(version_cases)
    invalidated=sorted({key for case in version_cases for key in case['invalidated']})
    metrics=evaluate_results(receipts,active_cases,cutoff,valid=rows_by_case,decision_at=decision_at)
    return dict(report,cutoff=cutoff,decision_at=None if decision_at is None else clock(decision_at).isoformat(),
                late_annotations=book['late'],disputed_annotations=book['disputed'],
                annotated=book['grades'],invalidated=invalidated,per_case=version_cases,
                metrics=metrics)
