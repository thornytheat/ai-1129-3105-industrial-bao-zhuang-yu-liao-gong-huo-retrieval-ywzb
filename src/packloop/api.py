from enum import Enum
from typing import Annotated

from fastapi import APIRouter,Body,FastAPI,HTTPException,Query
from fastapi.responses import JSONResponse

from .flow import replay,run_search,sample_case
from .material_receipt.service import review_versions
from .settings import TITLE, ROLE, FORM, SCENARIO, case_records, source_records
from .blank_spec.contracts import RequestError
from .blank_spec.service import FIELD_RULES,describe_request,parse
from .stock_manifest.service import snapshot,snapshot_receipt

app=FastAPI(title=TITLE,summary=SCENARIO,redoc_url=None)
router=APIRouter(prefix='/api/v1')
Stage=Enum('Stage',[(name.upper(),name) for name in ('request','snapshot','recall','eligibility','ranking','audit')],type=str)
Payload=Annotated[dict,Body(description=f'{FORM}，字段由查询表单提供')]


def invalid(request,error):
    return JSONResponse({'fields':error.errors,'code':'REQUEST_INVALID'},422)


app.add_exception_handler(RequestError,invalid)


@app.get('/healthz')
def ready():
    snapshot_size=len(source_records())
    return dict(service=TITLE,status='ok',records_loaded=snapshot_size)


@router.get('/cases')
def forms():
    return [{field:case[field] for field in ('key','label','request')} for case in case_records()]


@router.get('/schema')
def controls():
    rules=[dict(zip(('name','type','label'),(field,*spec))) for field,spec in FIELD_RULES.items()]
    return dict(title=TITLE,form=FORM,fields=rules)


def resolve(payload,stage):
    if stage==Stage.REQUEST:
        return describe_request(parse(payload))
    events=source_records()
    if stage==Stage.SNAPSHOT:
        clock=parse(payload).as_of
        return snapshot_receipt(snapshot(events,clock))
    return run_search(payload,events).stage(stage.value)


def handler(stage,operation_name):
    def endpoint(document:Payload):
        return resolve(document,stage)
    endpoint.__name__=operation_name
    return endpoint


for operation,step in (('blank_spec', 'request'), ('stock_manifest', 'snapshot'), ('sheet_neighbors', 'recall'), ('flute_direction', 'eligibility'), ('cut_yield', 'ranking'), ('material_receipt', 'audit'), ('search', 'audit')):
    router.add_api_route('/'+operation,handler(Stage(step),operation),methods=['POST'],summary=f'{FORM} · {operation}')


@router.get('/cases/{key}/result')
def evidence(key:str,stage:Stage=Stage.AUDIT):
    try:
        registered=sample_case(key)
    except KeyError:
        raise HTTPException(404,'未找到该业务样例') from None
    return resolve(registered['request'],stage)


@router.get('/evaluate')
def benchmark(cutoff:Annotated[int,Query(ge=1,le=30)]=5,
              version:bool=False,
              decision_at:Annotated[str|None,Query()]=None,
              budget:Annotated[int|None,Query(ge=0)]=None,
              invalid:Annotated[str|None,Query(description='上游失效批次，逗号分隔')]=None):
    forms=case_records()
    valid=None if invalid is None else {key.strip() for key in invalid.split(',') if key.strip()}
    try:
        return replay(forms,source_records(),cutoff=cutoff,decision_at=decision_at,budget=budget,version=version,valid=valid)
    except ValueError as error:
        raise HTTPException(422,str(error)) from None


Annotation=Annotated[list[dict],Body(description='带 id、grade、received_at 的标注记录')]


@router.post('/version_review')
def version_gate(annotations:Annotation=[],decision_at:Annotated[str|None,Query()]=None,
                 cutoff:Annotated[int,Query(ge=1,le=30)]=5,budget:Annotated[int|None,Query(ge=0)]=None,
                 invalid:Annotated[str|None,Query(description='上游失效批次，逗号分隔')]=None):
    """换版结论：未标批次评分不影响生产版胜出才准换。

    ``annotations`` 中晚于 ``decision_at`` 的到达只做审计，不回写当班结论；
    上游失效的批次在两版中都不计名次和正例。
    """
    valid=None if invalid is None else {key.strip() for key in invalid.split(',') if key.strip()}
    try:
        return review_versions(case_records(),source_records(),cutoff,annotations=annotations,
                               decision_at=decision_at,valid=valid,budget=budget)
    except ValueError as error:
        raise HTTPException(422,str(error)) from None


app.include_router(router)
