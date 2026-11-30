from collections import Counter, defaultdict
from dataclasses import replace
from math import isfinite
from .contracts import CutOffer,Selection
from .scoring import utility,postprocess

BUSINESS_MIX=0.86
REPEAT_COST=0.075


def scored(flute_check,request):
    quality,why=utility(flute_check.business_row,request.cut_dimensions,flute_check.evidence)
    if not isfinite(quality) or not 0<=quality<=1+1e-10:
        raise ValueError('非法排序信号')
    confidence=flute_check.relevance
    return CutOffer(key=flute_check.key,title=flute_check.title,group=flute_check.group,revision=flute_check.revision,
                  score=confidence+BUSINESS_MIX*(quality-confidence),original_score=confidence,
                  utility=quality,evidence=flute_check.evidence|why)


def effective(sheet_option,left):
    repeats=left[sheet_option.group]
    return sheet_option.score/(1+REPEAT_COST*repeats)


def select(request,eligible):
    feeders=defaultdict(list)
    for valid in eligible.admitted:
        option=scored(valid,request)
        feeders[option.group].append(option)
    for paper_supplier in feeders.values():
        paper_supplier.sort(key=lambda option:(-option.score,-option.utility,option.key),reverse=True)
    # Sources yield their local frontier. The source penalty is shared by its entire queue.
    exposed=Counter(); shortlist=[]
    while feeders:
        source=min(feeders,key=lambda paper_supplier:(-effective(feeders[paper_supplier][-1],exposed),-feeders[paper_supplier][-1].utility,feeders[paper_supplier][-1].key))
        choice=feeders[source].pop()
        board=replace(choice,score=effective(choice,exposed),evidence=dict(choice.evidence,same_source_before=exposed[source]))
        shortlist.append(board)
        exposed[source]+=1
        if not feeders[source]:
            del feeders[source]
    count=request.top_k
    picked=tuple(shortlist[:count])
    return Selection(picked,tuple(shortlist[count:]),postprocess(picked,request.cut_dimensions))


def text_baseline(admission,signals,cutoff):
    authorized={board.key for board in admission.admitted}
    source=signals.channels.get('text',())
    return list(key for key in source if key in authorized)[:cutoff]

TRADEOFF_FIELDS = (('unused_blanks', 'spare_blanks'), ('landed_price', 'quote_currency_yuan'))


def shortlist_tradeoffs(selection):
    cards=[]
    offering=selection.ordered
    for idea in offering:
        entry={'candidate':idea.key,'group':idea.group}
        for key, label in TRADEOFF_FIELDS:
            entry[label]=idea.evidence[key]
        entry['rank_score']=round(idea.score,6)
        entry['business_weight']=round(idea.utility,6)
        cards.append(entry)
    if not offering:
        return {'leading':None,'score_margin':None,'review_options':[]}
    lead,*remaining=offering
    margin=max(0,lead.score-remaining[0].score) if remaining else None
    return {'leading':lead.key,'score_margin':round(margin,6) if margin is not None else None,
            'review_options':cards,'fallback_sources':sorted({supply_quote.group for supply_quote in remaining if supply_quote.group!=lead.group})}
