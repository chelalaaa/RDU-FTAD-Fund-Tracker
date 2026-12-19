from datetime import date, datetime
from zoneinfo import ZoneInfo
from decimal import Decimal, InvalidOperation
import csv, io

UNITS=('RDU','FTAD')
STATUSES=('Preparation','Submitted','Budget review','Procurement processing','For approval','Purchase order issued','Delivery / inspection','Accounting / payment','Completed','Returned for correction','Cancelled')
EXPENSE_TYPES=('Procurement','Travel Expense Voucher (TEV)','Overtime pay','Personnel expenses','Fund download to SDO','Registration fee','Reimbursement','Other')
def today(): return datetime.now(ZoneInfo('Asia/Manila')).date()
def cents(raw):
    try:
        n=Decimal(str(raw).strip().replace(',',''))
        if not n.is_finite() or n<0 or n>Decimal('999999999999.99') or n!=n.quantize(Decimal('.01')): raise ValueError
        return int(n*100)
    except (ValueError,InvalidOperation):
        raise ValueError('Enter a nonnegative amount with up to two decimal places.')
def money(n): return f'{Decimal(n)/100:,.2f}'
def numeric(n): return f'{Decimal(n)/100:.2f}'
def pct(a,b): return f'{a/b:.1%}' if b else '—'
def fund_id(i): return f'FUND-{i:04d}'
def tx_id(i): return f'PDTS-{i:06d}'
def scope(s,unit='All',fy='All'):
    funds=[f for f in s['funds'] if (unit=='All' or f['unit']==unit) and (fy=='All' or str(f['fy'])==str(fy))]
    ids={f['id'] for f in funds}
    return funds,[t for t in s['transactions'] if t['fund_id'] in ids]
def balances(funds,tx):
    a=sum(f['allocation'] for f in funds); o=sum(t['obligated'] for t in tx); p=sum(t['paid'] for t in tx)
    return dict(allocation=a,obligated=o,paid=p,available=a-o,unpaid=o-p)
def fund_rows(funds,tx):
    result=[]
    for f in funds:
        b=balances([f],[t for t in tx if t['fund_id']==f['id']]); result.append({**f,**b})
    return result
def active(t): return not t['archived'] and t['status'] not in ('Completed','Cancelled')
def overdue(t,asof=None): return active(t) and bool(t['due'] and date.fromisoformat(t['due'])<(asof or today()))
def aging(t,asof=None):
    if not t.get('office_since'): return None
    return max(0,((asof or today())-date.fromisoformat(t['office_since'])).days)
def locations(tx,asof=None):
    a=[{**t,'days_held':aging(t,asof)} for t in tx if active(t)]
    return sorted(a,key=lambda r:-(r['days_held'] if r['days_held'] is not None else -1))
def csv_bytes(rows):
    if not rows: return b''
    def safe(v):
        return "'"+v if isinstance(v,str) and v.lstrip().startswith(('=','+','-','@','\t','\r')) else v
    f=io.StringIO(); w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader()
    for r in rows: w.writerow({k:safe(v) for k,v in r.items()})
    return f.getvalue().encode('utf-8-sig')
