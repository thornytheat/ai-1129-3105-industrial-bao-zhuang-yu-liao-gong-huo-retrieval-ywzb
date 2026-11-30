from collections import defaultdict
from datetime import datetime, timezone
from math import fsum, log2

from ..blank_spec.parsing import instant
from .contracts import Judgment

MAX_GRADE=3
MAX_GAIN=(1<<MAX_GRADE)-1
_MIN_STAMP=datetime.min.replace(tzinfo=timezone.utc)


def gain(grade):
    return (1<<grade)-1


def clock(value):
    if value is None:
        return _MIN_STAMP
    if isinstance(value,datetime):
        if value.tzinfo is None:
            raise ValueError('标注时间必须含时区')
        return value.astimezone(timezone.utc)
    return instant(value)


def allowed_set(valid):
    return None if valid is None else set(valid)


def judgments(label, ratings):
    if not isinstance(ratings,dict):
        raise ValueError('缺少评审标注映射')
    mapped={}
    for identifier,tier in ratings.items():
        if type(tier) is not int or tier not in range(MAX_GRADE+1):
            raise ValueError('相关性等级非法')
        mapped[identifier]=tier
    return Judgment(mapped,label)


def visible(grades,permit):
    return {key:grade for key,grade in grades.items() if permit is None or key in permit}


def prefix(rows,count,valid=None):
    """Deduplicate, drop upstream-invalidated batches, then cut.

    A repeated or invalidated row never consumes a rank slot: the surviving
    list collapses instead of leaving a hole. This keeps both ranking versions
    judged over the same live population.
    """
    if count<1:
        raise ValueError('评估长度应大于零')
    permit=allowed_set(valid)
    visited=set()
    output=[]
    for key in rows:
        if key in visited:
            continue
        if permit is not None and key not in permit:
            continue
        visited.add(key)
        output.append(key)
        if len(output)==count:
            break
    return output


def discount(labels):
    gains=[gain(value) for value in labels]
    return fsum(label/log2(slot) for slot,label in enumerate(gains,2))


def slot_weights(shown):
    return {key:1/log2(slot) for slot,key in enumerate(shown,2)}


def range_metrics(shown,grades,count,permit=None):
    """DCG bracket for one ranking version without zero-filling unknowns.

    ``dcg_low``/``dcg_high`` bracket every possible completion of the unjudged
    batches (grade 0 and the maximum grade 3). ``nDCG`` is normalized by the
    judged positives and equal to the lower bound, so a missing label is never
    silently scored as zero. ``permit`` filters the positive pool so an
    upstream-invalidated batch cannot prop up the ideal denominator.
    """
    weights=slot_weights(shown)
    known={key:grades[key] for key in shown if key in grades}
    unknown=[key for key in shown if key not in grades]
    dcg_low=fsum(gain(grade)*weights[key] for key,grade in known.items())
    dcg_high=dcg_low+fsum(MAX_GAIN*weights[key] for key in unknown)
    positives=[grade for grade in visible(grades,permit).values() if grade>0]
    floor=discount(sorted(positives,reverse=True)[:count])
    return dict(shown=shown,judged=len(known),unjudged=len(unknown),
                dcg_low=dcg_low,dcg_high=dcg_high,
                nDCG=dcg_low/floor if floor else None)


def version_gap(production,baseline,grades,count,valid=None):
    """Bracket ``DCG(production) - DCG(baseline)`` over unjudged completions.

    Known labels fix the base delta. Each unjudged batch contributes a
    coefficient ``c`` per grade point; since a gain lies in {0,1,3,7}, its
    worst case is ``min(0,7c)`` and its best case ``max(0,7c)``. If the bracket
    never touches zero, no scoring of the unjudged batches can flip the winner.
    """
    permit=allowed_set(valid)
    production_list=prefix(production,count,permit)
    baseline_list=prefix(baseline,count,permit)
    known=visible(grades,permit)
    production_weights=slot_weights(production_list)
    baseline_weights=slot_weights(baseline_list)
    base=fsum(gain(grade)*(production_weights.get(key,0)-baseline_weights.get(key,0)) for key,grade in known.items())
    unknown={key for key in set(production_list)|set(baseline_list) if key not in known}
    coefficients={key:production_weights.get(key,0)-baseline_weights.get(key,0) for key in unknown}
    low=base+fsum(min(0,MAX_GAIN*value) for value in coefficients.values())
    high=base+fsum(max(0,MAX_GAIN*value) for value in coefficients.values())
    return dict(low=low,high=high,known=base,coefficients=coefficients,
                production=production_list,baseline=baseline_list,
                production_weights=production_weights,baseline_weights=baseline_weights)


