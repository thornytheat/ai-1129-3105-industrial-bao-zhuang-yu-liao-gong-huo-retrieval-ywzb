from ..blank_spec.service import tokenize
from collections import Counter
from math import log1p,sqrt


def lexical(request, records):
    if not request.terms:
        return {}
    documents={record.key:Counter(span.term for span in tokenize(record.index_text+' '+record.title)) for record in records}
    document_frequency=Counter(term for document in documents.values() for term in document)
    count=len(documents)
    idf={term:1+log1p(count/(1+df)) for term,df in document_frequency.items()}
    query=Counter(span.term for span in request.terms)
    vector={term:(1+log1p(tf))*idf.get(term,1) for term,tf in query.items()}
    norm=sqrt(sum(x*x for x in vector.values()))
    scores={}
    for key,terms in documents.items():
        other={term:(1+log1p(tf))*idf[term] for term,tf in terms.items()}
        numer=sum(vector[term]*other[term] for term in sorted(vector.keys()&other.keys()))
        if numer:
            scores[key]=numer/(norm*sqrt(sum(x*x for x in other.values())))
    return scores


def cut_fit(span, dimension, kerf):
    if min(span,dimension)<=0 or kerf<0:
        return 0
    return max(0,(span+kerf)//(dimension+kerf))


def cutting_plan(sheet, request):
    cut_options = []
    for rotated,width,height in ((False,request['width'],request['height']),(True,request['height'],request['width'])):
        if request['aligned'] and sheet['grain']!=('h' if rotated else 'w'):
            continue
        across = cut_fit(sheet['w'],width,sheet['kerf'])
        down = cut_fit(sheet['h'],height,sheet['kerf'])
        cut_options.append((across*down,not rotated,across,down))
    return max(cut_options,default=(0,True,0,0))


def signal(board, request, world):
    per_sheet,natural,across,down = cutting_plan(board,request)
    sheet_area = board['w']*board['h']
    yield_fraction = per_sheet*request['width']*request['height']/max(1,sheet_area)
    return yield_fraction+(board['grade']>=request['grade']), {'per_sheet':per_sheet,'rotated':not natural,
           'across':across,'down':down,'yield_fraction':yield_fraction}
