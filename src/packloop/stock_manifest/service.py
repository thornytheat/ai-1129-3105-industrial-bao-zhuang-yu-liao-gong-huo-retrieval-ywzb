from .mapping import materialize


def snapshot(entries,when):
    if not isinstance(entries,(tuple,list)) or len(entries)>5000:
        raise ValueError('台账必须是最多 5000 条的列表')
    current=materialize(entries,when)
    current.assert_unique()
    return current


def snapshot_receipt(state):
    rows=[]
    issues=[]
    for supply_quote in state.rows:
        rows.append(dict(id=supply_quote.key,title=supply_quote.title,revision=supply_quote.revision,group=supply_quote.group,published_at=supply_quote.published.isoformat()))
    for supply_quote in state.isolated:
        issues.append(dict(id=supply_quote.key,reason=supply_quote.reason))
    return dict(records=rows,issues=issues,visible=len(rows),isolated=len(issues),stamp=state.stamp)


def reconcile_snapshots(previous,new):
    union={}
    for side,container in enumerate((previous,new)):
        for board in container.rows:
            union.setdefault(board.key,[None,None])[side]=board
    changes={'added':[],'removed':[],'updated':[],'stable':[]}
    for key,(previous_row,new_row) in sorted(union.items()):
        operation='added' if previous_row is None else 'removed' if new_row is None else 'stable' if previous_row==new_row else 'updated'
        changes[operation].append(key)
    return dict(changes,old_stamp=previous.stamp,new_stamp=new.stamp)