def label_queue(production,baseline,grades,count,valid=None,budget=None):
    """Order unjudged batches by how much their label can move the verdict.

    ``impact`` is the widest grade swing (0..3) the batch can exert on the
    version gap; ``pivotal`` marks a batch large enough to reach the losing
    side on its own, so the crew labels those first. A batch that sits at the
    same rank in both versions cannot move the gap and is not queued.
    """
    gaps=version_gap(production,baseline,grades,count,valid)
    queue=backfill_queue(gaps)
    return queue,order_queue(queue,budget)


def backfill_queue(gaps):
    """Build the per-case label queue from a ``version_gap`` result."""
    low=gaps['low']; high=gaps['high']
    queue=[]
    for key,value in gaps['coefficients'].items():
        if value==0:
            continue
        swing_low=min(0,MAX_GAIN*value); swing_high=max(0,MAX_GAIN*value)
        pivotal=(high>0 and low<=0 and MAX_GAIN*value>-low) or (low<0 and high>=0 and -MAX_GAIN*value>high)
        in_production=next((slot for slot,item in enumerate(gaps['production'],1) if item==key),None)
        in_baseline=next((slot for slot,item in enumerate(gaps['baseline'],1) if item==key),None)
        queue.append(dict(id=key,impact=MAX_GAIN*abs(value),pivotal=pivotal,
                          direction='favours_production' if value>0 else 'favours_baseline',
                          position_production=in_production,position_baseline=in_baseline,
                          swing=[swing_low,swing_high]))
    queue.sort(key=lambda entry:(-entry['pivotal'],-entry['impact'],entry['id']))
    return queue


def order_queue(queue,budget=None):
    """Apply the shift-time backfill budget without changing the verdict."""
    return queue if budget is None else queue[:max(0,budget)]


def switch_verdict(production,baseline,grades,count,valid=None,budget=None):
    """Decide whether the new ranking version may replace the incumbent.

    Only a bracket that stays positive under every unjudged completion
    permits a switch. A tie is treated as "no demonstrated gain" and keeps the
    current version; a bracket that straddles zero is "needs backfill" and names
    the batches to label first, in priority order.
    """
    if count<1:
        raise ValueError('评估长度应大于零')
    permit=allowed_set(valid)
    production_side=range_metrics(prefix(production,count,permit),visible(grades,permit),count,permit)
    baseline_side=range_metrics(prefix(baseline,count,permit),visible(grades,permit),count,permit)
    gaps=version_gap(production,baseline,grades,count,permit)
    queue,priority=label_queue(production,baseline,grades,count,permit,budget)
    positives=sum(grade>0 for grade in visible(grades,permit).values())
    if not positives:
        verdict='无正例'; winner=None; permitted=False
    elif gaps['low']>0 and gaps['high']>0:
        verdict='生产版胜出'; winner='production'; permitted=True
    elif gaps['low']<0 and gaps['high']<0:
        verdict='基线版胜出'; winner='baseline'; permitted=False
    elif gaps['low']==0 and gaps['high']==0:
        verdict='两版持平'; winner=None; permitted=False
    else:
        verdict='待补标'; winner=None; permitted=False
    invalidated=sorted(key for key in set(production)|set(baseline)|set(grades) if permit is not None and key not in permit)
    return dict(verdict=verdict,winner=winner,switch_permitted=permitted,
                delta_low=gaps['low'],delta_high=gaps['high'],delta_known=gaps['known'],
                production=production_side,baseline=baseline_side,
                label_queue=queue,priority=priority,
                invalidated=invalidated,unjudged=len(queue))


