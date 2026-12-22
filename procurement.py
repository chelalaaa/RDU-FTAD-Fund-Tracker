"""Source: supplied Procurement Process Flow and Checklist of Requirements, slides 3–8.
Durations are reference estimates, not deadlines. No payment is inferred."""
from datetime import date
from core import today

FORMS = {
 'RO-ASD-F030': ('SVP – Catering services','SVP'),
 'RO-ASD-F036': ('SVP – Supplies and materials','SVP'),
 'RO-ASD-F037': ('SVP – Repair and maintenance of vehicles (GSU only)','SVP'),
 'RO-ASD-F038': ('SVP – Others (ICT equipment, advocacy materials, plaque, token, etc.)','SVP'),
 'RO-ASD-F035': ('Negotiated procurement – Lease of venue','Manual'),
 'RO-ASD-F087': ('Direct acquisition','DA'),
 'RO-ASD-F088': ('Direct contracting','Manual'),
 'RO-ASD-F089': ('Repeat order','Manual'),
}
FORM_URL='https://tinyurl.com/New-Procurement-Forms'
# stage | label | custodian | reference estimate | broad tracker status | next stages
SVP = """submit|Submit procurement documents with signed checklist|Program Owner|Not stated|Preparation|verify
verify|Verify completeness|Procurement Unit|10 minutes|Submitted|correct,asset_check,rfq
correct|Address findings / complete missing documents|Program Owner|Not stated|Returned for correction|submit
asset_check|Check PS e-marketplace availability (supplies and materials)|Asset Unit|30 minutes|Procurement processing|apr,nonavail
apr|Prepare APR and forward for Procurement Service PO preparation|Asset Unit|Not stated|Procurement processing|ps_po
ps_po|Prepare Procurement Service PO; monitor subsequent routing manually|Procurement Unit|Not stated|Procurement processing|
nonavail|Issue certificate of non-availability with PR|Asset Unit|3 days|Procurement processing|rfq
rfq|Prepare RFQ and forward for BAC Chair signature|Procurement Unit|1 day + 10 minutes forwarding|Procurement processing|rfq_sign
rfq_sign|Sign RFQ and forward for posting / canvass|BAC Chair|1 day|For approval|resolution
resolution|Prepare BAC resolution from A to A to SVP|Procurement Unit|1 day|Procurement processing|post,canvass
post|Post signed RFQ on PhilGEPS (if above ₱200,000)|Procurement Unit|1 hour|Procurement processing|canvass
canvass|Canvass quotations|Procurement Unit|7 days|Procurement processing|retrieve
retrieve|Retrieve quotations|Procurement Unit|1 day|Procurement processing|opening
opening|Assist BAC opening of quotations|Procurement Unit|1 day|Procurement processing|evaluation,abstract
evaluation|Evaluate opened RFQ and submit evaluation report (if necessary)|Program Owner|1–2 days; forwarding 10 minutes|Procurement processing|abstract
abstract|Prepare abstract of quotation and forward for signatures|Procurement Unit|1 day + 10 minutes forwarding|Procurement processing|bac_sign
bac_sign|Sign abstract and forward to HoPE|BAC Chair / Members|7 days + 1 day forwarding|For approval|hope_abstract
hope_abstract|Approve abstract and release to Procurement|HoPE|3–5 days + 1 day release|For approval|prepare_award
prepare_award|Prepare NOA, NTP, PO / contract|Procurement Unit|2–3 days|Procurement processing|hope_award
hope_award|Sign award documents and release to Procurement|HoPE|3–5 days + 1 day release|For approval|ors_letter"""
DA = """rfi|Prepare and float RFI|Program Owner|3–5 days|Preparation|market
market|Retrieve/analyze RFI; prepare market scoping and recommendation with checklist|Program Owner|1 day|Preparation|ppmp
ppmp|Submit PPMP and market scoping for APP supplemental|Program Owner|30 minutes|Preparation|app
app|Prepare APP supplemental and forward for signatures|BAC Secretariat|1–2 days|Procurement processing|app_budget
app_budget|Certify allotment and forward APP supplemental|Finance – Budget|30 minutes|Budget review|app_bac
app_bac|Sign and recommend APP supplemental to HoPE|BAC Chair|30 minutes|For approval|app_hope
app_hope|Approve APP supplemental and forward to owner|HoPE|30 minutes|For approval|pr
pr|Prepare PR and forward to HoPE|Program Owner|1 day|Preparation|pr_hope
pr_hope|Approve PR and release to owner|HoPE|10 minutes|For approval|submit
submit|Submit procurement documents with signed checklist|Program Owner|Not stated|Preparation|verify
verify|Verify document completeness|Procurement Unit|Not stated|Submitted|correct,po
correct|Address findings / complete missing documents|Program Owner|Not stated|Returned for correction|submit
po|Prepare PO per market scoping summary and forward to HoPE|Procurement Unit|1 hour|Procurement processing|po_hope
po_hope|Approve PO and forward to Procurement|HoPE|1–2 days|For approval|ors_letter"""
def tail(da=False):
 return f"""ors_letter|Prepare letter for ORS and forward to owner|Procurement Unit|1 day|Procurement processing|ors
ors|Prepare / submit signed ORS|Program Owner|{'1 hour' if da else '1 day'}|Preparation|budget_forward
budget_forward|Forward signed ORS and PO to Finance Budget|Procurement Unit|10 minutes|Procurement processing|budget
budget|Obligate ORS, obtain CAO signature and forward to Accounting|Finance – Budget|{'1 day' if da else '2–3 days'}|Budget review|accounting
accounting|Accountant III certifies funding availability on PO and forwards to Procurement|Finance – Accounting|{'1 hour' if da else '1–2 days'}|Accounting / payment|supplier
supplier|Transmit approved PO{' / contract / NTP / NOA' if not da else ''} for supplier signature|Procurement Unit|{'1 hour' if da else '1–2 days'}|Purchase order issued|asset_copy
asset_copy|Provide signed PO to Asset for inspection and acceptance|Procurement Unit|1 day|Delivery / inspection|copies
copies|Reproduce BAC, owner and COA copies; transmit to COA|Procurement Unit|1–2 days|Purchase order issued|original
original|Forward original and COA transmittal to owner|Procurement Unit|1 day|Purchase order issued|final_docs
final_docs|Complete IAR, sales invoice and attendance if catering after delivery/event|Program Owner|Not stated|Delivery / inspection|payment
payment|Forward documents to Finance for pre-audit/payment|Finance – Pre-audit / Payment|Not stated|Accounting / payment|"""
STEPS={}
for flow, data in [('SVP',SVP+'\n'+tail()),('DA',DA+'\n'+tail(True))]:
 STEPS[flow]={}
 for line in data.splitlines():
  key,label,office,duration,status,nxt=line.split('|')
  STEPS[flow][key]=dict(label=label,office=office,duration=duration,status=status,next=nxt.split(',') if nxt else [])
