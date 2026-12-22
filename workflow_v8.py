"""Internal monitoring templates; confirm actual applicability with the office."""
from core import *
from submissions import TYPES, doc_age
STANDARD=['market','ppmp','pr','app','checklist','rfq','quotations','bac','abstract','noa','ntp','po','ors','delivery','iar','invoice','dv']
DA=['rfi','market','ppmp','app','pr','checklist','po','ors','delivery','iar','invoice','dv']
SVP=['ppmp','app','pr','checklist','rfq','quotations','bac','abstract','noa','ntp','po','ors','delivery','iar','invoice','dv']
CLOSED={'Approved / accepted','Not applicable'}
def tracking(t): return f"{t['unit']}-{t['fy']}-{t['id']:06d}"
def template(t): return DA if t.get('procurement_flow')=='DA' else SVP if t.get('procurement_flow')=='SVP' else STANDARD
def progress(t,docs):
    # A confirmed plan is required. No requirements inferred from absence.
    plan=t.get('required_docs')
    selected=[d for d in docs if d['tx_id']==t['id'] and not d.get('recycled')]
    open_docs=[d for d in selected if d['status'] not in CLOSED]
    if plan is None: rows=[]
    else:
        rows=[]
        for k in plan:
            ds=[d for d in selected if d['kind']==k]
            applicable=[d for d in ds if d['status']!='Not applicable']
            state='Not recorded' if not ds else 'Not applicable' if not applicable else 'Complete' if all(d['status']=='Approved / accepted' for d in applicable) else 'Returned' if any(d['status']=='Returned for correction' for d in applicable) else 'In progress'
            rows.append({'Document':TYPES[k],'State':state,'Office':' / '.join(sorted({d['office'] for d in applicable if d['status'] not in CLOSED})),'Days held':max((doc_age(d) for d in applicable if doc_age(d) is not None),default=None)})
    applicable=[r for r in rows if r['State']!='Not applicable']
    done=sum(r['State']=='Complete' for r in applicable)
    first=next((r['Document'] for r in applicable if r['State']!='Complete'),None)
    return {'rows':rows,'total':len(applicable),'done':done,'fraction':done/len(applicable) if applicable else None,'next':first or ('All tracked documents complete' if applicable else 'No confirmed applicable documents'),'offices':' / '.join(sorted({d['office'] for d in open_docs})) or ('No open document recorded' if selected else 'No submission recorded'),'age':max((doc_age(d) for d in open_docs if doc_age(d) is not None),default=None),'open_docs':open_docs,'current_docs':' / '.join(sorted({TYPES[d['kind']] for d in open_docs})) or 'No open document recorded','awaiting_receipt':sum(d['status'] in ('Submitted','Received / under review') and not d.get('ack_at') for d in open_docs)}
def indicator(days,settings):
    if days is None:return 'Unknown'
    a,b,c=settings.get('thresholds',[4,8,15])
    return 'Urgent' if days>=c else 'Follow up' if days>=b else 'Monitor' if days>=a else 'On track'
def financial_summary(fs,ts):
    b=balances(fs,ts);b['planned']=sum(t['estimate'] for t in ts if not t.get('recycled') and t['status']!='Cancelled')
    return b
