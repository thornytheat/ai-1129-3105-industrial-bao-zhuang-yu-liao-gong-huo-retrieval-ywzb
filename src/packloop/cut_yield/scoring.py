from decimal import Decimal
from decimal import ROUND_CEILING
from decimal import Decimal


def utility(board, request, context):
    sheets = (request['units']+context['per_sheet']-1)//context['per_sheet']
    landed = (Decimal(str(board['price']))*sheets+Decimal(board['travel'])/2).quantize(Decimal('.01'),rounding=ROUND_CEILING)
    leftover = sheets*context['per_sheet']-request['units']
    return .48*context['yield_fraction']+.52/(1+float(landed)/100), {'sheets':sheets,'landed_price':str(landed),'unused_blanks':leftover}


def postprocess(ranked, request):
    valid=[]
    for lot in ranked:
        evidence=lot.evidence
        price=Decimal(evidence['landed_price'])
        left=evidence['unused_blanks']
        valid.append((price,left,evidence['sheets'],lot.key))
    economical=min(valid,default=None)
    least_waste=min(valid,key=lambda board:(board[1],board[0],board[-1]),default=None)
    return {'least_cost_batch':economical[-1] if economical else None,'least_cut_waste_batch':least_waste[-1] if least_waste else None,
            'cut_bills':[{'batch':code,'sheets':sheets,'price':str(price),'unused_pieces':extra} for price,extra,sheets,code in sorted(valid)],
            'requested_blanks':request['units']}
