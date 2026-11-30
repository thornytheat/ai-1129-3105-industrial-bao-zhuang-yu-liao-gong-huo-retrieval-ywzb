import argparse
from dataclasses import dataclass
import json
import sys

from .flow import replay,run_search,sample_case
from .material_receipt.service import review_versions
from .settings import TITLE,case_records,read_json,source_records
from .blank_spec.contracts import RequestError

STAGES=('request','snapshot','recall','eligibility','ranking','audit')


@dataclass(frozen=True)
class Operation:
    name: str
    help: str
    flags: tuple

    def declare(self,subs):
        sub=subs.add_parser(self.name,help=self.help)
        for name,settings in self.flags:
            sub.add_argument(name,**settings)


LEDGER=('--ledger',{'help':'覆盖台账文件'})
STAGE=('--stage',{'choices':STAGES,'default':'audit'})
ANNOTATIONS=('--annotations',{'help':'带收到时间的标注记录 JSON 文件'})
DECISION=('--decision-at',{'help':'当班结论文档时间，默认取各单据最晚 as_of'})
BUDGET=('--budget',{'type':int,'help':'换班前可补标的余板批次数'})
VALID=('--invalid',{'help':'上游已失效的批次标识，逗号分隔；两版都不计其名次和正例'})
VERSION=('--version',{'action':'store_true','help':'附换版结论'})
OPERATIONS=(Operation('cases','查看内置单据',()),
            Operation('search','查询示例单据',(('case',{'nargs':'?','default':'primary'}),LEDGER,STAGE)),
            Operation('inspect','核对请求文件',(('request',{}),LEDGER,STAGE)),
            Operation('evaluate','复盘推荐排序',(LEDGER,('--cutoff',{'type':int,'default':5}),ANNOTATIONS,DECISION,BUDGET,VALID,VERSION)),
            Operation('version','换版结论',(LEDGER,('--cutoff',{'type':int,'default':5}),ANNOTATIONS,DECISION,BUDGET,VALID)))


def execute(options):
    if options.op=='cases':
        return [{k:v for k,v in doc.items() if k!='judgments'} for doc in case_records()]
    catalog=source_records(options.ledger)
    annotations=None
    if options.op in ('evaluate','version') and options.annotations:
        annotations=read_json(options.annotations)
        if not isinstance(annotations,list):
            raise ValueError('标注记录应为条目列表')
    valid=None
    if options.op in ('evaluate','version') and options.invalid is not None:
        valid={key.strip() for key in options.invalid.split(',') if key.strip()}
    if options.op=='evaluate':
        return replay(case_records(),catalog,options.cutoff,annotations=annotations,decision_at=options.decision_at,
                      valid=valid,budget=options.budget,version=options.version)
    if options.op=='version':
        return review_versions(case_records(),catalog,options.cutoff,annotations=annotations,
                               decision_at=options.decision_at,valid=valid,budget=options.budget)
    payload=sample_case(options.case)['request'] if options.op=='search' else read_json(options.request)
    return run_search(payload,catalog).stage(options.stage)


def main(argv=None):
    parser=argparse.ArgumentParser(prog='packloop',description=TITLE)
    commands=parser.add_subparsers(dest='op',required=True)
    for tool in OPERATIONS:
        tool.declare(commands)
    try:
        data=execute(parser.parse_args(argv))
    except RequestError as error:
        data=dict(code='REQUEST_INVALID',fields=error.errors)
    except (ValueError,OSError,KeyError) as error:
        data=dict(code='OPERATION_FAILED',reason=str(error))
    error=isinstance(data,dict) and 'code' in data
    stream=sys.stderr if error else sys.stdout
    json.dump(data,stream,ensure_ascii=False,indent=None if error else 2,allow_nan=False)
    print(file=stream)
    return int(error)*2


if __name__=='__main__':
    raise SystemExit(main())
