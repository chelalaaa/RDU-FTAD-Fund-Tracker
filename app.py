import streamlit as st
import base64, time
from api import API, ApiError
from core import *
from procurement import *
from submissions import *
from workflow_v8 import tracking, financial_summary
from v8_ui import render,overview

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
try: extra=rpc('tracker_v8_snapshot')
except ApiError as e:
    st.error('Database upgrade required: run upgrade_v8.sql after v6 and v7.');err(e);st.stop()
v8pages=['Automatic procurement tracker','Document movement & receipt','Suppliers','Deliveries & financial postings','Activity calendar & alerts','Reports & backup','Recycle bin']
if role=='admin':v8pages.append('Administration')
pages=['Dashboard','Fund register','Expense & document register','Procurement submissions']+v8pages+['Procurement reference','Audit trail']
with st.sidebar:
    st.title('Fund Tracker')
    st.caption('RDU · FTAD | DepEd Region I')
    st.write(profile['name']);st.caption(role.upper()+' account')
    page=st.radio('Navigation',pages,index=pages.index('Automatic procurement tracker') if st.query_params.get('track') else 0)
    unit=st.selectbox('Unit', ['All','RDU','FTAD'] if role in ('admin','chief','management','auditor') else [extra.get('access_unit') or role.upper()])
    years=sorted({str(f['fy']) for f in snap['funds']},reverse=True)
    fy=st.selectbox('Funding year',['All']+years)
    source=st.selectbox('Fund source',['All']+sorted({f['source'] for f in snap['funds']}))
    classification=st.selectbox('Fund classification',['All']+sorted({f['fund_type'] for f in snap['funds']}))
    if st.button('Sign out'):
        try: api.logout(st.session_state.auth['access_token'])
        except ApiError: pass
        st.session_state.clear();st.rerun()
def scoped(s):
    fs,ts=scope(s,unit,fy)
    fs=[f for f in fs if not f.get('recycled') and (source=='All' or f['source']==source) and (classification=='All' or f['fund_type']==classification)]
    ids={f['id'] for f in fs}
    return fs,[t for t in ts if t['fund_id'] in ids]
funds,tx=scoped(snap)
def mutate(action,payload,endpoint='tracker_mutate'):
    try:
        rpc(endpoint,{'action':action,'payload':payload})
        st.session_state['notice']='Saved successfully.'
        st.session_state.pop('editor',None)
        st.session_state.pop('submission_editor',None)
        st.session_state.pop('sup_key',None)
        st.rerun()
    except Exception as e: err(e)
def fund_report(funds,tx):
    return [{'Fund ID':fund_id(f['id']),'Unit':f['unit'],'FY':f['fy'],'Source':f['source'],'Class':f['fund_type'],'Activity':f['activity'],'Reference':f['ref'],'Allocation PHP':numeric(f['allocation']),'Obligated PHP':numeric(f['obligated']),'Disbursed PHP':numeric(f['paid']),'Unobligated PHP':numeric(f['available']),'Unpaid PHP':numeric(f['unpaid']),'Utilization':pct(f['obligated'],f['allocation']),'Notes':f['notes']} for f in fund_rows(funds,tx)]
def tx_report(tx):
    return [{'Tracking ID':tracking(t),'Legacy ID':tx_id(t['id']),'Fund ID':fund_id(t['fund_id']),'Unit':t['unit'],'FY':t['fy'],'Expense particulars':t['particulars'],'Expense type':t['expense_type'],'Reference':t['ref'],'Activity':t['activity'],'Estimate PHP':numeric(t['estimate']),'Obligated PHP':numeric(t['obligated']),'Disbursed PHP':numeric(t['paid']),'Office':t['office'],'Office since':t['office_since'] or '', 'Days held':aging(t) if active(t) else '', 'Status':t['status'],'Initiated':t['initiated'],'Target date':t['due'] or '', 'Remarks':t['remarks'],'Archived':t['archived'],'Overdue':overdue(t),**stage_report(t)} for t in tx]
def show_table(rows):
    if rows: st.dataframe(rows,use_container_width=True,hide_index=True)
    else: st.info('No matching records.')
def download(rows,name):
    if rows: st.download_button('Export CSV',csv_bytes(rows),file_name=name,mime='text/csv')
