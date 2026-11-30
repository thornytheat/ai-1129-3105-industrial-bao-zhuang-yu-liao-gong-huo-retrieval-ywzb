from .contracts import RequestError,BlankOrder
from .parsing import instant,tokenize,typed,fragments,MAX_TEXT

FIELD_RULES={'width': ('int', '成品宽毫米'),
 'height': ('int', '成品长毫米'),
 'units': ('int', '成品张数'),
 'grade': ('int', '最低耐压档'),
 'aligned': ('bool', '瓦楞必须沿成品宽'),
 'deadline': ('int', '到货小时')}
BUSINESS_LIMITS={'width': (1, 14000), 'height': (1, 14000), 'units': (1, 100000), 'grade': (1, 12), 'deadline': (1, 168)}


def check_criteria(answers):
    errors={}; values={}
    for code in sorted(set(answers)|set(FIELD_RULES)):
        declared=FIELD_RULES.get(code)
        if declared is None:
            errors[code]='未知业务条件'
            continue
        if code not in answers:
            errors[code]='缺少'+declared[1]
            continue
        try:
            value=typed(answers[code],declared[0])
            limits=BUSINESS_LIMITS.get(code)
            if limits and not limits[0]<=value<=limits[1]:
                raise ValueError(f'超出 {limits[0]} 到 {limits[1]}')
            values[code]=value
        except ValueError as problem:
            errors[code]=declared[1]+str(problem)
    return values,errors


def parse(payload):
    if not isinstance(payload,dict):
        raise RequestError(dict(request='请求应为对象'))
    issues={}
    sheet_option=payload.get('text','')
    amount=payload.get('top_k',8)
    submitted=payload.get('criteria')
    if type(sheet_option) is not str or len(sheet_option)>MAX_TEXT:
        issues.update(text='检索词格式不符')
    if type(amount) is not int or amount not in range(1,31):
        issues.update(top_k='应为 1 至 30 的整数')
    try:
        at=instant(payload.get('as_of'))
    except ValueError as error:
        issues['as_of']=str(error)
    if not isinstance(submitted,dict):
        raise RequestError(dict(issues,cut_dimensions='业务条件应为对象'))
    checks,errors=check_criteria(submitted)
    if issues or errors:
        raise RequestError(issues|errors)
    verify_business_fields(checks)
    return BlankOrder(sheet_option,at,checks,tokenize(sheet_option),amount)


def describe_request(details):
    proof=[]
    for term in details.terms:
        proof.append(dict(term=term.term,offset=[term.start,term.end],excerpt=term.excerpt(details.text)))
    return dict(text=details.text,as_of=details.as_of.isoformat(),cut_dimensions=details.cut_dimensions,top_k=details.top_k,terms=proof)

def verify_business_fields(business):
    invalid={}
    if business['width']*business['height']*business['units']>10**13:
        invalid['units']='该领料单的成品面积超过系统单次核算上限'
    if invalid:
        raise RequestError(invalid)
