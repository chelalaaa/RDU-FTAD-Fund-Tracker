"""Document submission categories; selectable tracking aids, not an official mandatory checklist."""
from core import today,tx_id
from datetime import date
GROUPS={
 'Planning and pre-procurement':[
 ('ppmp','Project Procurement Management Plan (PPMP)'),
 ('app','Annual Procurement Plan (APP) / APP supplemental'),
 ('rfi','Request for Information (RFI)'),
 ('market','Market Scoping / market scoping checklist'),
 ('pr','Purchase Request (PR)'),
 ('checklist','Signed procurement checklist')],
 'Procurement and approval':[
 ('apr','Agency Procurement Request (APR)'),
 ('cnas','Certificate of Non-Availability of Stocks'),
 ('rfq','Request for Quotation (RFQ)'),
 ('quotations','Supplier quotations / canvass'),
 ('evaluation','End-user evaluation report'),
 ('bac','BAC Resolution'),
 ('abstract','Abstract of Quotation'),
 ('noa','Notice of Award (NOA)'),
 ('ntp','Notice to Proceed (NTP)'),
 ('po','Purchase Order (PO) / Contract')],
 'Obligation, delivery and payment':[
 ('ors','Obligation Request and Status (ORS) / BURS'),
 ('coa','COA transmittal'),
 ('delivery','Delivery receipt'),
 ('iar','Inspection and Acceptance Report (IAR)'),
 ('invoice','Sales invoice'),
 ('attendance','Attendance sheet (if applicable)'),
 ('dv','Disbursement Voucher (DV)'),
 ('other','Other supporting document')],
}
TYPES={code:label for items in GROUPS.values() for code,label in items}
PHASES={code:phase for phase,items in GROUPS.items() for code,_ in items}
DOC_STATES=('Preparing','Ready for submission','Submitted','Received / under review','Returned for correction','Approved / accepted','Not applicable')
PENDING_STATES=('Submitted','Received / under review','Returned for correction')
SUBMITTED_STATES=('Submitted','Received / under review','Returned for correction','Approved / accepted')
def doc_age(d,asof=None):
    if d.get('status') in ('Approved / accepted','Not applicable') or not d.get('office_since'): return None
    return max(0,((asof or today())-date.fromisoformat(d['office_since'])).days)
def doc_report(d,tx=None):
    tx=tx or {}
    return {'Tracking ID':tx_id(d['tx_id']),'Unit':tx.get('unit',''),'Activity':tx.get('activity',''),'Expense particulars':tx.get('particulars',''),'Phase':PHASES.get(d['kind'],'Other'),'Document':TYPES.get(d['kind'],d['kind']),'Reference':d['reference'],'Status':d['status'],'Date submitted':d.get('submitted_on') or '', 'Current office':d['office'],'Office since':d.get('office_since') or '', 'Days held':doc_age(d),'File':d.get('filename') or '', 'Receipt acknowledged by':d.get('ack_by') or '', 'Receipt acknowledged at':d.get('ack_at') or '', 'Remarks':d['remarks']}
