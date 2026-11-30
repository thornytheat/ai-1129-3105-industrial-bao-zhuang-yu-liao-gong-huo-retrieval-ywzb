from dataclasses import dataclass

from .blank_spec.service import parse,describe_request
from .stock_manifest.service import snapshot,snapshot_receipt
from .sheet_neighbors.service import retrieve
from .flute_direction.service import assess,review_matrix
from .cut_yield.service import select,shortlist_tradeoffs,text_baseline
from .material_receipt.service import trace,evaluate_results,review_versions
from .settings import case_records,source_records


@dataclass(frozen=True)
class ReplaySession:
    request: object
    view: object
    recall: object
    eligibility: object
    selection: object

    def receipt(self):
        delivery=self.selection.as_receipt()
        delivery.update(audit=trace(self.request,self.view,self.recall,self.eligibility,self.selection),
                        rejections=[row.as_receipt() for row in self.eligibility.rejected],
                        review_by_dimension=review_matrix(self.eligibility),tradeoffs=shortlist_tradeoffs(self.selection),
                        baseline=text_baseline(self.eligibility,self.recall,self.request.top_k))
        return delivery

    def stage(self, label):
        match label:
            case 'request':
                return describe_request(self.request)
            case 'snapshot':
                return snapshot_receipt(self.view)
            case 'recall':
                return self.recall.as_receipt()
            case 'eligibility':
                return self.eligibility.as_receipt()
            case 'ranking':
                return self.selection.as_receipt()
            case 'audit':
                return self.receipt()
        raise KeyError(label)


def run_search(document,history):
    query=parse(document)
    at=snapshot(history,query.as_of)
    suggested=retrieve(query,at)
    checked=assess(query,at,suggested)
    ruling=select(query,checked)
    return ReplaySession(query,at,suggested,checked,ruling)


def replay(documents,events,cutoff=5,annotations=None,decision_at=None,valid=None,budget=None,version=False):
    if len(documents)>60 or cutoff not in range(1,31):
        raise ValueError('回放规模超出工作单限制')
    per_case_valid=None
    if valid is not None:
        per_case_valid=valid if isinstance(valid,dict) else {doc['key']:valid for doc in documents}
    archive={}
    for doc in documents:
        tryout=doc['request']|{'top_k':cutoff}
        archive[doc['key']]=run_search(tryout,events).receipt()
    # When the caller declares upstream-invalidated batches, both versions and
    # the point metrics must agree on dropping them.
    comparison=evaluate_results(archive,documents,cutoff,valid=per_case_valid)
    report=comparison|dict(cutoff=cutoff,funnel_by_case={key:answer['audit']['counts'] for key,answer in archive.items()})
    if version or annotations is not None or valid is not None or decision_at is not None:
        report=report|{'version_review':review_versions(documents,events,cutoff,annotations=annotations,valid=valid,
                                                          decision_at=decision_at,budget=budget,receipts=archive)}
    return report


def sample_case(key):
    library={item['key']:item for item in case_records()}
    return library[key]


def sample_run(key):
    standard=sample_case(key)['request']
    return run_search(standard,source_records())