DOCS={
 'SVP':['Signed applicable procurement checklist','PR / APR or certificate of non-availability (supplies, as applicable)','RFQ / PhilGEPS posting (as applicable)','BAC resolution / abstract of quotation','End-user evaluation report (if necessary)','NOA / NTP / PO or contract','Signed ORS','COA transmittal','IAR / sales invoice / attendance if catering'],
 'DA':['Signed applicable procurement checklist','RFI / market scoping summary and recommendation','PPMP / APP supplemental approval','Approved PR','Approved PO','Signed ORS','COA transmittal','IAR / sales invoice / attendance if catering'],
 'Manual':['Signed applicable procurement checklist'],
}
FLOW_LABELS={'SVP':'Small Value Procurement (SVP)','DA':'Direct Acquisition (DA)','Manual':'Checklist only / manual routing'}
def step(t):
 return STEPS.get(t.get('procurement_flow'),{}).get(t.get('procurement_stage'),{})
def stage_report(t):
 s=step(t)
 return {'Procurement flow':FLOW_LABELS.get(t.get('procurement_flow'),'Unmapped'),'Checklist form':t.get('procurement_form') or '', 'Current stage':s.get('label','Manual / unmapped'),'Stage since':t.get('stage_since') or '', 'Stage days':max(0,(today()-date.fromisoformat(t['stage_since'])).days) if t.get('stage_since') else None,'Reference duration':s.get('duration','')}
