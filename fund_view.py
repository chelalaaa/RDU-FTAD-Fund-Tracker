"""Fund-level summaries from recorded submissions and legacy transaction routing."""
from core import *
from submissions import TYPES

CLOSED={'Approved / accepted','Not applicable'}
def days_at(entered,asof=None):
    return max(0,((asof or today())-date.fromisoformat(entered)).days) if entered else None
def active_sub(d):return not d.get('recycled') and d['status'] not in CLOSED
def detail_rows(fund,transactions,documents,asof=None,history=False):
    """A documented expense uses its individual open docs; no double count of parent route.
    A legacy active expense with no submissions uses its recorded parent routing."""
    out=[]
    by_tx={}
    for d in documents:
        if not d.get('recycled'):by_tx.setdefault(d['tx_id'],[]).append(d)
    for t in transactions:
        if t['fund_id']!=fund['id'] or t.get('recycled'):continue
        ds=by_tx.get(t['id'],[])
        is_active=active(t)
        if ds:
            for d in ds:
                if not history and (not is_active or not active_sub(d)):continue
                out.append({'Expense':t['particulars'],'Document':TYPES.get(d['kind'],d['kind']),'Reference':d['reference'],'Office':d['office'],'Date submitted':d.get('submitted_on') or '', 'Office since':d.get('office_since') or '', 'Days held':days_at(d.get('office_since'),asof) if is_active and active_sub(d) else None,'Status':d['status'],'Source':'Individual document','Remarks':d['remarks'],'Transaction ID':tx_id(t['id']),'Document ID':d['id'],'Archived expense':t['archived']})
        elif history or is_active:
            out.append({'Expense':t['particulars'],'Document':'Expense routing (no individual submissions)','Reference':t['ref'],'Office':t['office'],'Date submitted':'','Office since':t['office_since'] or '', 'Days held':aging(t,asof) if is_active else None,'Status':t['status'],'Source':'Legacy / expense routing','Remarks':t['remarks'],'Transaction ID':tx_id(t['id']),'Document ID':None,'Archived expense':t['archived']})
    return sorted(out,key=lambda r:(-(r['Days held'] if r['Days held'] is not None else -1),r['Expense'],r['Document']))
def fund_summary(fund,transactions,documents,asof=None):
    ts=[t for t in transactions if t['fund_id']==fund['id']]
    b=balances([fund],ts)
    rows=detail_rows(fund,ts,documents,asof)
    office_map={}
    for r in rows:
        office=r['Office'].strip() or 'Unknown office'
        office_map.setdefault(office,[]).append(r['Days held'])
    summary=[]
    for office,ages in sorted(office_map.items()):
        known=[a for a in ages if a is not None]
        label=f"{office} ({max(known)}d" if known else f"{office} (age unknown"
        if known and len(known)!=len(ages):label+='; some unknown'
        summary.append(label+')')
    days=[r['Days held'] for r in rows if r['Days held'] is not None]
    return {**b,'fund_id':fund['id'],'unit':fund['unit'],'activity':fund['activity'],'locations':'; '.join(summary) if summary else ('No open documents recorded' if ts else 'No expenses registered'),'oldest':max(days,default=None),'open_count':len(rows)}