if 'notice' in st.session_state: st.success(st.session_state.pop('notice'))
if page!='Procurement submissions': st.session_state.pop('submission_editor',None)
if page=='Dashboard':
    st.title('Financial & document dashboard')
    st.caption('All amounts in Philippine pesos · Updates automatically every 10 seconds while this dashboard is open.')
    @st.fragment(run_every=10)
    def dashboard():
        try: s=rpc('tracker_snapshot')
        except Exception as e: err(e);return
        fs,ts=scoped(s); b=financial_summary(fs,ts); loc=locations(ts)
        cols=st.columns(6)
        for c,(key,label) in zip(cols,[('allocation','Allocation'),('planned','Planned expenses'),('obligated','Obligated'),('available','Unobligated'),('paid','Disbursed'),('unpaid','Unpaid obligations')]): c.metric(label,'₱'+money(b[key]))
        st.write('**Obligation utilization:** '+pct(b['obligated'],b['allocation'])+'  ·  **Disbursement / obligation:** '+pct(b['paid'],b['obligated']))
        if b['allocation']: st.progress(min(1,b['obligated']/b['allocation']),text='Allocation obligated')
        try:
            d8=rpc('tracker_submission_list'); e8=rpc('tracker_v8_snapshot')
            overview(st,ts,d8,e8,show_table)
        except ApiError as e:err(e)
        st.subheader('Manual / guided transaction routing and aging')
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
            show_table([{'Unit':t['unit'],'Tracking ID':tx_id(t['id']),'Expense particulars':t['particulars'],'Current office':t['office'],'Since':t['office_since'] or 'Unknown','Days held':t['days_held'],'Follow-up':'Priority' if t['days_held'] is not None and t['days_held']>=8 else 'Monitor' if t['days_held'] is not None and t['days_held']>=4 else 'Routine' if t['days_held'] is not None else 'Unknown','Obligated PHP':money(t['obligated']),'Unpaid PHP':money(t['obligated']-t['paid']),'Status':t['status'],**stage_report(t)} for t in loc])
        st.caption('Calendar days (Manila time). 4–7 monitor; 8+ priority: internal illustrative thresholds, not official deadlines. Archived/completed/cancelled excluded from location; financial amounts retained.')
        st.subheader('Procurement stage monitoring')
        counts={}
        for t in loc:
            s=stage_report(t); k=(s['Procurement flow'],s['Current stage'])
            r=counts.setdefault(k,{'Flow':k[0],'Stage':k[1],'Documents':0,'Longest stage days':None,'Reference duration':s['Reference duration']})
            r['Documents']+=1
            if s['Stage days'] is not None: r['Longest stage days']=max(r['Longest stage days'] or 0,s['Stage days'])
        show_table(sorted(counts.values(),key=lambda x:-x['Documents']))
        st.caption('Stage days are calendar days from the recorded stage date. Reference durations are from the supplied flow, not automatic deadlines. Unmapped records retain their original office and aging.')
        st.subheader('Individual procurement document submissions')
        try:
            doc_records=rpc('tracker_submission_list')
            parent={t['id']:t for t in ts if active(t)}
            relevant=[d for d in doc_records if d['tx_id'] in parent]
            pending=[d for d in relevant if d['status'] in PENDING_STATES]
            c1,c2,c3=st.columns(3)
            c1.metric('Submitted / review / returned',len(pending))
            c2.metric('Returned for correction',sum(d['status']=='Returned for correction' for d in relevant))
            c3.metric('Approved / accepted',sum(d['status']=='Approved / accepted' for d in relevant))
            pending.sort(key=lambda d:-(doc_age(d) if doc_age(d) is not None else -1))
            show_table([doc_report(d,parent[d['tx_id']]) for d in pending])
            st.caption('Separate from the expense routing above. Aging is based on the recorded office entry date; missing dates are unknown. Counts exclude archived/completed/cancelled transactions.')
        except ApiError:
            st.info('Individual submissions unavailable. Confirm upgrade_v7.sql has run, then retry.')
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
                    st.warning('A fund with linked transactions cannot be recycled. Empty funds can be restored from Recycle bin.')
                    confirmed=st.checkbox('I confirm recycling '+fund_id(row['id']),key='df'+key)
                    if st.button('Delete selected fund',disabled=not confirmed,key='dfb'+key):mutate('recycle_fund',{'id':row['id'],'revision':row['revision']},'tracker_v8_write')
    elif page=='Expense & document register':
        st.title('Expense & document register')
        q=st.text_input('Search particulars, reference, office or tracking ID'); status=st.selectbox('Status',['All','Overdue']+list(STATUSES)); archived=st.checkbox('Include archived records')
        rows=[t for t in tx if (archived or not t['archived']) and not t.get('recycled') and (status=='All' or status==t['status'] or status=='Overdue' and overdue(t)) and q.lower() in (' '.join(str(v) for v in t.values())+' '+tx_id(t['id'])+' '+tracking(t)).lower()]
        report=tx_report(rows);show_table(report);download(report,'expense_register.csv')
        if can_edit and st.button('New expense transaction',type='primary'):
            if not funds:st.warning('Register an allocation first.')
            else:load_editor('tx')
        choices={tracking(t)+' · '+t['particulars']:t for t in rows}
        chosen=st.selectbox('Select transaction',list(choices),index=None)
        if chosen and st.button('Open selected transaction'):load_editor('tx',choices[chosen])
        e=st.session_state.get('editor')
        if e:
            row=e['row'];key=str(e['nonce']); st.subheader(tx_id(row['id'])+' · '+row['particulars'] if row else 'New expense transaction')
            if st.button('Close transaction'):close_editor()
            edit=can_edit and not row.get('archived')
            if edit:
                eligible=[f for f in snap['funds'] if not f.get('recycled') and (not row or f['unit']==row['unit'])]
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
                    c=st.columns(3); estimate=c[0].text_input('Estimated cost (PHP)',money(row.get('estimate',0))); obligation=c[1].text_input('Cumulative obligation (PHP) — manual total',money(row.get('obligated',0))); paid=c[2].text_input('Cumulative disbursement (PHP) — manual total',money(row.get('paid',0)))
                    if row and any(e['tx_id']==row['id'] and e['kind'] in ('Obligation','Payment') for e in extra['events']): st.caption('Recorded postings exist. Use Deliveries & financial postings for new increments; change cumulative totals here only for authorized corrections (audited).')
                    i=st.date_input('Date initiated',date.fromisoformat(row['initiated']) if row else today(),min_value=date(1900,1,1),max_value=date(2199,12,31))
                    due=st.text_input('Target date (YYYY-MM-DD, optional)',row.get('due') or '')
                    office=st.text_input('Current office / custodian',row.get('office',unit if unit!='All' else 'RDU'),disabled=bool(step(row)))
                    stat=st.selectbox('Document status',STATUSES,index=STATUSES.index(row.get('status','Preparation')),disabled=bool(step(row)))
                    remarks=st.text_area('Remarks',row.get('remarks',''));save=st.form_submit_button('Save transaction',type='primary')
                if save:
                    try:
                        mutate('save_tx',dict(id=row.get('id'),revision=row.get('revision'),fund_id=opts[f],ref=ref,particulars=desc,expense_type=typ,modality=modality,estimate=cents(estimate),obligated=cents(obligation),paid=cents(paid),initiated=i.isoformat(),due=due,office=office,status=stat,remarks=remarks))
                    except ValueError as ex:err(ex)
            if row:
                p={'id':row['id'],'revision':row['revision']}
                st.caption('Loaded revision '+str(row['revision'])+' · reload the selected transaction if another user has updated it.')
                # Procurement routing uses the same revision and role controls as financial edits.
                with st.expander('Procurement workflow',expanded=True):
                    if 'procurement_flow' not in row:
                        st.warning('Database upgrade required: run upgrade_v6.sql in Supabase SQL Editor.')
                    else:
                        current=step(row)
                        if row.get('procurement_flow'):
                            st.write('**'+FLOW_LABELS[row['procurement_flow']]+'** · '+str(row.get('procurement_form')))
                            st.write('**Current stage:** '+stage_report(row)['Current stage'])
                            st.write('**Office:** '+row['office']+' · **Stage days:** '+str(stage_report(row)['Stage days'] if row.get('stage_since') else 'Unknown'))
                            st.caption('Reference duration: '+(current.get('duration') or 'Not stated'))
                            if edit:
                                if current and current['next']:
                                    options=current['next'][:]
                                    if row['procurement_flow']=='SVP' and row['procurement_stage']=='verify':
                                        options=[x for x in options if x not in (['rfq'] if row['procurement_form']=='RO-ASD-F036' else ['asset_check'])]
                                    with st.form('advance'+key):
                                        target=st.selectbox('Next verified stage',options,format_func=lambda x: STEPS[row['procurement_flow']][x]['label'])
                                        note=st.text_area('Routing / branch confirmation remarks')
                                        if row['procurement_stage']=='resolution': st.caption('Confirm the applicable RFQ posting requirement using the actual procurement amount and current authorized guidance.')
                                        go=st.form_submit_button('Advance procurement stage',type='primary')
                                    if go: mutate('advance',{**p,'stage':target,'remarks':note},'tracker_procurement')
                                elif current:
                                    st.info('End of the supplied branch. Payment is not inferred. Remove guided mapping with a reason to continue manual routing when appropriate.')
                                with st.form('clearflow'+key):
                                    reason=st.text_input('Reason to remove / correct workflow mapping')
                                    clear=st.form_submit_button('Remove guided mapping')
                                if clear: mutate('clear',{**p,'remarks':reason},'tracker_procurement')
                        elif edit and row['status'] not in ('Completed','Cancelled'):
                            st.caption('Select only the verified current stage. Existing records are not automatically assigned to stages.')
                            form=st.selectbox('Official checklist form',list(FORMS),index=None,format_func=lambda x:x+' – '+FORMS[x][0],key='form'+key)
                            if form:
                                flow=FORMS[form][1]
                                st.caption(FLOW_LABELS[flow])
                                with st.form('assign'+key):
                                    target=st.selectbox('Verified current stage',list(STEPS[flow]),format_func=lambda x:STEPS[flow][x]['label']) if flow in STEPS else None
                                    known=st.checkbox('Actual stage start date is known',value=False) if target else False
                                    sd=st.date_input('Actual stage start date (used only if box checked)',today(),min_value=date(1900,1,1),max_value=today()) if target else None
                                    office_known=st.checkbox('Actual entry date at the stage office is known',value=False) if target else False
                                    od=st.date_input('Actual office entry date (used only if box checked)',today(),min_value=date(1900,1,1),max_value=today()) if target else None
                                    if target: st.caption('If the verified office differs from the old office and its entry date is unknown, office aging will be shown as unknown until the next routing.')
                                    note=st.text_area('Confirmation / reason for assignment')
                                    go=st.form_submit_button('Assign procurement workflow',type='primary')
                                if go:mutate('configure',{**p,'flow':flow,'form':form,'stage':target,'stage_since':sd.isoformat() if known else None,'office_since':od.isoformat() if office_known else None,'remarks':note},'tracker_procurement')
                        st.markdown('[Official procurement forms (source link)]('+FORM_URL+')')
                if edit and not step(row):
                    with st.expander('Route document'):
                        with st.form('route'+key):
                            dest=st.text_input('Receiving office',row['office']);stat=st.selectbox('New status',STATUSES,index=STATUSES.index(row['status']));note=st.text_area('Routing remarks');go=st.form_submit_button('Route document')
                        if go:mutate('route',{**p,'office':dest,'status':stat,'remarks':note})
                try: details=rpc('tracker_details',{'tx':row['id']})
                except Exception as ex:err(ex);details={}
                with st.expander('Routing and activity history'):
                    show_table(details.get('history',[]))
                st.caption('For individual APP, PR, Market Scoping and other document submission dates, files and status, use **Procurement submissions** in the sidebar.')
                with st.expander('Document checklist'):
                    st.caption('Generic checklist and flow-derived document indicators; not the full official requirements. Verify the applicable signed form using the link above.')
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
                        st.caption('Archive and recycle both preserve recorded financial amounts. Recycle hides the expense from the operational register until restored.')
                        if st.checkbox('Confirm '+('restore' if row['archived'] else 'archive'),key='arc'+key) and st.button('Restore' if row['archived'] else 'Archive',key='arcb'+key): mutate('archive',p)
                        if st.checkbox('Confirm moving this record to the recycle bin',key='del'+key) and st.button('Delete transaction',key='delb'+key):mutate('recycle_tx',p,'tracker_v8_write')
    elif page=='Procurement submissions':
        st.title('Procurement document submissions')
        st.caption('Record each document independently for a registered expense. Saving here records an internal submission; it does not send a document to another office or external procurement system.')
        archived_docs=st.checkbox('Include archived transactions',key='sub_arch')
        eligible=[t for t in tx if not t.get('recycled') and (archived_docs or not t['archived'])]
        parents={t['id']:t for t in eligible}
        try: docs=[d for d in rpc('tracker_submission_list') if d['tx_id'] in parents]
        except ApiError as ex:
            st.warning('Document submission register unavailable. Confirm the v7 SQL upgrade and your access.');err(ex);st.stop()
        with st.expander('All individual document submissions in selected unit / year',expanded=False):
            doc_rows=[doc_report(d,parents[d['tx_id']]) for d in docs]
            show_table(doc_rows);download(doc_rows,'procurement_submissions.csv')
        choices={tracking(t)+' · '+t['particulars']:t for t in eligible}
        chosen=st.selectbox('Select activity / procurement transaction',list(choices),index=None,key='submission_parent')
        if not chosen:
            st.info('Select an existing expense transaction. If none exists, register it first under Expense & document register.')
            st.session_state.pop('submission_editor',None)
        else:
            parent=choices[chosen]
            st.write('**Activity:** '+parent['activity'])
            st.caption('Manual/guided routing: '+parent['office']+' · '+parent['status']+' | See Automatic procurement tracker for computed progress and individual offices.')
            relevant=[d for d in docs if d['tx_id']==parent['id']]
            phases=list(GROUPS)
            phase=st.radio('Document section',phases,horizontal=True,key='submission_phase')
            kinds=dict(GROUPS[phase])
            subset=[d for d in relevant if d['kind'] in kinds]
            st.subheader(phase)
            summary=[]
            for k,label in kinds.items():
                matches=[d for d in subset if d['kind']==k]
                if not matches:
                    summary.append({'Document':label,'Reference':'','Status':'Not recorded','Date submitted':'','Current office':'','Days held':None,'File':''})
                else:
                    for d in matches:
                        summary.append({'Document':label,'Reference':d['reference'],'Status':d['status'],'Date submitted':d['submitted_on'] or '', 'Current office':d['office'],'Days held':doc_age(d),'File':d['filename'] or ''})
            show_table(summary)
            st.caption('Not recorded means no entry has been made; it does not establish a requirement. Confirm the applicable ordered plan in Automatic procurement tracker.')
            can_submit=can_edit and not parent['archived']
            options={TYPES[d['kind']]+' · '+(d['reference'] or 'No reference')+' (#'+str(d['id'])+')':d for d in subset}
            selected=st.selectbox('Existing document',list(options),index=None,key='sub_selected_'+str(parent['id'])+phase)
            e=st.session_state.get('submission_editor')
            if e and (e['parent']['id']!=parent['id'] or e['phase']!=phase): st.session_state.pop('submission_editor',None)
            if selected and options[selected]['filename']:
                if st.button('Prepare supporting file download',key='sub_prep'):
                    try:
                        file=rpc('tracker_submission_file',{'doc_id':options[selected]['id']})
                        st.download_button('Download supporting file',base64.b64decode(file['data']),file_name=file['name'],mime='application/octet-stream',key='sub_download')
                    except ApiError as ex:err(ex)
            if can_submit:
                a,b=st.columns(2)
                if a.button('Add document submission',type='primary'):
                    st.session_state.submission_editor={'parent':dict(parent),'doc':{},'phase':phase,'nonce':time.time_ns()}
                if b.button('Edit selected document',disabled=not selected):
                    st.session_state.submission_editor={'parent':dict(parent),'doc':dict(options[selected]),'phase':phase,'nonce':time.time_ns()}
                e=st.session_state.get('submission_editor')
                if e:
                    r=e['doc']; k=str(e['nonce'])
                    st.subheader('Edit document' if r else 'New document submission')
                    if st.button('Close document editor',key='sub_close'+k):
                        st.session_state.pop('submission_editor',None);st.rerun()
                    st.caption('Enter actual dates. Leave office entry blank when unknown. To transfer custody, update the office and its actual entry date. An uploaded file is optional.')
                    with st.form('subform'+k):
                        kind=st.selectbox('Document type',list(kinds),index=list(kinds).index(r.get('kind',next(iter(kinds)))),format_func=lambda x:kinds[x])
                        ref=st.text_input('Document / reference number',r.get('reference',''),max_chars=250)
                        status=st.selectbox('Document status',DOC_STATES,index=DOC_STATES.index(r.get('status','Preparing')))
                        c1,c2=st.columns(2)
                        sd=c1.date_input('Actual date submitted',value=date.fromisoformat(r['submitted_on']) if r.get('submitted_on') else None,min_value=date(1900,1,1),max_value=today())
                        od=c2.date_input('Actual date entered current office',value=date.fromisoformat(r['office_since']) if r.get('office_since') else None,min_value=date(1900,1,1),max_value=today())
                        office=st.text_input('Current office / receiving custodian',r.get('office',parent['unit']),max_chars=200)
                        note=st.text_area('Remarks / action needed / reason if not applicable',r.get('remarks',''),max_chars=3000)
                        if r.get('filename'): st.write('Current file: '+r['filename'])
                        remove=st.checkbox('Remove existing file',disabled=not r.get('filename'))
                        upload=st.file_uploader('Supporting file (optional; maximum 2 MiB)',type=['pdf','doc','docx','xls','xlsx','png','jpg','jpeg'],key='subup'+k)
                        st.caption('Only upload files whose storage in this approved tracker is authorized. New uploads retain the prior file in document version history; use Document movement & receipt to download previous versions.')
                        confirm=st.checkbox('I confirm the recorded details and have authorization for any uploaded file.')
                        save=st.form_submit_button('Save document submission',type='primary')
                    if save:
                        if not confirm:st.error('Confirm the details and file authorization before saving.')
                        elif status in SUBMITTED_STATES and sd is None:st.error('Enter the actual submission date for this status.')
                        elif upload and not (0<upload.size<=2097152):st.error('File must be nonempty and no larger than 2 MiB.')
                        else:
                            data={'id':e['parent']['id'],'revision':e['parent']['revision'],'doc_id':r.get('id'),'kind':kind,'reference':ref,'status':status,'submitted_on':sd.isoformat() if sd else None,'office_since':od.isoformat() if od else None,'office':office,'remarks':note,'remove_file':remove}
                            if upload:data.update(filename=upload.name,filedata=base64.b64encode(upload.getvalue()).decode())
                            mutate('save',data,'tracker_submission_write')
                    if r:
                        with st.expander('Delete this document submission'):
                            st.warning('Moves this submission and its file into the recycle bin. The expense, fund and audit history remain.')
                            confirmed=st.checkbox('Confirm recycle',key='sub_del'+k)
                            if st.button('Delete submission',disabled=not confirmed,key='sub_delbtn'+k):
                                mutate('recycle_doc',{'id':e['parent']['id'],'revision':e['parent']['revision'],'doc_id':r['id']},'tracker_v8_write')
    elif page in v8pages:
        try:
            docs=rpc('tracker_submission_list')
            render(st,page,snap,funds,tx,extra,docs,rpc,mutate,show_table,download,role,unit,fy)
        except ApiError as e:err(e)
    elif page=='Procurement reference':
        st.title('Procurement process reference')
        st.caption('Based on the supplied Procurement Process Flow and Checklist of Requirements. Reference timelines are not automatic deadlines.')
        show_table([{'Form':k,'Description':v[0],'Routing':FLOW_LABELS[v[1]]} for k,v in FORMS.items()])
        st.markdown('[Open official procurement forms]('+FORM_URL+')')
        choice=st.selectbox('Process diagram',list(STEPS),format_func=lambda x:FLOW_LABELS[x])
        show_table([{'Stage':x['label'],'Office':x['office'],'Reference duration':x['duration'],'Next options':' / '.join(STEPS[choice][n]['label'] for n in x['next']) or 'End of documented branch'} for x in STEPS[choice].values()])
        st.caption('Program Owner maps to RDU or FTAD. Other procurement forms have checklist references only, so manual routing remains available. The PS e-marketplace route stops at PO preparation as documented.')
    else:
        st.title('Audit trail');st.caption('Most recent 500 authorized events, including deletions. Use Administration for authorized user profiles. Auth users and legacy imports remain separately managed.')
        try: audit=[a for a in rpc('tracker_snapshot',{'include_audit':True})['audit'] if unit=='All' or a['unit']==unit]
        except Exception as ex:err(ex);audit=[]
        report=[{'Date / time':a['ts'],'Actor':a['actor_name'],'Action':a['action'],'Unit':a['unit'],'Entity':a['entity'],'Record ID':a['entity_id']} for a in audit]
        show_table(report);download(report,'audit_log.csv')
        choices={str(a['id'])+' · '+a['action']+' · '+a['actor_name']:a for a in audit}
        sel=st.selectbox('Inspect before / after details',list(choices),index=None)
        if sel: st.json({'before':choices[sel]['before_data'],'after':choices[sel]['after_data']})
