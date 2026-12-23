import streamlit as st
import base64, time
from api import API, ApiError
from core import *
from procurement import *
from submissions import *
from fund_view import *

st.set_page_config(page_title='RDU & FTAD Fund Tracker',layout='wide',page_icon='📋')
st.markdown('''<style>
[data-testid="stSidebar"] {background:#eaf1f5;}
[data-testid="stMetric"] {background:#f3f7f8;border:1px solid #dbe5e9;border-radius:12px;padding:14px;}
.block-container {padding-top:2rem;max-width:1500px;}
</style>''',unsafe_allow_html=True)
try: api=API(st.secrets['SUPABASE_URL'],st.secrets['SUPABASE_PUBLISHABLE_KEY'])
except Exception: st.error('Setup required: copy the supplied secrets example into .streamlit/secrets.toml and enter your Supabase URL and publishable key.'); st.stop()

def err(e):
    st.error(str(e) if isinstance(e,(ApiError,ValueError)) else 'Unable to complete the operation. Check configuration and try again.')
def rpc(name,payload=None):
    session=st.session_state.get('auth')
    if not session: raise ApiError('Please sign in.',401)
    try:
        session=api.renew(session)
        st.session_state.auth=session
        return api.rpc(name,session['access_token'],payload)
    except ApiError as e:
        if e.status==401:
            st.session_state.pop('auth',None)
        raise
def login():
    st.title('RDU & FTAD Fund Tracker')
    st.caption('DepEd Region I · Authorized internal access')
    with st.form('login',clear_on_submit=True):
        email=st.text_input('Office email')
        pw=st.text_input('Password',type='password')
        submitted=st.form_submit_button('Sign in',type='primary')
    if submitted:
        try:
            s=api.login(email.strip(),pw); st.session_state.auth=s
            rpc('tracker_snapshot'); st.rerun()
        except Exception as e:
            st.session_state.pop('auth',None);err(e)
    st.caption('Accounts are created by the authorized administrator. No public registration.')
if 'auth' not in st.session_state: login(); st.stop()
try: snap=rpc('tracker_snapshot')
except Exception as e:
    err(e)
    if st.button('Return to sign in'):
        st.session_state.clear();st.rerun()
    st.stop()
profile=snap['profile']; role=profile['role']; can_edit=role in ('admin','rdu','ftad')
try: docs=rpc('tracker_submission_list')
except ApiError as e:
    st.error('Document register is unavailable. On v6, run upgrade_v7.sql first. On v5, run upgrade_v6.sql then upgrade_v7.sql. If already upgraded, check the connection.');err(e);st.stop()
# Works against v7 or v8; no v9 changes to the database.
v8=any('recycled' in x for x in snap['funds']+snap['transactions'])
with st.sidebar:
    st.title('Fund & Document Tracker')
    st.caption('RDU · FTAD | DepEd Region I')
    st.write(profile['name']);st.caption(role.upper())
    units=['All','RDU','FTAD'] if role in ('admin','chief','management','auditor') else [role.upper()] if role in ('rdu','ftad') else ['All']
    unit=st.selectbox('Unit',units)
    years=sorted({str(f['fy']) for f in snap['funds']},reverse=True)
    fy=st.selectbox('Funding year',['All']+years)
    if st.button('Dashboard',use_container_width=True):
        st.session_state.pop('fund_open',None);st.session_state.pop('edit',None);st.rerun()
    if st.button('Sign out',use_container_width=True):
        try:api.logout(st.session_state.auth['access_token'])
        except ApiError:pass
        st.session_state.clear();st.rerun()

def scoped(s):
    fs,ts=scope(s,unit,fy)
    fs=[f for f in fs if not f.get('recycled')]
    ids={f['id'] for f in fs}
    return fs,[t for t in ts if t['fund_id'] in ids]
funds,tx=scoped(snap)
def table(rows):
    if rows:st.dataframe(rows,hide_index=True,use_container_width=True)
    else:st.info('No records to display.')
def cash(n):return '₱'+money(n)
def metrics(b):
    for c,(key,label) in zip(st.columns(5),[('allocation','Allocation'),('obligated','Obligated'),('paid','Disbursed'),('available','Unobligated'),('unpaid','Unpaid obligations')]):c.metric(label,cash(b[key]))
