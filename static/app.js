const main=document.querySelector('#main'), modal=document.querySelector('#modal'), content=document.querySelector('#dialogContent');
let data, current, view='overview', secret='', requestNumber=0;
const esc=v=>String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const short=h=>esc(h.slice(0,12))+'…', date=t=>new Date(t).toLocaleString(undefined,{day:'numeric',month:'short',year:'numeric',hour:'2-digit',minute:'2-digit'});
const pidUrl=id=>'/api/products/'+encodeURIComponent(id);
const badge=s=>`<span class="pill">${esc(s)}</span>`;
const btn=(id,label,cls='')=>`<button class="btn ${cls}" data-action="${id}">${label}</button>`;
const glyph=b=>{const n=data.categories.indexOf(b.category);return `<span aria-hidden="true" class="swatch c${n}">${['▧','⌁','❧','◇','⬡'][n]||'◇'}</span>`};
async function api(path,options={}){
 const r=await fetch(path,{cache:'no-store',...options}); const j=await r.json();
 if(!r.ok)throw Error(typeof j.detail==='string'?j.detail:'Please check the form fields.');
 return j;
}
function popup(html){content.innerHTML=html;if(!modal.open)modal.showModal()}
document.querySelector('.close').onclick=()=>modal.close();
function heading(label,title,action=''){return `<div class="row"><div><span class="eyebrow">${label}</span><h1>${esc(title)}</h1></div>${action}</div>`}
function productRow(b){return `<button class="item" data-product="${esc(b.product)}">${glyph(b)}<span><b>${esc(b.name)}</b><small>${esc(b.location)}</small></span>${badge(data.stages[b.stage])}</button>`}
function overview(){
 const counts=data.stages.map((_,i)=>data.products.filter(b=>b.stage===i).length),peak=Math.max(1,...counts);
 return heading('OPERATIONS','Chain overview',data.replica?'':btn('new','＋ Register product'))+
 `<section class="hero"><div><div class="eyebrow">PRODUCT PASSPORTS</div><h2>Trace the journey.</h2><p>Follow a product from its source to recovery.</p>${btn('lookup','Find a passport','lime')}</div><img src="/static/parcel.svg" alt=""></section>
 <div class="stats">${[['Registered products',data.products.length],['Signed events',data.total],['Completed lifecycles',counts[5]]].map(([k,v])=>`<div class="stat"><span>${k}</span><strong>${v}</strong></div>`).join('')}</div>
 <div class="columns"><section class="panel"><div class="row"><h2>Recent products</h2><button class="textbtn" data-view="registry">View all</button></div>${data.products.slice(0,5).map(productRow).join('')||'<p>Register your first product to start a journey.</p>'}</section>
 <section class="panel"><h2>Lifecycle distribution</h2><small>Products at each current stage</small><div class="chart">${counts.map((n,i)=>`<div class="bar"><span>${data.stages[i]}</span><span class="track"><i style="width:${100*n/peak}%"></i></span><b>${n}</b></div>`).join('')}</div></section></div>`
}
function registry(){
 main.innerHTML=heading('OPERATIONS','Product registry',data.replica?'':btn('new','＋ Register product'))+`<div class="toolbar"><input id="query" aria-label="Search products" placeholder="Search name, location or product ID"><select id="filter" aria-label="Filter by stage"><option value="">All stages</option>${data.stages.map((s,i)=>`<option value="${i}">${s}</option>`).join('')}</select></div><div class="grid" id="cards"></div>`;
 function filter(){const q=document.querySelector('#query').value.toLowerCase(),stage=document.querySelector('#filter').value;
 document.querySelector('#cards').innerHTML=data.products.filter(b=>[b.name,b.location,b.product].join(' ').toLowerCase().includes(q)&&(stage===''||String(b.stage)===stage)).map(b=>`<button class="card" data-product="${esc(b.product)}"><div class="row">${glyph(b)}${badge(data.stages[b.stage])}</div><div><small class="mono">${esc(b.product)}</small><h2>${esc(b.name)}</h2></div><span class="muted">${esc(b.category)} · ${esc(b.location)}</span></button>`).join('')||'<p>No matching products.</p>'}
 document.querySelector('#query').oninput=filter;document.querySelector('#filter').onchange=filter;filter();
}
function proof(b){return `<details><summary>Block proof</summary><div class="mono proof">Hash · ${esc(b.hash)}<br>Previous · ${esc(b.previous)}<br>Signature · ${esc(b.signature)}</div></details>`}
function event(b,link=false){return `<article class="event"><small>Block ${b.height} · ${date(b.time)}</small><h3>${esc(data.stages[b.stage])}${link?' · '+esc(b.name):''}</h3><p>${esc(b.note)}</p><small>${esc(b.actor)} · ${esc(b.location)}</small>${proof(b)}${link?`<button class="textbtn" data-product="${esc(b.product)}">Open passport</button>`:''}</article>`}
async function passport(id,n){
 let history=await api(pidUrl(id));if(n!==requestNumber)return;
 current=history.at(-1);const b=current,url=pidUrl(id)+'/qr.svg';
 main.innerHTML=heading('PRODUCT PASSPORT',b.name)+`<div class="row"><span class="mono">${esc(b.product)} · ${esc(b.category)}</span>${badge(data.stages[b.stage])}</div><div class="passport"><section class="panel"><div class="row"><h2>Product journey</h2>${btn('verify','Verify ledger','secondary')}</div>${history.map(v=>event(v)).join('')}${!data.replica&&b.stage<5?btn('advance','Record '+esc(data.stages[b.stage+1])):''}</section><section class="panel"><h2>Product identity</h2><img class="qr" alt="Scan to open this product passport" src="${url}"><div><a class="btn secondary" download="${esc(id)}.svg" href="${url}">Save QR label</a></div></section></div>`;
}
async function explorer(n){
 main.innerHTML=heading('NETWORK','Ledger explorer',btn('verify','Verify signatures'))+`<section class="panel wide"><h2>Authority public key</h2><p class="mono">${esc(data.authority)}</p><small>${esc(data.sync)}</small></section><section class="panel wide"><h2>Signed blocks</h2><div id="blocks"></div><button class="btn secondary" id="more">Load blocks</button></section>`;
 let after=0;const more=document.querySelector('#more');
 async function page(){more.disabled=true;try{const r=await api('/api/blocks?after='+after);if(n!==requestNumber)return;document.querySelector('#blocks').insertAdjacentHTML('beforeend',r.blocks.map(b=>event(b,true)).join('')||'<p>No more blocks.</p>');after+=r.blocks.length;more.hidden=after>=data.total;more.style.display=more.hidden?'none':''}finally{more.disabled=false}}
 more.onclick=()=>page().catch(fail);await page();
}
function fail(e){popup(`<h2>Unable to complete action</h2><p class="alert">${esc(e.message)}</p>`)}
async function render(){
 const n=++requestNumber;
 try{const fresh=await api('/api/workspace');if(n!==requestNumber)return;data=fresh;
 document.querySelector('#factoryLink').style.display=data.replica?'none':'';document.querySelector('#node').textContent=data.replica?'Replica · '+data.sync:'Signing node online';
 view=location.pathname.startsWith('/p/')?'passport':location.hash.slice(1)||'overview';
 document.querySelectorAll('nav button').forEach(b=>b.classList.toggle('active',b.dataset.view===view));
 if(view==='registry')registry();else if(view==='ledger')await explorer(n);else if(view==='passport')await passport(decodeURIComponent(location.pathname.slice(3)),n);else main.innerHTML=overview();
 }catch(e){if(n===requestNumber)main.innerHTML=`<h1>Workspace unavailable</h1><p>${esc(e.message)}</p><a href="/">Open overview</a>`}
}
function go(url){history.pushState({},'',url);window.scrollTo(0,0);render()}
function field(name,label,max=100){return `<label>${label}<input name="${name}" required maxlength="${max}"></label>`}
function writeForm(isNew){
 const snap=current;
 popup(`<h2>${isNew?'Register a product':'Record '+esc(data.stages[snap.stage+1])}</h2><form>${isNew?field('name','Product name')+`<label>Category<select name="category">${data.categories.map(c=>`<option>${esc(c)}</option>`).join('')}</select></label>`:''}${field('location','Location')}${field('actor','Responsible team or organisation')}<label>Event notes<textarea name="note" required maxlength="500" rows="2"></textarea></label><label>Operator key<input name="key" type="password" autocomplete="off" required></label><small>Product details and notes are visible to passport readers.</small><p class="alert" role="alert"></p><button class="btn">${isNew?'Register product':'Sign and record event'}</button></form>`);
 const f=content.querySelector('form');f.elements.key.value=secret;
 f.onsubmit=async e=>{e.preventDefault();const submit=f.querySelector('button');submit.disabled=true;
 const values=Object.fromEntries(new FormData(f)),key=values.key;delete values.key;if(!isNew)Object.assign(values,{expected:snap.hash,stage:snap.stage+1});
 try{const b=await api(isNew?'/api/products':pidUrl(snap.product)+'/events',{method:'POST',headers:{'Content-Type':'application/json','X-Operator-Key':key},body:JSON.stringify(values)});secret=key;modal.close();go('/p/'+b.product)}catch(e){f.querySelector('.alert').textContent=e.message}finally{submit.disabled=false}};
}
document.addEventListener('click',async e=>{
 const b=e.target.closest('button');if(!b)return;
 if(b.dataset.view)return go('/#'+b.dataset.view);
 if(b.dataset.product)return go('/p/'+b.dataset.product);
 try{switch(b.dataset.action){
 case 'new':return writeForm(true);case 'advance':return writeForm(false);
 case 'lookup':popup(`<h2>Find a passport</h2><form>${field('id','Product ID printed on the label')}<button class="btn">Open passport</button><p class="alert"></p></form>`);content.querySelector('form').onsubmit=async e=>{e.preventDefault();const id=e.target.elements.id.value.trim().toUpperCase();try{await api(pidUrl(id));modal.close();go('/p/'+encodeURIComponent(id))}catch(err){content.querySelector('.alert').textContent=err.message}};break;
 case 'verify':b.disabled=true;try{const v=await api('/api/verify');popup(v.ok?`<span class="eyebrow">INTEGRITY CHECK</span><h2>Ledger verified</h2><p>All ${v.height} blocks passed the signature, sequence and lifecycle checks.</p><br><small>Latest block hash</small><p class="mono">${esc(v.head)}</p>`:`<h2>Integrity check failed</h2><p>Block ${v.height} · ${esc(v.error)}</p>`)}finally{b.disabled=false}break;
 }}catch(err){fail(err)}
});
window.addEventListener('popstate',render);render();
