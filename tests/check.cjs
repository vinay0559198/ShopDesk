const w = require('../workflow/ShopDesk.json');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const nodes = new Map(w.nodes.map(n=>[n.name,n]));
assert.equal(w.active,false);
assert.equal(nodes.size,w.nodes.length);
assert.equal(new Set(w.nodes.map(n=>n.id)).size,w.nodes.length);
for(const n of w.nodes){
 if(n.parameters.jsCode)new Function('$json','$input','$',n.parameters.jsCode);
 if(n.type.endsWith('.webhook'))assert.equal(n.parameters.authentication,'headerAuth');
 assert(!/executeWorkflow/.test(n.type));
}
for(const [source,types] of Object.entries(w.connections)){
 assert(nodes.has(source));
 for(const [type,outputs] of Object.entries(types))for(const e of outputs.flat()){
  assert(nodes.has(e.node));assert.equal(type,e.type);
 }
}
for(const name of ['Operations Supervisor','Product Analyst','Inventory Planner','Order Analyst','Customer Support']){
 assert.equal(nodes.get(name).type,'@n8n/n8n-nodes-langchain.agent');
 assert(w.nodes.some(n=>n.type.endsWith('.lmChatOllama')&&w.connections[n.name].ai_languageModel[0].some(e=>e.node===name)));
}
const execute=(name,input,prev={})=>new Function('$json','$','$execution',nodes.get(name).parameters.jsCode)(input,k=>({first:()=>({json:prev[k]})}),{id:1})[0].json;
const delegate=(input,output)=>{const r=execute('Intake',input);return execute('Check delegation',{output:output??JSON.stringify(r.signals)},{Intake:r})};
const ext=(question,more={})=>({body:{question,...more}});
const all=['product','stock','order','support'];
const hooks=w.nodes.filter(n=>n.type.endsWith('.webhook'));
assert.equal(hooks.length,9);
assert.equal(new Set(hooks.map(h=>h.parameters.path)).size,9);
assert.equal(w.nodes.filter(n=>n.type.endsWith('.scheduleTrigger')).length,1);
assert.equal(nodes.get('Odoo · Live facts').parameters.url,'http://odoo-local-app:8069/shopdesk/v1/facts');
assert(!nodes.has('Read scoped records'));
for(const [input,roles] of [
 [{},all],
 [{chatInput:'List products and freight services, check inventory, and summarize sales orders, active shipments and open support tickets.'},all],
 [{chatInput:'List our products and configured freight services.'},['product']],
 [{chatInput:'Summarize sales orders, active shipments and overdue deliveries.'},['order']],
 [{timestamp:'2026-12-28'},['stock','order','support']],
 [{chatInput:'List our configured freight services.'},['product']],
 [{chatInput:'Check stock levels.'},['stock']],
 [{chatInput:'Summarize active shipments and overdue deliveries.'},['order']],
 [{chatInput:'Summarize open support tickets and inquiries.'},['support']],
 [{chatInput:'Draft a reply about quote requirements.'},['support']],
 [{chatInput:'Daily sales and inventory report'},['stock','order','support']],
 [ext('Where is SO100?',{verified_customer_id:'C1'}),[]],
 [ext('Where is SO100?',{verified_customer_id:'15'}),['order','support']],
 [ext('Check SO100 and SO101'),[]],
 [ext(''),[]],
 [ext('Price',{sku:"x' OR 1=1"}),[]],
])assert.deepEqual(delegate(input).roles,roles,JSON.stringify(input));
const facts={source:'odoo_local',testRecordsExcluded:true,asOf:'2026-12-28T07:30:00Z',
 modules:{catalog:false,inventory:false,sales:false,support:true,freight:true},
 products:[],inventory:[],matches:0,services:['Air freight'],operations:{activeShipments:0,delayedShipments:0,openTickets:0,overdueTickets:0,openInquiries:0,awaitingReview:0},faq:{}};