def load_editor(kind,record=None,parent=None):
    st.session_state.edit={'kind':kind,'row':dict(record or {}),'parent':dict(parent or {}),'nonce':time.time_ns()}
    st.rerun()
def close_editor():
    st.session_state.pop('edit',None);st.rerun()
def mutate(action,payload,endpoint='tracker_mutate',open_fund=None,close_fund=False):
    try:
        result=rpc(endpoint,{'action':action,'payload':payload})
    except Exception as e:err(e);return
    st.session_state['notice']='Saved successfully.'
    st.session_state.pop('edit',None)
    if open_fund=='result':st.session_state.fund_open=result['id']
    elif open_fund is not None:st.session_state.fund_open=open_fund
    if close_fund:st.session_state.pop('fund_open',None)
    st.rerun()
def rev(r):return {'id':r['id'],'revision':r['revision']}
def parse_date(d):return date.fromisoformat(d) if d else None
def editor_header(label,key):
    c,b=st.columns([4,1]);c.subheader(label)
    if b.button('Cancel',key='cancel'+key):close_editor()
def fund_editor(e):
    r=e['row'];key=str(e['nonce']);editor_header('Edit fund' if r else 'Add fund',key)
    units=['RDU','FTAD'] if role=='admin' else [role.upper()]
    with st.form('fund'+key):
        u=st.selectbox('Unit',units,index=units.index(r.get('unit',unit if unit in units else units[0])),disabled=bool(r))
        yr=st.number_input('Funding year',1900,2199,int(r.get('fy',fy if fy!='All' else today().year)),step=1)
        c1,c2=st.columns(2);source=c1.text_input('Fund source',r.get('source','GAA'));cls=c2.text_input('Fund classification',r.get('fund_type','Current'))
        name=st.text_input('Fund / activity name',r.get('activity',''));ref=st.text_input('Allotment reference',r.get('ref',''))
        alloc=st.text_input('Allocation (PHP)',money(r.get('allocation',0)));note=st.text_area('Notes',r.get('notes',''))
        go=st.form_submit_button('Save fund',type='primary')
    if go:
        try:mutate('save_fund',dict(id=r.get('id'),revision=r.get('revision'),unit=u,fy=int(yr),source=source,fund_type=cls,activity=name,ref=ref,allocation=cents(alloc),notes=note),open_fund='result')
        except ValueError as ex:err(ex)
def expense_editor(e,f):
    r=e['row'];key=str(e['nonce']);editor_header('Edit expense' if r else 'Add expense / procurement activity',key)
    locked=bool(r.get('procurement_stage'))
    with st.form('expense'+key):
        name=st.text_input('Expense particulars',r.get('particulars',''),placeholder='e.g. Procurement of Cubicle')
        ref=st.text_input('Reference (PR / ORS / etc.)',r.get('ref',''))
        opts=list(EXPENSE_TYPES)
        if r.get('expense_type') and r['expense_type'] not in opts:opts.append(r['expense_type'])
        typ=st.selectbox('Expense type',opts,index=opts.index(r.get('expense_type','Procurement')))
        modality=st.text_input('Procurement modality (optional)',r.get('modality',''))
        c1,c2,c3=st.columns(3)
        est=c1.text_input('Estimated cost (PHP)',money(r.get('estimate',0)));ob=c2.text_input('Obligated (PHP)',money(r.get('obligated',0)));paid=c3.text_input('Disbursed (PHP)',money(r.get('paid',0)))
        c1,c2=st.columns(2);init=c1.date_input('Date initiated',parse_date(r.get('initiated')) or today(),min_value=date(1900,1,1),max_value=date(2199,12,31));due=c2.date_input('Target date (optional)',parse_date(r.get('due')),min_value=date(1900,1,1),max_value=date(2199,12,31))
        office=st.text_input('Expense routing office (fallback when no individual documents)',r.get('office',f['unit']),disabled=locked)
        status=st.selectbox('Expense status',STATUSES,index=STATUSES.index(r.get('status','Preparation')),disabled=locked)
        note=st.text_area('Remarks',r.get('remarks',''));go=st.form_submit_button('Save expense',type='primary')
    if locked:st.caption('Existing guided procurement routing is preserved. Each individual document can still be independently tracked. To change the manual routing, remove the guided mapping with a reason under Expense controls.')
    if go:
        try:mutate('save_tx',dict(id=r.get('id'),revision=r.get('revision'),fund_id=f['id'],ref=ref,particulars=name,expense_type=typ,modality=modality,estimate=cents(est),obligated=cents(ob),paid=cents(paid),initiated=init.isoformat(),due=due.isoformat() if due else '',office=office,status=status,remarks=note))
        except ValueError as ex:err(ex)
