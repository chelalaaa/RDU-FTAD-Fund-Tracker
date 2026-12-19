import streamlit as st
import base64, time
from api import API, ApiError
from core import *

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
profile=snap['profile']; role=profile['role']; can_edit=role!='chief'
with st.sidebar:
    st.title('Fund Tracker')
    st.caption('RDU · FTAD | DepEd Region I')
    st.write(profile['name']);st.caption(role.upper()+' account')
    page=st.radio('Navigation',['Dashboard','Fund register','Expense & document register','Audit trail'])
    unit=st.selectbox('Unit', ['All','RDU','FTAD'] if role in ('admin','chief') else [role.upper()])
    years=sorted({str(f['fy']) for f in snap['funds']},reverse=True)
    fy=st.selectbox('Funding year',['All']+years)
    if st.button('Sign out'):
        try: api.logout(st.session_state.auth['access_token'])
        except ApiError: pass
        st.session_state.clear();st.rerun()
funds,tx=scope(snap,unit,fy)
def mutate(action,payload):
    try:
        rpc('tracker_mutate',{'action':action,'payload':payload})
        st.session_state['notice']='Saved successfully.'
        st.session_state.pop('editor',None)
        st.rerun()
    except Exception as e: err(e)
def fund_report(funds,tx):
    return [{'Fund ID':fund_id(f['id']),'Unit':f['unit'],'FY':f['fy'],'Source':f['source'],'Class':f['fund_type'],'Activity':f['activity'],'Reference':f['ref'],'Allocation PHP':numeric(f['allocation']),'Obligated PHP':numeric(f['obligated']),'Disbursed PHP':numeric(f['paid']),'Unobligated PHP':numeric(f['available']),'Unpaid PHP':numeric(f['unpaid']),'Utilization':pct(f['obligated'],f['allocation']),'Notes':f['notes']} for f in fund_rows(funds,tx)]
def tx_report(tx):
    return [{'Tracking ID':tx_id(t['id']),'Fund ID':fund_id(t['fund_id']),'Unit':t['unit'],'FY':t['fy'],'Expense particulars':t['particulars'],'Expense type':t['expense_type'],'Reference':t['ref'],'Activity':t['activity'],'Estimate PHP':numeric(t['estimate']),'Obligated PHP':numeric(t['obligated']),'Disbursed PHP':numeric(t['paid']),'Office':t['office'],'Office since':t['office_since'] or '', 'Days held':aging(t) if active(t) else '', 'Status':t['status'],'Initiated':t['initiated'],'Target date':t['due'] or '', 'Remarks':t['remarks'],'Archived':t['archived'],'Overdue':overdue(t)} for t in tx]
def show_table(rows):
    if rows: st.dataframe(rows,use_container_width=True,hide_index=True)
    else: st.info('No matching records.')
def download(rows,name):
    if rows: st.download_button('Export CSV',csv_bytes(rows),file_name=name,mime='text/csv')
