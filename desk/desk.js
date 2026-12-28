const $=id=>document.getElementById(id);
const icons={
 box:'M12 2 3 7v10l9 5 9-5V7z M3 7l9 5 9-5M12 12v10M7.5 4.5l9 5',
 spark:'M10 3c0 6-3 9-8 9 5 0 8 3 8 9 0-6 3-9 8-9-5 0-8-3-8-9z M19 2v6M16 5h6M19 17v5M16.5 19.5h5',
 chart:'M4 3v17h17 M9 15V9 M14 15V5 M19 15v-4',
 clock:'M3 12a9 9 0 1 0 2-5 M3 3v5h5 M12 7v6l3 2',
 truck:'M2 17V5h12v12H8 M2 17h2 M14 10h4l4 4v3h-1 M14 17h3 M8 17a2 2 0 1 1-4 0 2 2 0 1 1 4 0M21 17a2 2 0 1 1-4 0 2 2 0 1 1 4 0',
 edit:'M12 5H4v15h15v-8 M10 15l-1-1 1-4 8-8 4 4-8 8z M16 4l4 4',
 link:'M6 18 18 6 M6 6h12v12',go:'M4 12h16M14 6l6 6-6 6',
 arrow:'M12 20V4 M5 11l7-7 7 7',
 check:'M9 4H5v17h14V4h-4 M9 2h6v4H9z M8 13l3 3 5-6',
 grid:'M3 3h7v7H3zM14 3h7v7h-7zM3 14h7v7H3zM14 14h7v7h-7z',
 flow:'M3 8h6v6H3zM15 3h6v6h-6zM15 15h6v6h-6z M9 11h3V6h3M12 11v7h3',
 cpu:'M5 5h14v14H5zM9 9h6v6H9zM9 2v3M15 2v3M9 19v3M15 19v3M2 9h3M2 15h3M19 9h3M19 15h3',
 tag:'M3 3h9l10 10-9 9L3 12z M9 8a1 1 0 1 1-2 0 1 1 0 0 1 2 0',
 mail:'M3 5h18v14H3zM3 6l9 7 9-7',
 shield:'M12 2 4 5v6q0 7 8 11 8-4 8-11V5z M8 12l3 3 5-6'
};
document.querySelectorAll('[data-icon]').forEach(el=>{
 const svg=document.createElementNS('http://www.w3.org/2000/svg','svg');
 for(const [attr,val] of Object.entries({viewBox:'0 0 24 24',fill:'none',stroke:'currentColor','stroke-width':'1.7','stroke-linecap':'round','stroke-linejoin':'round','aria-hidden':'true'}))svg.setAttribute(attr,val);
 const path=document.createElementNS(svg.namespaceURI,'path');
 path.setAttribute('d',icons[el.dataset.icon]);svg.append(path);el.append(svg);
});
const labels={product:'Product Analyst',stock:'Inventory Planner',order:'Order Analyst',support:'Customer Support'};
const tasks=['List our products and configured freight services.','Check inventory and low stock levels.','Summarize sales orders, active shipments and overdue deliveries.','Summarize open support tickets and inquiries.'];
const overview='List products and freight services, check inventory, and summarize sales orders, active shipments and open support tickets.';
const el=(type,text,cls='')=>{const e=document.createElement(type);if(text)e.textContent=text;if(cls)e.className=cls;return e};
const response=$('response'), recent=[];
let busy=false;
const unavailable='The local service is unreachable. Check Docker Desktop and n8n.';
async function health(){
 let ok=false;
 try{ok=(await (await fetch('/health',{signal:AbortSignal.timeout(6000)})).json()).online}catch{}
 $('status').textContent=ok?'n8n connected':'n8n unavailable';$('status').classList.toggle('online',!!ok);
}
health();
function show(rec,focus=true){
 const {question,data:d}=rec;
 response.hidden=false;
 const bar=el('div','','heading');
 bar.append(el('h2',d.status==='duplicate'?'Already processed':'Supervisor response'),el('span',d.run_id?'Run #'+d.run_id+' · '+rec.at:'ShopDesk'));
 const chips=el('div','','agents');
 chips.append(el('span',d.checked?.includes('supervisor')?'Supervisor':'Supervisor fallback'));
 for(const r of d.roles||[])if(labels[r])chips.append(el('span',labels[r]+(d.checked?.includes(r)?'':' · unavailable')));
 if(d.review)chips.append(el('span',d.status==='limited'?'Limited data':'Review needed','flag'));
 if(d.status==='degraded')chips.append(el('span','Agent issue','flag'));
 const m=d.source.modules;
 const missing=[['catalog','Products'],['inventory','Inventory'],['sales','Sales']].filter(([k])=>!m[k]).map(x=>x[1]);
 $('limits').hidden=!missing.length;$('limits').textContent=missing.length?'Odoo modules not installed · '+missing.join(', '):'';
 response.replaceChildren(bar,el('p',question),chips);
 const stats=el('div','','stats');
 const counts=d.counts||{};
 for(const [field,label] of [['catalogMatches','Matching products'],['stockedMatches','Stock-tracked items'],['warehouses','Warehouses'],['confirmedOrders','Confirmed orders']]){
  const value=counts[field];
  if(!Number.isSafeInteger(value)||value<0)continue;
  const stat=el('div');
  stat.append(el('strong',String(value)),el('span',label));
  stats.append(stat);
 }
 if(stats.childElementCount)response.append(stats);
 response.append(el('p',d.answer));
 response.append(el('div','Odoo · '+d.source.database+' · Checked '+new Date(d.source.asOf).toLocaleString()+(d.replayed?' · Reused result':''),'stamp'));
 if(d.draft)response.append(el('h3','Draft · unsent'),el('p',d.draft,'draft'));
 if(focus)response.scrollIntoView({behavior:'smooth',block:'nearest'});
}
function historyList(){
 $('count').textContent=String(recent.length);$('list').replaceChildren();
 if(!recent.length)$('list').append(el('p','Run a check to see it here.'));
 recent.forEach(rec=>{
  const b=el('button');b.append(el('span',rec.question),el('small',rec.at));b.onclick=()=>{if(!busy)show(rec)};$('list').append(b);
 });
}
function lock(value){
 busy=value;
 for(const b of document.querySelectorAll('#submit, #start, #report, #list button, [data-task], #all'))b.disabled=busy;
 $('q').readOnly=busy;$('submit').querySelector('span').textContent=busy?'Working…':'Ask ShopDesk';
}
function requestID(question){
 const now=Date.now(),key=question.trim().toLowerCase();
 if(window.lastQuestion?.key===key&&now-window.lastQuestion.when<60000)return window.lastQuestion.id;
 const id=crypto.randomUUID();window.lastQuestion={key,id,when:now};return id;
}
async function ask(question){
 question=question.trim();if(busy||!question){$('q').focus();return}
 lock(true);$('q').value=question;response.hidden=false;
 response.replaceChildren(el('div','Checking records with the selected agents…','waiting'));response.scrollIntoView({behavior:'smooth',block:'nearest'});
 try{
  const id=requestID(question);
  const body=JSON.stringify({question,id});
  for(let n=0;n<65;n++){
   const res=await fetch('/ask',{method:'POST',headers:{'Content-Type':'application/json','X-ShopDesk':'staff'},body,signal:AbortSignal.timeout(110000)});
   const data=await res.json();
   if(res.status===202){await new Promise(r=>setTimeout(r,1700));continue}
   if(!res.ok||!data.answer)throw new Error(data.error||unavailable);
   let rec=recent.find(x=>x.id===id||x.data.run_id===data.run_id);if(rec)rec.data=data;
   if(!rec){rec={question,id,data,at:new Date().toLocaleTimeString([],{hour:'2-digit',minute:'2-digit'})};recent.unshift(rec);recent.splice(12)}
   historyList();show(rec);return;
  }
  throw new Error('This run is still in progress. Check n8n for its status.');
 }catch(e){response.replaceChildren(el('h2','Could not confirm the result'),el('p',e.message||unavailable));health()}
 finally{lock(false)}
}
$('form').onsubmit=e=>{e.preventDefault();ask($('q').value)};
$('q').onkeydown=e=>{if(!e.isComposing&&e.key==='Enter'&&!e.shiftKey){e.preventDefault();$('form').requestSubmit()}};
document.querySelectorAll('[data-task]').forEach(b=>b.onclick=()=>ask(tasks[+b.dataset.task]));
$('all').onclick=()=>ask(overview);
$('report').onclick=()=>ask('Daily sales and inventory report');
$('start').onclick=()=>{$('q').value='';response.hidden=true;$('runs').hidden=true;$('q').focus()};
$('history').onclick=()=>{historyList();$('runs').hidden=false;$('runs').scrollIntoView({behavior:'smooth'})};
