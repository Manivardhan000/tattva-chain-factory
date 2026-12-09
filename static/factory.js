const $=id=>document.getElementById(id);
let key='',state,tab='Inventory',report=null,lastCode='';
const esc=v=>String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const screens={
 Inventory:'all',Receive:'production',Produce:'production','Quality release':'quality',Dispatch:'dispatch',
 'Trace & recall':'all','Recall follow-up':'quality','Excel import':'write','Audit':'all','Staff':'admin'
};
async function api(path,method='GET',data,raw=false){
 const headers={'X-Factory-Key':key};
 const options={method,headers};
 if(data!==undefined){if(data instanceof Blob)options.body=data;else{headers['Content-Type']='application/json';options.body=JSON.stringify(data)}}
 const r=await fetch('/api/factory'+path,options);
 if(!r.ok){const j=await r.json();throw Error(typeof j.detail==='string'?j.detail:'Check the required fields, IDs and quantities.')}
 return raw?r.blob():r.json();
}
const button=(text,fn)=>{const b=document.createElement('button');b.className='btn secondary';b.textContent=text;b.onclick=()=>run(fn);return b};
async function run(fn){$('message').textContent='';try{await fn()}catch(e){$('message').textContent=e.message}}
function table(rows,cols){if(!rows.length)return '<p class="muted">No records.</p>';return '<div class="scroll"><table><thead><tr>'+cols.map(([t])=>'<th>'+esc(t)+'</th>').join('')+'</tr></thead><tbody>'+rows.map(r=>'<tr>'+cols.map(([,f])=>'<td>'+esc(f(r))+'</td>').join('')+'</tr>').join('')+'</tbody></table></div>'}
function form(title,fields,submit,fn){
 const box=document.createElement('section');box.innerHTML='<h2>'+esc(title)+'</h2><form></form>';const f=box.querySelector('form');
 for(const [name,label,type='text',opts] of fields){
 const l=document.createElement('label');l.textContent=label;const el=document.createElement(type==='select'?'select':type==='textarea'?'textarea':'input');
 if(type==='select'){for(const o of opts)el.add(new Option(o,o))}else if(type!=='textarea')el.type=type;
 el.name=name;el.required=type!=='fileOptional';if(type==='fileOptional'){el.type='file';el.accept='.pdf'}
 if(type==='number'){el.min=name==='returned_total'?'0':'1';el.step='1'}
 l.append(el);f.append(l)}
 const b=document.createElement('button');b.className='btn';b.textContent=submit;f.append(b);
 f.onsubmit=e=>{e.preventDefault();if(b.disabled)return;b.disabled=true;run(async()=>{try{await fn(Object.fromEntries(new FormData(f)))}finally{b.disabled=false}})};
 $('screen').append(box);return f;
}
async function refresh(){state=await api('');$('who').textContent=state.actor+' · '+state.role;$('logout').hidden=false;draw()}
function login(){$('message').textContent='';$('label').replaceChildren();key='';state=null;report=null;lastCode='';tab='Inventory';$('tabs').replaceChildren();$('screen').replaceChildren();$('logout').hidden=true;$('who').textContent='Factory operations';form('Staff sign-in',[['key','Factory access key','password']],'Open workspace',async d=>{key=d.key;await refresh()})}
$('logout').onclick=login;
function dl(blob,name){const a=document.createElement('a');a.href=URL.createObjectURL(blob);a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(a.href),10000)}
const lotCols=[['Lot / batch',r=>r.code],['Item',r=>r.item],['Supplier',r=>r.supplier||'—'],['On hand',r=>r.remaining+(r.kind==='receipt'?' g':' packs')],['Status',r=>r.held?'On hold':r.released?'Released':r.kind==='receipt'?'Received':'Pending QC']];
const shipCols=[['Shipment',r=>r.code],['Batch',r=>r.batch],['Distributor',r=>r.distributor],['Contact',r=>r.contact],['Sent',r=>r.quantity],['Returned',r=>r.returned]];
async function save(op){await api('/events','POST',op);report=null;tab='Inventory';await refresh();$('message').textContent='Saved to the signed factory ledger.'}
function reportCsv(){
 const rows=[['Record','ID','Item / distributor','Quantity','Unit','Contact','Supplier / batch','Returned packs','Acknowledged recalls']];
 for(const [kind,lots] of [['Source or affected',report.affected],['Upstream',report.upstream]])for(const l of lots)rows.push([kind,l.code,l.item,l.remaining,l.kind==='receipt'?'g':'packs','',l.supplier||'','','']);
 for(const s of report.shipments)rows.push(['Shipment',s.code,s.distributor,s.quantity,'packs',s.contact,s.batch,s.returned,Object.keys(s.acknowledgements).join(', ')]);
 const q=v=>'"'+String(v).replace(/^[=+@\t\r-]/,"'$&").replaceAll('"','""')+'"';
 dl(new Blob(['\uFEFF'+rows.map(r=>r.map(q).join(',')).join('\r\n')],{type:'text/csv;charset=utf-8'}),'trace-'+lastCode+'.csv');
}
function draw(){
 const s=$('screen');s.replaceChildren();$('tabs').replaceChildren();
 for(const [t,role] of Object.entries(screens)){if(!(role==='all'||state.role==='admin'||role===state.role||(role==='write'&&state.role!=='viewer')))continue;
 const b=button(t,()=>{tab=t;draw()});b.setAttribute('aria-current',String(tab===t));$('tabs').append(b)}
 const code=(label='ID')=>['code',label],qty=label=>['quantity',label,'number'];
 if(tab==='Inventory'){
 s.innerHTML='<h2>Stock on hand</h2>'+table(state.lots,lotCols)+'<h2>Shipments</h2>'+table(state.shipments,shipCols);
 if(state.lots.length)form('Print a batch label',[['id','Lot or batch','select',state.lots.map(l=>l.code)]],'Print QR label',async d=>{
 const l=state.lots.find(x=>x.code===d.id);$('label').innerHTML='<h2>'+esc(l.item)+'</h2><p>'+esc(l.code)+'</p><img alt="Batch QR">';const img=$('label').querySelector('img');img.src='/api/factory/label/'+encodeURIComponent(l.code);await img.decode();window.print()});
 for(const l of state.lots.filter(x=>x.document_hash))s.append(button('Download quality report · '+l.code,async()=>dl(await api('/documents/'+l.document_hash,'GET',undefined,true),l.code+'.pdf')));
 }else if(tab==='Receive')form('Receive raw material',[code('Supplier lot ID'),['item','Material'],['supplier','Supplier'],qty('Received weight in grams')],'Record receipt',d=>save({...d,kind:'receipt'}));
 else if(tab==='Produce')form('Create production batch',[code('New batch ID'),['item','Finished product'],qty('Packs produced'),['inputs','Input ID and amount, one per line. Example CH-17,5000. Use grams for raw lots and packs for finished batches.','textarea']],'Record production',d=>{
 const inputs=d.inputs.trim().split(/\r?\n/).map(line=>{const parts=line.split(',');if(parts.length!==2)throw Error('Use ID,quantity on each input line');return {code:parts[0].trim(),quantity:Number(parts[1])}});return save({...d,kind:'batch',inputs})});
 else if(tab==='Quality release')form('Approve a batch',[code('Batch ID'),['evidence','Inspection result or lab reference'],['pdf','Lab report PDF (optional, up to 3 MB)','fileOptional']],'Approve release',async({pdf,...d})=>{let h=null;if(pdf.size)h=(await api('/documents','POST',pdf)).hash;await save({...d,kind:'release',document_hash:h})});
 else if(tab==='Dispatch')form('Record shipment',[code('Shipment ID'),['batch','Released batch ID'],['distributor','Distributor'],['contact','Distributor phone or email'],qty('Packs dispatched')],'Record shipment',d=>save({...d,kind:'shipment'}));
 else if(tab==='Trace & recall'){
 form('Run a mock recall or trace a complaint',[['source','Raw lot or finished batch ID']],'Trace batch',async d=>{report=await api('/trace/'+encodeURIComponent(d.source));lastCode=d.source;draw()});
 if(report){const box=document.createElement('div');box.innerHTML='<h2>Source and affected stock</h2>'+table(report.affected,lotCols)+'<h2>Inputs traced backwards</h2>'+table(report.upstream,lotCols)+'<h2>Exposed shipments</h2>'+table(report.shipments,shipCols);s.append(box,button('Export trace report',reportCsv));
 if(['admin','quality'].includes(state.role))form('Open a live recall for '+lastCode,[code('Recall ID'),['reason','Reason for holding all affected stock']],'Place affected stock on hold',d=>save({...d,kind:'recall',source:lastCode}))}
 }else if(tab==='Recall follow-up'){
 s.innerHTML='<h2>Open recalls</h2>'+table(state.recalls,[['Recall',r=>r.code],['Source',r=>r.source],['Reason',r=>r.reason],['Shipments',r=>r.shipments.join(', ')]]);
 for(const r of state.recalls){const h=document.createElement('h3');h.textContent=r.code;s.append(h);const box=document.createElement('div');box.innerHTML=table(state.shipments.filter(x=>r.shipments.includes(x.code)),[...shipCols,['Acknowledgement',x=>x.acknowledgements[r.code]?.note||'Awaiting response']]);s.append(box)}
 form('Log distributor acknowledgement or return',[code('Recall ID'),['shipment','Shipment ID'],['returned_total','Total packs returned so far','number'],['note','Who responded and what they confirmed']],'Save follow-up',d=>save({...d,kind:'followup'}));
 }else if(tab==='Audit'){s.append(button('Verify all factory signatures',async()=>{const a=await api('/audit');$('message').textContent=a.events+' signatures verified. Latest hash '+a.head}))}
 else if(tab==='Excel import'){s.innerHTML='<h2>Import purchase, production and dispatch records</h2><p>Keep all three template sheets. Fill only the sheets for your role. Repeat production batch details for each input. Quality release happens before dispatch.</p><a href="/api/factory/template" download="Factory-template.xlsx">Download Excel template</a>';form('Upload completed template',[['file','Excel workbook','file']],'Import workbook',async d=>{const res=await api('/import','POST',d.file);await refresh();$('message').textContent=res.imported+' records imported.'})}
 else if(tab==='Staff'){form('Create a staff account',[['name','Unique staff ID'],['role','Role','select',['production','quality','dispatch','viewer']]],'Create access key',async d=>{const r=await api('/staff','POST',d);$('message').textContent='Copy this staff key now: '+r.key});form('Revoke staff access',[['name','Staff ID']],'Revoke key',async d=>{await api('/staff/'+encodeURIComponent(d.name),'DELETE');$('message').textContent='Access revoked.'})}
}
login();