const r=delegate({});
const collect=f=>execute('Prepare evidence',{facts:f},{'Check delegation':r});
const decide=x=>execute('Supervisor decision',x);
const result=decide(collect(facts)).result;
assert.equal(result.status,'limited');
assert(result.answer.includes('Air freight')&&result.answer.includes('Inventory is not installed'));
assert(result.answer.includes('0 active')&&result.answer.includes('0 open tickets'));
for(const f of [null,{}, {...facts,source:'elsewhere'},{...facts,testRecordsExcluded:false}]){
 const outage=collect(f);
 assert(outage.dbError && !outage.roles.length);
 const blocked=decide(outage);
 assert(!blocked.queueState && !blocked.result.source && blocked.result.status==='odoo_unavailable');
}
// Offline shape and rendering checks only. These objects never enter Odoo or n8n.
const apps={...facts, modules:{...facts.modules,catalog:true,inventory:true,sales:true},
 operations:{...facts.operations,warehouses:1,confirmedOrders:0,catalogMatches:0,stockedMatches:0}};
const withApps=decide(collect(apps)).result;
assert.equal(withApps.counts.warehouses,1);
assert(withApps.answer.includes('Confirmed sales orders · 0')&&!withApps.answer.includes('not installed'));
const populated={...apps,matches:1,products:[{sku:'UNIT',title:'Unit check',currency:'INR',price:37.5,category:'Goods'}],
 inventory:[{sku:'UNIT',available:true,qty:7,free:5,unit:'units',low:true,ruleCount:1,reorder:6}],
 order:{id:'S12345',status:'Confirmed',late:false}};
const detail=decide({...delegate({chatInput:'Check SKU UNIT price, stock and order S12345.'}),facts:populated}).result;
for(const term of ['INR 37.50','7 units on hand','5 free','6 to reorder','S12345 · Confirmed'])assert(detail.answer.includes(term));
assert.deepEqual(detail.alerts,['UNIT']);
const invalid=delegate(ext('Where is SO100?'),'nonsense');
assert(invalid.agents.supervisor.review);
const denial=decide({...invalid,facts});
assert.equal(denial.result.status,'degraded');
assert(!denial.result.answer.includes('SO100')&&!denial.result.source);
const bad=execute('Check catalog',{output:'{"focus":"recommend","pick":"UNKNOWN","review":false}'},{'Product question':{facts,agents:{}}});
assert(bad.agents.product.error);
const complaint=decide({...delegate(ext('I want a refund',{verified_customer_id:'12'})),facts});
assert.equal(complaint.queueState,'needs_review');
const draft=decide({...delegate({chatInput:'Draft quote requirements',desk:true, request_id:'opaque-id'}),facts:{...facts,faq:{requirements:'Request cargo details.'}}});
assert(draft.result.review&&draft.result.draft.includes('Request cargo details.')&&!draft.queueState);
assert.equal(execute('Return response',{duplicate:true},{'Supervisor decision':draft}).status,'duplicate');
assert.equal(execute('Return response',{}, {'Supervisor decision':draft}).status,'audit_unconfirmed');
console.error('Passed graph, routing, source, visibility, draft, duplicate and outage checks.');
if(process.argv.includes('--sql')){
 const query=n=>nodes.get(n).parameters.query;
 console.log('BEGIN; CREATE SCHEMA shopdesk_isolated_checks; SET LOCAL search_path TO shopdesk_isolated_checks,pg_catalog;');
 for(const name of ['01-schema','02-receipts'])console.log(fs.readFileSync(__dirname+'/../db/'+name+'.sql','utf8'));
 console.log('PREPARE claim(jsonb) AS '+query('Claim pending ticket')+';');
 console.log('PREPARE audit(jsonb) AS '+query('Audit and queue')+';');
 console.log(fs.readFileSync(__dirname+'/checks.sql','utf8'));
 console.log('ROLLBACK;');
}
