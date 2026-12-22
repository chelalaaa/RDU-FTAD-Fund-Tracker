"""V8 screens. The app supplies its authenticated RPC and mutation helpers."""
import base64,io,json
from datetime import date
from urllib.parse import urlsplit,urlunsplit,urlencode
from core import *
from submissions import *
from workflow_v8 import *

def exports(st,rows,key):
    if not rows:return
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill
    from reportlab.platypus import SimpleDocTemplate,Table,TableStyle,Paragraph,Spacer
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import landscape,A4
    from xml.sax.saxutils import escape
    cols=list(rows[0])
    def safe(v):
        if v is None:return ''
        if isinstance(v,(int,float,bool)):return v
        s=str(v)
        return "'"+s if s.lstrip().startswith(('=','+','-','@')) else s
    wb=Workbook();ws=wb.active;ws.title='Report';ws.append(cols)
    for c in ws[1]: c.font=Font(bold=True,color='FFFFFF');c.fill=PatternFill('solid',fgColor='21516A')
    for r in rows:ws.append([safe(r.get(c)) for c in cols])
    ws.freeze_panes='A2';ws.auto_filter.ref=ws.dimensions
    from openpyxl.utils import get_column_letter
    for i,c in enumerate(cols,1):ws.column_dimensions[get_column_letter(i)].width=min(48,max(15,len(c)+2))
    x=io.BytesIO();wb.save(x)
    st.download_button('Excel report',x.getvalue(),file_name=key+'.xlsx',mime='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',key='x'+key)
    # A compact PDF uses vertical field/value blocks to avoid unreadably narrow tables with many columns.
    b=io.BytesIO();style=getSampleStyleSheet();story=[Paragraph('RDU &amp; FTAD | '+escape(key.replace('_',' ').title()),style['Title']),Paragraph('Generated '+today().isoformat()+' · Internal monitoring',style['Normal']),Spacer(1,10)]
    def para(v):return Paragraph(escape(str(v if v is not None else '')).replace('\n','<br/>'),style['BodyText'])
    for i,r in enumerate(rows,1):
        story.append(Paragraph('Record '+str(i),style['Heading3']))
        t=Table([[para(c),para(r.get(c))] for c in cols],colWidths=[145,570],hAlign='LEFT')
        t.setStyle(TableStyle([('BACKGROUND',(0,0),(0,-1),colors.HexColor('#E8F1F5')),('VALIGN',(0,0),(-1,-1),'TOP'),('GRID',(0,0),(-1,-1),.25,colors.lightgrey)]))
        story.extend([t,Spacer(1,8)])
    try:
        SimpleDocTemplate(b,pagesize=landscape(A4),leftMargin=30,rightMargin=30,topMargin=24,bottomMargin=24).build(story)
        st.download_button('PDF report',b.getvalue(),file_name=key+'.pdf',mime='application/pdf',key='p'+key)
    except Exception: st.warning('PDF export could not format all records; use Excel or a narrower filter.')

def overview(st,tx,docs,settings,show_table):
    rows=[]; offices={}
    for t in tx:
        if not active(t):continue
        p=progress(t,docs)
        if not p['open_docs'] and t.get('required_docs') is None and t['expense_type']!='Procurement':continue
        rows.append({'Tracking ID':tracking(t),'Activity':t['activity'],'Expense':t['particulars'],'Completed / applicable':f"{p['done']}/{p['total']}" if t.get('required_docs') is not None else 'Not configured','Current documents':p['current_docs'],'Current document offices':p['offices'],'Awaiting acknowledgment':p['awaiting_receipt'],'Longest office days':p['age'],'Next unresolved requirement':p['next'],'Alert':indicator(p['age'],settings)})
        for d in p['open_docs']:
            q=offices.setdefault(d['office'],{'Office':d['office'],'Open documents':0,'Days sum':0,'Known dates':0,'Follow-up / urgent':0})
            q['Open documents']+=1; a=doc_age(d)
            if a is not None:q['Days sum']+=a;q['Known dates']+=1;q['Follow-up / urgent']+=int(indicator(a,settings) in ('Follow up','Urgent'))
    st.subheader('Automatic document-driven procurement tracking')
    show_table(rows)
    st.caption('Current locations are recorded individual document offices, not inferred physical custody. “Next unresolved” is the first uncompleted item of the confirmed ordered plan, not official approval.')
    st.subheader('Office bottlenecks')
    show_table([{'Office':q['Office'],'Open documents':q['Open documents'],'Average known days':round(q['Days sum']/q['Known dates'],1) if q['Known dates'] else None,'Follow-up / urgent':q['Follow-up / urgent']} for q in sorted(offices.values(),key=lambda q:-q['Open documents'])])
    if offices:st.bar_chart([{'Office':k,'Open documents':v['Open documents']} for k,v in offices.items()],x='Office',y='Open documents')
    return rows