if 'notice' in st.session_state: st.success(st.session_state.pop('notice'))
if page=='Dashboard':
    st.title('Financial & document dashboard')
    st.caption('All amounts in Philippine pesos · Updates automatically every 10 seconds while this dashboard is open.')
    @st.fragment(run_every=10)
    def dashboard():
        try: s=rpc('tracker_snapshot')
        except Exception as e: err(e);return
        fs,ts=scope(s,unit,fy); b=balances(fs,ts); loc=locations(ts)
        cols=st.columns(5)
        for c,(key,label) in zip(cols,[('allocation','Allocation'),('obligated','Obligated'),('available','Unobligated'),('paid','Disbursed'),('unpaid','Unpaid obligations')]): c.metric(label,'₱'+money(b[key]))
        st.write('**Obligation utilization:** '+pct(b['obligated'],b['allocation'])+'  ·  **Disbursement / obligation:** '+pct(b['paid'],b['obligated']))
        if b['allocation']: st.progress(min(1,b['obligated']/b['allocation']),text='Allocation obligated')
        st.subheader('Document location and aging')
        c1,c2,c3=st.columns(3);c1.metric('Active documents',len(loc));c2.metric('Overdue target dates',sum(overdue(t) for t in ts));c3.metric('Held 8+ days',sum(t['days_held'] is not None and t['days_held']>=8 for t in loc))
        offices={}
        for t in loc:
            k=t['office'].strip(); q=offices.setdefault(k,{'Office':k,'Documents':0,'8+ days':0,'Unpaid PHP':0})
            q['Documents']+=1; q['8+ days']+=int(t['days_held'] is not None and t['days_held']>=8);q['Unpaid PHP']+=t['obligated']-t['paid']
        l,r=st.columns([1,2])
        with l:
            st.markdown('**Pending by office**')
            show_table([{**x,'Unpaid PHP':money(x['Unpaid PHP'])} for x in sorted(offices.values(),key=lambda x:-x['Documents'])])
        with r:
            st.markdown('**Current location · longest held first**')
            show_table([{'Unit':t['unit'],'Tracking ID':tx_id(t['id']),'Expense particulars':t['particulars'],'Current office':t['office'],'Since':t['office_since'] or 'Unknown','Days held':t['days_held'],'Follow-up':'Priority' if t['days_held'] is not None and t['days_held']>=8 else 'Monitor' if t['days_held'] is not None and t['days_held']>=4 else 'Routine' if t['days_held'] is not None else 'Unknown','Obligated PHP':money(t['obligated']),'Unpaid PHP':money(t['obligated']-t['paid']),'Status':t['status']} for t in loc])
        st.caption('Calendar days (Manila time). 4–7 monitor; 8+ priority: internal illustrative thresholds, not official deadlines. Archived/completed/cancelled excluded from location; financial amounts retained.')
        st.subheader('Fund utilization by allocation')
        report=fund_report(fs,ts);show_table(report)
        download(report,'fund_report.csv')
        st.caption('Last checked '+datetime.now(ZoneInfo('Asia/Manila')).strftime('%Y-%m-%d %H:%M:%S')+' PHT')
    dashboard()