def consolidate(review):
    """Fold per-case verdicts into one shift-change conclusion.

    A switch needs at least one case where production wins and no case that
    needs backfill or where the baseline wins. Cases with no positives are
    ignored, and a set of ties alone keeps the incumbent.
    """
    outcomes=[entry.get('verdict') for entry in review if entry.get('verdict')]
    if not outcomes:
        return dict(conclusion='无法判定',switch_permitted=False,cases={})
    counts=defaultdict(int)
    for verdict in outcomes:
        counts[verdict]+=1
    viable='生产版胜出' in counts
    if counts['待补标']:
        conclusion='补标后再议'; permitted=False
    elif counts['基线版胜出']:
        conclusion='不予换版'; permitted=False
    elif viable:
        conclusion='准予换版'; permitted=True
    elif counts['两版持平']:
        conclusion='维持现版'; permitted=False
    else:
        conclusion='无法判定'; permitted=False
    return dict(conclusion=conclusion,switch_permitted=permitted,cases=dict(counts))


def annotation_book(records,decision_at=None):
    """Fold annotation arrivals into the grade book visible at ``decision_at``.

    Only records that arrived at or before the shift decision are folded in;
    late arrivals are audited separately and never rewrite the recorded
    conclusion. A record without an arrival time counts as long available.
    Conflicting grades stamped at the same instant are dropped so they cannot
    silently pick a side.
    """
    if not isinstance(records,(list,tuple)):
        raise ValueError('标注记录应为列表')
    cutoff=None if decision_at is None else clock(decision_at)
    buckets=defaultdict(list); late=[]
    for order,item in enumerate(records):
        if not isinstance(item,dict):
            raise ValueError('标注记录应为对象')
        key=item.get('id')
        if not isinstance(key,str) or not key.strip():
            raise ValueError('标注记录缺少批次标识')
        grade=item.get('grade')
        if type(grade) is not int or grade not in range(MAX_GRADE+1):
            raise ValueError('相关性等级非法')
        arrival=clock(item.get('received_at',item.get('annotated_at')))
        if cutoff is not None and arrival>cutoff:
            late.append({'id':key,'grade':grade,'received_at':arrival.isoformat()})
            continue
        buckets[key].append((arrival,order,grade))
    grades={}; disputed=[]
    for key,items in buckets.items():
        newest=max(item[0] for item in items)
        chosen=[item for item in items if item[0]==newest]
        if len({item[2] for item in chosen})>1:
            disputed.append(key)
            continue
        grades[key]=chosen[-1][2]
    return dict(grades=grades,late=late,disputed=disputed)


def measure(production,baseline,judgment,top_k,valid=None):
    first=prefix(production,top_k,valid)
    raw=visible(judgment.graded,valid)
    positive_count=sum(tier>0 for tier in raw.values())
    result=dict(case=judgment.label,status='无正例',unjudged=sum(value not in raw for value in first),
                nDCG=None,baseline_nDCG=None,recall=None,precision=None)
    if positive_count:
        ideal=discount(sorted(raw.values(),reverse=True)[:top_k])
        labels=[raw.get(supply_quote,0) for supply_quote in first]
        detected=sum(level>0 for level in labels)
        comparison=[raw.get(supply_quote,0) for supply_quote in prefix(baseline,top_k,valid)]
        result.update(status='已评估',nDCG=discount(labels)/ideal,baseline_nDCG=discount(comparison)/ideal,
                      recall=detected/positive_count,precision=detected/len(labels) if labels else 0.0)
    else:
        result['unjudged']=len(first)
    return result


def aggregate(review):
    n=sum(entry['nDCG'] is not None for entry in review)
    global_scores={}
    for kind in ('nDCG','baseline_nDCG','recall','precision'):
        selected=[score[kind] for score in review if score[kind] is not None]
        global_scores[kind]=fsum(selected)/n if n else None
    return dict(cases=len(review),judged=n,empty_truth=len(review)-n,averages=global_scores,per_case=review)