def doc_editor(e):
    r=e['row'];t=e['parent'];key=str(e['nonce']);editor_header('Edit / route document' if r else 'Add a document',key)
    st.caption(t['particulars']+' · Record actual document custody. Status and office updates are reflected automatically in the Fund ID summary.')
    with st.form('doc'+key):
        kind=st.selectbox('Document type',list(TYPES),index=list(TYPES).index(r.get('kind','market')),format_func=lambda k:TYPES[k])
        ref=st.text_input('Reference number',r.get('reference',''),max_chars=250)
        status=st.selectbox('Status',DOC_STATES,index=DOC_STATES.index(r.get('status','Preparing')))
        office=st.text_input('Current office / custodian',r.get('office',t['unit']),max_chars=200,help='Example: RDU, FTAD, BAC Secretariat, Procurement Unit, Finance – Budget, Accounting or HoPE.')
        c1,c2=st.columns(2)
        submitted=c1.date_input('Actual date submitted',parse_date(r.get('submitted_on')),min_value=date(1900,1,1),max_value=today())
        since=c2.date_input('Actual date entered current office',parse_date(r.get('office_since')),min_value=date(1900,1,1),max_value=today(),help='Leave blank if unknown; change this date when recording a transfer.')
        note=st.text_area('Remarks / action needed',r.get('remarks',''),max_chars=3000)
        st.caption('Optional supporting file: PDF, Word, Excel or image, maximum 2 MiB. Upload only authorized records.')
        if r.get('filename'):
            st.write('Current file: '+r['filename']);st.caption('Leave file blank to retain it. Replacement overwrites on v7; v8 retains the prior version in its separate history.')
        up=st.file_uploader('Supporting file',type=['pdf','doc','docx','xls','xlsx','png','jpg','jpeg'],key='upload'+key)
        authorized=st.checkbox('I am authorized to store this uploaded file')
        verified_move=st.checkbox('If changing office, I confirm the office entry date is correct (or unknown)') if r else True
        go=st.form_submit_button('Save document',type='primary')
    if go:
        if not office.strip():st.error('Enter the current office.');return
        if status in SUBMITTED_STATES and submitted is None:st.error('Enter actual submission date.');return
        if status=='Not applicable' and not note.strip():st.error('Enter the reason this document is not applicable.');return
        if up is not None and (not authorized or not 0<up.size<=2097152):st.error('Confirm authorization and choose a file up to 2 MiB.');return
        if r and office.strip().lower()!=r['office'].strip().lower() and not verified_move:
            st.error('The office changed. Confirm its actual entry date, or leave the date blank if unknown.');return
        payload={**rev(t),'doc_id':r.get('id'),'kind':kind,'reference':ref,'status':status,'office':office,'submitted_on':submitted.isoformat() if submitted else None,'office_since':since.isoformat() if since else None,'remarks':note,'remove_file':False}
        if up is not None:payload.update(filename=up.name,filedata=base64.b64encode(up.getvalue()).decode())
        mutate('save',payload,'tracker_submission_write')

if 'notice' in st.session_state:st.success(st.session_state.pop('notice'))
fid=st.session_state.get('fund_open')
f=next((r for r in funds if r['id']==fid),None)
e=st.session_state.get('edit')
if fid is not None and f is None:
    st.session_state.pop('fund_open',None);st.session_state.pop('edit',None);e=None