else:
    # Explicitly load a record into an editor. Keep the original revision even on widget reruns.
    if st.session_state.get('editor',{}).get('page')!=page: st.session_state.pop('editor',None)
    def load_editor(kind,row=None):
        st.session_state.editor={'page':page,'kind':kind,'row':dict(row or {}),'nonce':time.time_ns()}
    def close_editor():
        st.session_state.pop('editor',None);st.rerun()
    if page=='Fund register':
        st.title('Fund register');st.caption('One record per actual allocation or distinct budget line. Do not count the same allocation twice.')
        report=fund_report(funds,tx);show_table(report);download(report,'fund_register.csv')
        if can_edit and st.button('New fund',type='primary'): load_editor('fund')
        choices={fund_id(f['id'])+' · '+f['unit']+' · '+f['activity']:f for f in funds}
        selected=st.selectbox('Select a fund',list(choices),index=None)
        if selected:
            if st.button('View allocation history'):
                try: show_table(rpc('tracker_fund_history',{'fid':choices[selected]['id']}))
                except Exception as e:err(e)
            if can_edit and st.button('Load fund for editing'): load_editor('fund',choices[selected])
        e=st.session_state.get('editor')
        if can_edit and e:
            row=e['row']; key=str(e['nonce']); st.subheader('Edit '+fund_id(row['id']) if row else 'New fund')
            if st.button('Close editor'):close_editor()
            with st.form('fund'+key):
                units=['RDU','FTAD'] if role=='admin' else [role.upper()]
                u=st.selectbox('Unit',units,index=units.index(row.get('unit',unit if unit in units else units[0])))
                yr=st.number_input('Funding year',1900,2199,value=int(row.get('fy',fy if fy!='All' else today().year)),step=1)
                source=st.text_input('Fund source',row.get('source','GAA'));classification=st.text_input('Fund classification',row.get('fund_type','Current'))
                activity=st.text_input('Activity / budget line',row.get('activity','')); ref=st.text_input('Allotment / reference number',row.get('ref',''))
                alloc=st.text_input('Allocation (PHP)',money(row.get('allocation',0))); notes=st.text_area('Notes',row.get('notes',''))
                save=st.form_submit_button('Save fund',type='primary')
            if save:
                try: mutate('save_fund',dict(id=row.get('id'),revision=row.get('revision'),unit=u,fy=int(yr),source=source,fund_type=classification,activity=activity,ref=ref,allocation=cents(alloc),notes=notes))
                except ValueError as ex:err(ex)
            if row:
                with st.expander('Delete fund'):
                    st.warning('Permanent deletion. Funds with any linked transactions cannot be deleted.')
                    confirmed=st.checkbox('I confirm deletion of '+fund_id(row['id']),key='df'+key)
                    if st.button('Delete selected fund',disabled=not confirmed,key='dfb'+key):mutate('delete_fund',{'id':row['id'],'revision':row['revision']})
    elif page=='Expense & document register':
        st.title('Expense & document register')
        q=st.text_input('Search particulars, reference, office or tracking ID'); status=st.selectbox('Status',['All','Overdue']+list(STATUSES)); archived=st.checkbox('Include archived records')
        rows=[t for t in tx if (archived or not t['archived']) and (status=='All' or status==t['status'] or status=='Overdue' and overdue(t)) and q.lower() in (' '.join(str(v) for v in t.values())+' '+tx_id(t['id'])).lower()]
        report=tx_report(rows);show_table(report);download(report,'expense_register.csv')
        if can_edit and st.button('New expense transaction',type='primary'):
            if not funds:st.warning('Register an allocation first.')
            else:load_editor('tx')
        choices={tx_id(t['id'])+' · '+t['particulars']:t for t in rows}
        chosen=st.selectbox('Select transaction',list(choices),index=None)
        if chosen and st.button('Open selected transaction'):load_editor('tx',choices[chosen])
        e=st.session_state.get('editor')
        if e:
            row=e['row'];key=str(e['nonce']); st.subheader(tx_id(row['id'])+' · '+row['particulars'] if row else 'New expense transaction')
            if st.button('Close transaction'):close_editor()
            edit=can_edit and not row.get('archived')
            if edit:
                eligible=[f for f in snap['funds'] if not row or f['unit']==row['unit']]
                if not eligible: st.warning('No eligible funds.');st.stop()
                opts={fund_id(f['id'])+' · '+f['unit']+' · '+f['activity']:f['id'] for f in eligible}
                start=next((k for k,v in opts.items() if v==row.get('fund_id')),next(iter(opts)))
                with st.form('tx'+key):
                    f=st.selectbox('Assigned fund',list(opts),index=list(opts).index(start))
                    ref=st.text_input('PR / ORS / BURS / reference',row.get('ref',''));desc=st.text_input('Expense particulars',row.get('particulars',''))
                    types=list(EXPENSE_TYPES); oldtype=row.get('expense_type','Procurement')
                    if oldtype not in types:types.append(oldtype)
                    typ=st.selectbox('Expense type',types,index=types.index(oldtype))
                    modality=st.text_input('Procurement modality (if applicable)',row.get('modality',''))
                    c=st.columns(3); estimate=c[0].text_input('Estimated cost (PHP)',money(row.get('estimate',0))); obligation=c[1].text_input('Cumulative obligation (PHP)',money(row.get('obligated',0))); paid=c[2].text_input('Cumulative disbursement (PHP)',money(row.get('paid',0)))
                    i=st.date_input('Date initiated',date.fromisoformat(row['initiated']) if row else today(),min_value=date(1900,1,1),max_value=date(2199,12,31))
                    due=st.text_input('Target date (YYYY-MM-DD, optional)',row.get('due') or '')
                    office=st.text_input('Current office / custodian',row.get('office',unit if unit!='All' else 'RDU'))
                    stat=st.selectbox('Document status',STATUSES,index=STATUSES.index(row.get('status','Preparation')))
                    remarks=st.text_area('Remarks',row.get('remarks',''));save=st.form_submit_button('Save transaction',type='primary')
                if save:
                    try:
                        mutate('save_tx',dict(id=row.get('id'),revision=row.get('revision'),fund_id=opts[f],ref=ref,particulars=desc,expense_type=typ,modality=modality,estimate=cents(estimate),obligated=cents(obligation),paid=cents(paid),initiated=i.isoformat(),due=due,office=office,status=stat,remarks=remarks))
                    except ValueError as ex:err(ex)
            if row:
                p={'id':row['id'],'revision':row['revision']}
                st.caption('Loaded revision '+str(row['revision'])+' · reload the selected transaction if another user has updated it.')
                if edit:
                    with st.expander('Route document'):
                        with st.form('route'+key):
                            dest=st.text_input('Receiving office',row['office']);stat=st.selectbox('New status',STATUSES,index=STATUSES.index(row['status']));note=st.text_area('Routing remarks');go=st.form_submit_button('Route document')
                        if go:mutate('route',{**p,'office':dest,'status':stat,'remarks':note})
                try: details=rpc('tracker_details',{'tx':row['id']})
                except Exception as ex:err(ex);details={}
                with st.expander('Routing and activity history'):
                    show_table(details.get('history',[]))
                with st.expander('Document checklist'):
                    st.caption('Generic checklist, verify applicable official requirements.')
                    show_table(details.get('checklist',[]))
                    if edit and details.get('checklist'):
                        with st.form('check'+key):
                            item=st.selectbox('Requirement',[x['item'] for x in details['checklist']]); state=st.selectbox('State',['Pending','Complete','Not applicable']);go=st.form_submit_button('Update checklist')
                        if go:mutate('check',{**p,'item':item,'state':state})
                with st.expander('Attachments'):
                    files={x['name']+' (#'+str(x['id'])+')':x for x in details.get('attachments',[])}
                    selected_file=st.selectbox('Select file',list(files),index=None)
                    if selected_file and st.button('Prepare download',key='prep'+key):
                        try:
                            file=rpc('tracker_file',{'attachment_id':files[selected_file]['id']})
                            st.download_button('Download '+file['name'],base64.b64decode(file['data']),file_name=file['name'],mime='application/octet-stream')
                        except Exception as ex:err(ex)
                    if edit:
                        up=st.file_uploader('Attach supporting document (maximum 2 MiB)',key='upload'+key)
                        if up and st.button('Save attachment',key='attach'+key):
                            if up.size>2097152:st.error('File exceeds 2 MiB.')
                            else:mutate('attach',{**p,'name':up.name,'data':base64.b64encode(up.getvalue()).decode()})
                        if selected_file and st.checkbox('Confirm permanent attachment deletion',key='af'+key) and st.button('Delete attachment',key='afdel'+key):mutate('delete_attachment',{**p,'attachment_id':files[selected_file]['id']})
                if can_edit:
                    with st.expander('Archive / delete transaction'):
                        st.caption('Archive preserves accounting totals. Delete removes financial amounts and attached records; independent audit snapshot remains.')
                        if st.checkbox('Confirm '+('restore' if row['archived'] else 'archive'),key='arc'+key) and st.button('Restore' if row['archived'] else 'Archive',key='arcb'+key): mutate('archive',p)
                        if st.checkbox('Confirm permanent deletion of this erroneous record',key='del'+key) and st.button('Delete transaction',key='delb'+key):mutate('delete_tx',p)
    else:
        st.title('Audit trail');st.caption('Most recent 500 authorized events, including deletions. Role administration and legacy imports are managed outside the app.')
        try: audit=[a for a in rpc('tracker_snapshot',{'include_audit':True})['audit'] if unit=='All' or a['unit']==unit]
        except Exception as ex:err(ex);audit=[]
        report=[{'Date / time':a['ts'],'Actor':a['actor_name'],'Action':a['action'],'Unit':a['unit'],'Entity':a['entity'],'Record ID':a['entity_id']} for a in audit]
        show_table(report);download(report,'audit_log.csv')
        choices={str(a['id'])+' · '+a['action']+' · '+a['actor_name']:a for a in audit}
        sel=st.selectbox('Inspect before / after details',list(choices),index=None)
        if sel: st.json({'before':choices[sel]['before_data'],'after':choices[sel]['after_data']})