def render(st,page,snap,fs,tx,extra,docs,rpc,mutate,show_table,download,role,unit,fy):
    can_edit=role in ('admin','rdu','ftad')
    parent={t['id']:t for t in tx}
    docs=[d for d in docs if d['tx_id'] in parent]
    def write(action,payload):mutate(action,payload,'tracker_v8_write')
    def choose(label,items,key,deep=False):
        opts={tracking(t)+' · '+t['particulars']:t for t in items}
        q=st.query_params.get('track') if deep else None
        idx=next((i for i,v in enumerate(opts.values()) if tracking(v)==q),None)
        val=st.selectbox(label,list(opts),index=idx,key=key)
        return opts.get(val)
    def rev(t):return {'id':t['id'],'revision':t['revision']}
    if page=='Automatic procurement tracker':
        st.title('Document-driven procurement tracker')
        overview(st,tx,docs,extra,show_table)
        t=choose('Select procurement activity', [x for x in tx if not x.get('recycled')],'v8plan',deep=True)
        if not t:return
        p=progress(t,docs);st.subheader(t['particulars']);st.write('**Current documents:** '+p['current_docs']);st.write('**Current recorded offices:** '+p['offices']);st.write('**Next unresolved:** '+p['next'])
        if p['fraction'] is not None: st.progress(p['fraction'],text=f"{p['done']} of {p['total']} applicable document categories complete")
        show_table(p['rows'])
        st.caption('A suggested template is not a mandatory checklist. Confirm and order applicable codes; a marked Not applicable document is excluded from progress. All recorded open documents remain visible.')
        if can_edit and not t['archived']:
            supplier_options={str(s['id']):s['name'] for s in extra['suppliers'] if s['unit']==t['unit'] and s['active']}
            choices=['']+list(supplier_options)
            old=t.get('required_docs')
            with st.form('plan'+str(t['id'])+str(t['revision'])):
                plan=st.multiselect('Applicable document types (select in workflow order)',list(TYPES),default=old if old is not None else template(t),format_func=lambda k:TYPES[k])
                order=st.text_input('Optional explicit order (comma-separated codes, leave blank to use selection order)',help='Codes: '+', '.join(TYPES))
                start=st.date_input('Planned start',value=date.fromisoformat(t['planned_start']) if t.get('planned_start') else None,min_value=date(1900,1,1),max_value=date(2199,12,31))
                end=st.date_input('Planned end',value=date.fromisoformat(t['planned_end']) if t.get('planned_end') else None,min_value=date(1900,1,1),max_value=date(2199,12,31))
                sid=st.selectbox('Supplier',choices,index=choices.index(str(t.get('supplier_id'))) if str(t.get('supplier_id')) in choices else 0,format_func=lambda v:supplier_options.get(v,'Not selected'))
                qty=st.number_input('Expected delivery quantity (0 = not tracked)',min_value=0.0,value=float(t.get('expected_qty') or 0),step=1.0)
                qu=st.text_input('Quantity unit (set, piece, etc.)',t.get('quantity_unit') or '')
                verify=st.checkbox('Confirmed applicable document types and order')
                go=st.form_submit_button('Save document plan')
            if go:
                ordered=[x.strip() for x in order.split(',')] if order.strip() else plan
                if not verify or len(ordered)!=len(plan) or set(ordered)!=set(plan):st.error('Confirm the plan; explicit order must contain each selected code once.')
                else:write('plan',{**rev(t),'required_docs':ordered,'planned_start':start.isoformat() if start else None,'planned_end':end.isoformat() if end else None,'supplier_id':int(sid) if sid else None,'expected_qty':str(qty) if qty else None,'quantity_unit':qu})
        st.subheader('Tracking QR code')
        url=st.text_input('Approved Streamlit app URL (HTTPS)',placeholder='https://your-app.streamlit.app')
        if url:
            u=urlsplit(url.strip())
            if u.scheme!='https' or not u.hostname or u.username or u.password:st.error('Enter an HTTPS app address without credentials.')
            else:
                import qrcode
                target=urlunsplit((u.scheme,u.netloc,u.path,urlencode({'track':tracking(t)}),''))
                img=qrcode.make(target);buf=io.BytesIO();img.save(buf,format='PNG')
                st.image(buf.getvalue(),width=180);st.download_button('Download QR PNG',buf.getvalue(),file_name=tracking(t)+'.png')
                st.caption('QR contains the app URL and tracking ID only. Sign-in and unit access remain required.')
    elif page=='Document movement & receipt':
        st.title('Document movement and receipt')
        if role=='receiver':st.info('Receipt acknowledgment office: '+str(extra.get('office') or 'Not assigned'))
        opts={tracking(parent[d['tx_id']])+' · '+TYPES[d['kind']]+' #'+str(d['id']):d for d in docs if not parent[d['tx_id']]['archived']}
        selected=st.selectbox('Select document',list(opts),index=None)
        if selected:
            d=opts[selected];t=parent[d['tx_id']]
            st.write('**Recorded office:** '+d['office']+' · '+d['status'])
            st.write('**Receipt:** '+(str(d.get('ack_by'))+' · '+str(d.get('ack_at')) if d.get('ack_at') else 'Not acknowledged'))
            if can_edit:
                with st.form('transfer'+str(d['id'])+str(t['revision'])):
                    office=st.text_input('Send to office (match receiving account office label)')
                    dt=st.date_input('Actual transfer date',today(),max_value=today())
                    note=st.text_area('Transfer reference / remarks')
                    go=st.form_submit_button('Record transfer')
                if go:write('transfer',{**rev(t),'doc_id':d['id'],'office':office,'actual_date':dt.isoformat(),'remarks':note})
            if role=='receiver' and d['office'].strip().lower()==str(extra.get('office') or '').strip().lower() and not d.get('ack_at') and d['status'] in ('Submitted','Received / under review'):
                if st.button('Acknowledge physical receipt',type='primary'):write('ack',{**rev(t),'doc_id':d['id']})
            show_table([m for m in extra['movements'] if m['doc_id']==d['id']])
            versions={str(v['id'])+' · '+v['filename']+' · '+v['saved_at']:v for v in extra['versions'] if v['doc_id']==d['id']}
            v=st.selectbox('Prior supporting file versions',list(versions),index=None)
            if v and st.button('Prepare prior version download'):
                file=rpc('tracker_v8_version',{'vid':versions[v]['id']});st.download_button('Download prior version',base64.b64decode(file['data']),file_name=file['name'])
        st.caption('Moves and receipts are recorded by users. Pre-upgrade history is available in the expense transaction; no historical acknowledgment is fabricated.')
    elif page=='Suppliers':
        st.title('Supplier registry')
        relevant=[s for s in extra['suppliers'] if unit=='All' or s['unit']==unit]
        show_table(relevant)
        if can_edit:
            opts={'New supplier':{}};opts.update({s['unit']+' · '+s['name']+' (#'+str(s['id'])+')':s for s in relevant})
            sel=st.selectbox('Supplier record',list(opts));s=opts[sel]
            # Hold original revision across reruns until selection changes.
            key='sup_'+sel
            if st.session_state.get('sup_key')!=key:st.session_state.sup_key=key;st.session_state.sup_row=dict(s)
            s=st.session_state.sup_row
            units=['RDU','FTAD'] if role=='admin' else [role.upper()]
            with st.form(key):
                su=st.selectbox('Unit',units,index=units.index(s.get('unit',units[0])),disabled=bool(s))
                name=st.text_input('Supplier / company name',s.get('name',''));contact=st.text_input('Authorized business contact',s.get('contact',''));ref=st.text_input('Supplier reference',s.get('reference',''));enabled=st.checkbox('Active',value=s.get('active',True));go=st.form_submit_button('Save supplier')
            if go:
                # Clear cached supplier editor only on successful mutation via app mutate.
                write('supplier',{'supplier_id':s.get('id'),'revision':s.get('revision'),'unit':su,'name':name,'contact':contact,'reference':ref,'active':enabled})
    elif page=='Deliveries & financial postings':
        st.title('Partial deliveries, obligations and disbursements')
        t=choose('Expense transaction',[x for x in tx if not x.get('recycled')],'v8post')
        if not t:return
        events=[e for e in extra['events'] if e['tx_id']==t['id']]
        st.write('**Obligated:** ₱'+money(t['obligated'])+' · **Disbursed:** ₱'+money(t['paid'])+' · **Unpaid:** ₱'+money(t['obligated']-t['paid']))
        delivered=sum(float(e['quantity']) for e in events if e['kind']=='Delivery')
        st.write('**Delivered:** '+str(delivered)+' / '+str(t.get('expected_qty') or 'Not set')+' '+str(t.get('quantity_unit') or ''))
        show_table(events)
        st.caption('Financial postings increase existing cumulative totals atomically; previous v5–v7 totals are opening balances, not recreated as individual postings. Do not enter previously recorded amounts again.')
        if can_edit and not t['archived']:
            kind=st.radio('Post event',['Obligation','Payment','Delivery'],horizontal=True)
            with st.form('post'+str(t['id'])+str(t['revision'])+kind):
                ref=st.text_input('Unique posting / receipt / installment reference')
                dt=st.date_input('Actual posting date',today(),max_value=today())
                amount=st.text_input('Incremental amount (PHP)','0.00') if kind!='Delivery' else '0'
                qty=st.number_input('Delivered quantity',min_value=0.0,step=1.0) if kind=='Delivery' else 0
                note=st.text_area('Remarks / supporting reference')
                ok=st.checkbox('Confirm this is a new, unrecorded increment')
                go=st.form_submit_button('Record posting',type='primary')
            if go:
                if not ok:st.error('Confirm new increment.')
                else:
                    try:write('event',{**rev(t),'kind':kind,'actual_date':dt.isoformat(),'amount':cents(amount),'quantity':str(qty),'reference':ref,'remarks':note})
                    except ValueError as e:st.error(str(e))
    elif page=='Activity calendar & alerts':
        st.title('Activity calendar and follow-up alerts')
        month=st.selectbox('Planned month',['All']+list(range(1,13)))
        quarter=st.selectbox('Planned quarter',['All',1,2,3,4])
        planned=[]
        for t in tx:
            if not active(t):continue
            dt=t.get('planned_start') or t.get('due')
            if month!='All' and (not dt or int(dt[5:7])!=month):continue
            if quarter!='All' and (not dt or (int(dt[5:7])-1)//3+1!=quarter):continue
            planned.append({'Tracking ID':tracking(t),'Activity':t['activity'],'Expense':t['particulars'],'Start':t.get('planned_start'),'End':t.get('planned_end'),'Target':t.get('due'),'Estimate PHP':numeric(t['estimate'])})
        show_table(sorted(planned,key=lambda r:r['Start'] or r['Target'] or '9999'))
        st.subheader('Notifications · follow-up queue')
        notices=[]
        for d in docs:
            if not active(parent[d['tx_id']]):continue
            days=doc_age(d);flag=indicator(days,extra)
            if flag in ('Monitor','Follow up','Urgent') or d['status']=='Returned for correction':
                notices.append({**doc_report(d,parent[d['tx_id']]),'Alert':flag if d['status']!='Returned for correction' else 'Returned / '+flag})
        for t in tx:
            if overdue(t):notices.append({'Tracking ID':tracking(t),'Activity':t['activity'],'Expense particulars':t['particulars'],'Alert':'Target date passed'})
        # Normalize heterogeneous notice rows for table display only.
        show_table(notices)
        st.caption('In-app alerts, not email/SMS. Aging thresholds are configurable internal monitoring rules.')
    elif page=='Reports & backup':
        st.title('Reports and backup')
        choice=st.selectbox('Report',['Fund utilization','Expense register','Document submissions','Individual postings','Office movement'])
        month=st.selectbox('Transaction initiated month',['All']+list(range(1,13)))
        quarter=st.selectbox('Transaction initiated quarter',['All',1,2,3,4])
        filtered=[t for t in tx if (month=='All' or int(t['initiated'][5:7])==month) and (quarter=='All' or (int(t['initiated'][5:7])-1)//3+1==quarter)]
        ids={t['id'] for t in filtered}
        if choice=='Fund utilization':
            rows=[{'Fund':fund_id(f['id']),'Unit':f['unit'],'Activity':f['activity'],'Allocation PHP':numeric(f['allocation']),'Obligated PHP':numeric(f['obligated']),'Disbursed PHP':numeric(f['paid']),'Unobligated PHP':numeric(f['available']),'Unpaid PHP':numeric(f['unpaid']),'Obligation utilization':pct(f['obligated'],f['allocation'])} for f in fund_rows(fs,tx)]
            st.caption('Fund utilization always reflects cumulative totals for selected funds, not month/quarter-filtered transactions.')
        elif choice=='Expense register':
            rows=[{'Tracking ID':tracking(t),'Activity':t['activity'],'Expense':t['particulars'],'Estimated PHP':numeric(t['estimate']),'Obligated PHP':numeric(t['obligated']),'Paid PHP':numeric(t['paid']),'Status':t['status'],'Recycled':t.get('recycled',False)} for t in filtered]
        elif choice=='Document submissions':rows=[doc_report(d,parent[d['tx_id']]) for d in docs if d['tx_id'] in ids]
        elif choice=='Individual postings':rows=[{**e,'amount':numeric(e['amount'])} for e in extra['events'] if e['tx_id'] in ids]
        else:rows=[m for m in extra['movements'] if m['tx_id'] in ids]
        show_table(rows);download(rows,'v8_'+choice.lower().replace(' ','_')+'.csv');exports(st,rows,'v8_'+choice.lower().replace(' ','_'))
        if role=='admin':
            st.subheader('Metadata export for administrator')
            st.caption('Authorized local backup of visible metadata only. It is NOT a complete database backup; file bytes/auth accounts are omitted. Use the approved PostgreSQL backup procedure in UPGRADE_V8.md for recovery.')
            if st.checkbox('I am authorized to export internal records'):
                # Use complete admin scope; explicit confirmation.
                data={'funds':snap['funds'],'transactions':snap['transactions'],'submissions':rpc('tracker_submission_list'),'v8':extra}
                st.download_button('Export metadata JSON',json.dumps(data,ensure_ascii=False,indent=2).encode(),file_name='tracker_metadata.json')
    elif page=='Recycle bin':
        st.title('Recycle bin')
        st.caption('Recycled expenses preserve recorded obligations and payments until formally corrected; recycled funds must have no linked expenses. Document files remain retained.')
        if not can_edit:st.info('Read-only access.')
        raw_fs=[f for f in snap['funds'] if (unit=='All' or f['unit']==unit) and (fy=='All' or str(f['fy'])==fy)]
        raw_tx=[t for t in snap['transactions'] if t['fund_id'] in {f['id'] for f in raw_fs}]
        raw_parents={t['id']:t for t in raw_tx}
        items={}
        for f in raw_fs:
            if f.get('recycled'):items['Fund '+fund_id(f['id'])]=('restore_fund',rev(f))
        for t in raw_tx:
            if t.get('recycled'):items['Expense '+tracking(t)]=('restore_tx',rev(t))
        for d in extra['recycled_docs']:
            if d['tx_id'] in raw_parents:items['Document '+str(d['id'])+' · '+TYPES[d['kind']]]=('restore_doc',{**rev(raw_parents[d['tx_id']]),'doc_id':d['id']})
        selected=st.selectbox('Recycled record',list(items),index=None)
        if selected and can_edit and st.button('Restore selected record'):write(*items[selected])
    elif page=='Administration':
        st.title('User management and system settings')
        if role!='admin':st.stop()
        a,b,c=extra['thresholds']
        with st.form('settings'):
            x=st.number_input('Monitor from days',1,365,a);y=st.number_input('Follow-up from days',1,365,b);z=st.number_input('Urgent from days',1,365,c)
            ok=st.form_submit_button('Save alert thresholds')
        if ok:
            if not x<y<z:st.error('Thresholds must increase.')
            else:write('settings',{'monitor':x,'followup':y,'urgent':z})
        st.subheader('Authorized account profiles')
        show_table(extra['profiles'])
        st.caption('First create the individual user in Supabase Authentication, then copy their UUID. Do not share passwords. Receiver access includes read access to the assigned unit and acknowledgment only for their assigned office.')
        options={'New user profile':{}};options.update({p['display_name']+' · '+p['user_id']:p for p in extra['profiles']})
        select=st.selectbox('Account profile',list(options));p=options[select]
        roles=['admin','rdu','ftad','chief','management','auditor','receiver']
        with st.form('profile'+select):
            uid=st.text_input('Auth user UUID',p.get('user_id',''),disabled=bool(p));name=st.text_input('Display name',p.get('display_name',''))
            r=st.selectbox('Role',roles,index=roles.index(p.get('role','rdu')))
            u=st.selectbox('Receiver assigned unit',['RDU','FTAD'],index=1 if p.get('access_unit')=='FTAD' else 0)
            office=st.text_input('Receiver office',p.get('assigned_office') or '');enabled=st.checkbox('Active',value=p.get('active',True))
            ok=st.form_submit_button('Save account profile')
        if ok:write('profile',{'user_id':uid,'display_name':name,'role':r,'access_unit':u if r=='receiver' else None,'office':office if r=='receiver' else None,'active':enabled})