if f is None:
    st.title('Fund & Document Tracker')
    st.caption('Click a Fund ID to view all expense particulars, document locations and financial details.')
    if can_edit and st.button('+ Add fund',type='primary'):load_editor('fund')
    if e and e['kind']=='fund' and can_edit:fund_editor(e)
    query=st.text_input('Search Fund ID, activity or office',placeholder='e.g. FUND-0001 or Procurement Unit')
    @st.fragment(run_every=10)
    def dashboard():
        try:s=rpc('tracker_snapshot');ds=rpc('tracker_submission_list')
        except ApiError as ex:err(ex);return
        fs,ts=scoped(s);metrics(balances(fs,ts))
        summaries=[fund_summary(f,ts,ds) for f in fs]
        q=query.strip().lower()
        summaries=[s for s in summaries if q in ' '.join([fund_id(s['fund_id']),s['unit'],s['activity'],s['locations']]).lower()]
        st.subheader('Where are the funds’ documents?')
        st.caption('Current recorded offices and longest calendar days at each office. Multiple offices are shown if documents are processed simultaneously.')
        if not summaries:st.info('No matching funds.');return
        pages=max(1,(len(summaries)+19)//20)
        if st.session_state.get('fund_table_page',1)>pages:st.session_state.fund_table_page=1
        pg=st.number_input('Page',1,pages,1,step=1,key='fund_table_page')
        widths=[1.2,2.2,1.2,1.2,1.2,1.2,3,1]
        headers=['Fund ID','Activity','Allocation','Obligated','Disbursed','Unobligated','Current document offices','Oldest days']
        for col,h in zip(st.columns(widths),headers):col.markdown('**'+h+'**')
        for s in summaries[(pg-1)*20:pg*20]:
            c=st.columns(widths)
            if c[0].button(fund_id(s['fund_id']),key='open'+str(s['fund_id']),use_container_width=True):
                st.session_state.fund_open=s['fund_id'];st.session_state.pop('edit',None);st.rerun()
            c[1].write(s['activity']);c[1].caption(s['unit'])
            for col,k in zip(c[2:6],['allocation','obligated','paid','available']):col.write(cash(s[k]))
            c[6].write(s['locations']);c[6].caption(str(s['open_count'])+' open tracking items')
            c[7].write(str(s['oldest']) if s['oldest'] is not None else '—')
            st.divider()
        rows=[{'Fund ID':fund_id(s['fund_id']),'Activity':s['activity'],'Unit':s['unit'],'Allocation PHP':numeric(s['allocation']),'Obligated PHP':numeric(s['obligated']),'Disbursed PHP':numeric(s['paid']),'Unobligated PHP':numeric(s['available']),'Current offices':s['locations'],'Oldest days':s['oldest'],'Open tracking items':s['open_count']} for s in summaries]
        st.download_button('Export fund dashboard CSV',csv_bytes(rows),file_name='fund_locations.csv',mime='text/csv')
        st.caption('Refreshed '+datetime.now(ZoneInfo('Asia/Manila')).strftime('%H:%M:%S')+' PHT · Automatic refresh every 10 seconds while dashboard is open.')
    dashboard()
else:
    if st.button('← Back to dashboard'):
        st.session_state.pop('fund_open',None);st.session_state.pop('edit',None);st.rerun()
    st.title(fund_id(f['id'])+' · '+f['activity'])
    st.caption(f['unit']+' · FY '+str(f['fy'])+' · '+f['source']+' · '+f['fund_type'])
    ftx=[t for t in tx if t['fund_id']==f['id']]
    # Keep editable detail stable; refresh explicitly to avoid replacing unsaved inputs.
    metrics(balances([f],ftx))
    summary=fund_summary(f,ftx,docs)
    st.subheader('Current document locations')
    st.write('**'+summary['locations']+'**')
    st.caption('The summary above shows open records only. Individual document locations take precedence over the expense’s manual routing. If there are no individual submissions, the last recorded expense office is shown as a fallback.')
    show_closed=st.checkbox('Include approved, not applicable and archived documents',value=True)
    rows=detail_rows(f,ftx,docs,history=show_closed)
    table(rows)
    if rows:st.download_button('Export fund documents CSV',csv_bytes(rows),file_name=fund_id(f['id'])+'_documents.csv',mime='text/csv')
    if st.button('Refresh this fund'):st.rerun()
    st.subheader('Expenses under this fund')
    table([{'Expense':t['particulars'],'Estimated PHP':numeric(t['estimate']),'Obligated PHP':numeric(t['obligated']),'Disbursed PHP':numeric(t['paid']),'Expense status':t['status'],'Archived':t['archived']} for t in ftx if not t.get('recycled')])
    if can_edit:
        a,b=st.columns(2)
        if a.button('+ Add expense',type='primary'):load_editor('expense')
        if b.button('Edit fund details'):load_editor('fund',f)
    choices={tx_id(t['id'])+' · '+t['particulars']:t for t in ftx if not t.get('recycled')}
    chosen=st.selectbox('Select expense to manage its documents',list(choices),index=0 if len(choices)==1 else None,key='expense_select'+str(f['id']))
    if chosen:
        t=choices[chosen]
        st.write('**'+t['particulars']+'**')
        subdocs=[d for d in docs if d['tx_id']==t['id'] and not d.get('recycled')]
        by_id={d['id']:d for d in subdocs}
        selected=st.selectbox('Select existing document',list(by_id),index=None,format_func=lambda i:TYPES[by_id[i]['kind']]+' · '+(by_id[i]['reference'] or 'No ref')+' · '+by_id[i]['office']+' (#'+str(i)+')',key='docs_'+str(t['id']))
        d=by_id.get(selected)
        if can_edit and not t['archived']:
            a,b,c=st.columns(3)
            if a.button('+ Add document',type='primary'):load_editor('doc',parent=t)
            if b.button('Edit / route document',disabled=d is None):load_editor('doc',d,t)
            if c.button('Edit expense'):load_editor('expense',t)
        if d and d.get('filename') and st.button('Prepare file download'):
            try:
                file=rpc('tracker_submission_file',{'doc_id':d['id']});st.download_button('Download document',base64.b64decode(file['data']),file_name=file['name'],mime='application/octet-stream')
            except ApiError as ex:err(ex)
        if can_edit and not t['archived'] and d:
            with st.expander('Remove selected document'):
                st.caption('Removes only this document entry. In v8 databases, it is recycled rather than permanently deleted.')
                if st.checkbox('Confirm removal',key='confirmdoc'+str(d['id'])) and st.button('Remove document',key='deldoc'+str(d['id'])):
                    mutate('recycle_doc' if v8 else 'delete',{**rev(t),'doc_id':d['id']},'tracker_v8_write' if v8 else 'tracker_submission_write')
        with st.expander('Expense controls and history'):
            if can_edit:
                if st.checkbox('Confirm '+('restore' if t['archived'] else 'archive'),key='arch'+str(t['id'])) and st.button('Restore expense' if t['archived'] else 'Archive expense'):
                    mutate('archive',rev(t))
                if t.get('procurement_stage') and not t['archived']:
                    reason=st.text_input('Reason to remove old guided routing')
                    if st.button('Remove guided routing'):mutate('clear',{**rev(t),'remarks':reason},'tracker_procurement')
                st.caption('Archive preserves financial totals. Permanent deletion on v7 removes the expense, linked documents and recorded amounts. On v8 it is recycled and financial totals retained.')
                if st.checkbox('Confirm expense removal',key='del_tx_confirm'+str(t['id'])) and st.button('Delete expense'):
                    mutate('recycle_tx' if v8 else 'delete_tx',rev(t),'tracker_v8_write' if v8 else 'tracker_mutate')
            try:
                details=rpc('tracker_details',{'tx':t['id']});table(details.get('history',[]))
                if details.get('attachments'):
                    st.write('**Legacy expense attachments**');a=details['attachments'];k=st.selectbox('Select legacy attachment',list(range(len(a))),format_func=lambda i:a[i]['name'],index=None)
                    if k is not None and st.button('Prepare legacy download'):
                        file=rpc('tracker_file',{'attachment_id':a[k]['id']});st.download_button('Download attachment',base64.b64decode(file['data']),file_name=file['name'])
            except ApiError as ex:err(ex)
    if e and can_edit:
        with st.container(border=True):
            if e['kind']=='fund':fund_editor(e)
            elif e['kind']=='expense':expense_editor(e,f)
            elif e['kind']=='doc':doc_editor(e)
    if can_edit and not ftx:
        with st.expander('Delete empty fund'):
            if st.checkbox('Confirm removal of empty fund') and st.button('Delete fund'):
                mutate('recycle_fund' if v8 else 'delete_fund',rev(f),'tracker_v8_write' if v8 else 'tracker_mutate',close_fund=True)
