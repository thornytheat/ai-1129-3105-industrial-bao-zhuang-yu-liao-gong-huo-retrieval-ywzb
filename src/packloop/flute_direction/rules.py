from decimal import Decimal


def screen(board, request, context):
    viable = int(Decimal(board['sheets'])*(1-Decimal(str(board['damage']))))
    conditions = [(context['per_sheet']>0,'箱片无法完整下料'),(board['grade']>=request['grade'],'耐压等级不足'),
                  (viable*context['per_sheet']>=request['units'],'良品库存不足'),(board['travel']<=request['deadline'],'逾期到货')]
    return [reason for passed,reason in conditions if not passed]


def collection_requirements(board, cut_dimensions, context):
    return {'grade_deficit':max(0,cut_dimensions['grade']-board['grade']),
            'stock_before_reject':board['sheets'],'short_deadline_hours':max(0,board['travel']-cut_dimensions['deadline']),
            'kerf_mm':board['kerf'],'flute_axis':board['grain']}
