"""Allowlisted read-only facts for the local ShopDesk deployment. No client-provided domains."""
from datetime import date, datetime, timedelta, timezone
import json
from pathlib import Path
import re
import secrets
from zoneinfo import ZoneInfo
from odoo import http
from odoo.http import request
from odoo.addons.shipment_tracking.models import CODE, STAGES
from odoo.addons.freight_inquiry.models import TYPES
from .models import ANSWERS

ROLES = {'product','stock','order','support'}
MARKER = re.compile(r'(?i)(?<![a-z0-9])(sample|demo|dummy|test(?:ing)?|fixture|sandbox|synthetic|verification|example|mock|qa)(?:[0-9]*)(?![a-z])')
RESERVED = re.compile(r'(?i)(?:@|\.)(?:example\.[a-z.]+|test|example|invalid|localhost|local)$')
KEY = re.compile(r'[A-Z0-9._/-]{1,48}')
LOCAL = ZoneInfo('Asia/Kolkata')

def excluded(text):
    return bool(MARKER.search(str(text or '')))

def customer_ok(address):
    email=(address or '').strip().lower()
    return bool(re.fullmatch(r'[^@\s]+@[^@\s]+\.[^@\s]+',email) and not RESERVED.search(email) and not excluded(email))

def eligible(r):
    if any(r[name] for name in ('sample','is_sample','is_test','is_demo') if name in r._fields and r._fields[name].type=='boolean'):
        return False
    if r._name=='freight.shipment':
        return r.id>7 and r.published and not r.sample
    if r._name=='freight.inquiry':
        return r.id>22 and customer_ok(r.email) and not any(excluded(x) for x in (r.name,r.company,r.details,r.message))
    if r._name=='freight.case':
        return (r.id>10 and customer_ok(r.email) and not any(excluded(x) for x in (r.customer,r.summary))
                and (not r.shipment_id or eligible(r.shipment_id)))
    if r._name=='product.product':
        return not excluded(r.default_code) and not excluded(r.name)
    if r._name=='sale.order':
        return customer_ok(r.partner_id.email) and not any(excluded(x) for x in (r.name,r.partner_id.name,r.client_order_ref))
    return False

def records(env,model,domain):
    # Only inspect fixed internal models. Ignore records coming from Odoo demo data.
    obj=env[model].sudo().with_context(active_test=True,allowed_company_ids=[1],lang='en_US')
    if 'company_id' in obj._fields:
        domain=domain+[('company_id','in',[False,1])]
    rows=obj.search(domain,order='id desc',limit=5001)
    if len(rows)>5000:raise ValueError('selection too large')
    if model in ('product.product','sale.order'):
        data=env['ir.model.data'].sudo()
        ids=set(data.search([('model','=',model),('res_id','in',rows.ids)]).filtered(
            lambda d: excluded(d.module) or excluded(d.name) or d.module in ('product','sale','sale_stock','stock','website_sale')).mapped('res_id'))
        rows=rows.filtered(lambda r:r.id not in ids)
    return rows.filtered(eligible)

def procure(env,p):
    if 'is_storable' in p._fields and not p.is_storable:return None
    qty=float(p.qty_available)
    free=float(p.free_qty)
    rules=env['stock.warehouse.orderpoint'].sudo().search([('product_id','=',p.id),('company_id','=',1),('active','=',True)])
    return dict(qty=qty,free=free,available=free>0,low=any(rule.qty_forecast<rule.product_min_qty for rule in rules) if rules else None,
                reorder=sum(max(float(rule.qty_to_order),0) for rule in rules) if rules else None,
                unit=p.uom_id.name,ruleCount=len(rules))

def gather(env,v):
    roles=set(v['roles'])
    ext=v.get('external') is True
    report=v.get('report') is True and not ext
    const=lambda model: model in env.registry.models
    now=datetime.now(timezone.utc)
    when=now.astimezone(LOCAL).date()
    modules=dict(catalog=const('product.product'),inventory=const('stock.quant') and const('stock.warehouse.orderpoint'),
                 sales=const('sale.order'),freight=const('freight.shipment'),support=const('freight.case'))
    f=dict(source='odoo_local',asOf=now.isoformat(timespec='seconds'),modules=modules,products=[],inventory=[],matches=0,
           services=[],order=None,faq={},operations={},yesterday=None,testRecordsExcluded=True)
    if roles & {'product','support'}:
        modes=set(env['freight.inquiry.rule'].sudo().search([]).mapped('mode'))
        f['services']=[label for mode,label in TYPES if mode in modes and mode!='other']
    if ('stock' in roles or 'product' in roles) and modules['catalog']:
        skus=v.get('skus',[])
        domain=[('sale_ok','=',True),('active','=',True)]
        if skus:
            # Exact, case-insensitive lookup. Escape SQL pattern characters for =ilike.
            domain+=['|']*(len(skus)-1)+[('default_code','=ilike',k.replace('_',r'\_')) for k in skus]
        rows=records(env,'product.product',domain)
        f['matches']=len(rows)
        if not ext and 'product' in roles:
            f['operations']['catalogMatches']=len(rows)
        stocked=rows
        if 'stock' in roles and modules['inventory']:
            if 'is_storable' in rows._fields:
                stocked=rows.filtered('is_storable')
            if not ext:
                warehouses=env['stock.warehouse'].sudo().search([('company_id','=',1),('active','=',True)])
                f['operations'].update(stockedMatches=len(stocked),warehouses=len(warehouses))
        if 'stock' in roles and 'product' not in roles:
            f['matches']=len(stocked)
        if 'product' in roles:
            for p in rows[:20]:
                code=p.default_code or ('ID-'+str(p.id))
                f['products'].append(dict(sku=code,title=p.display_name[:150],category=p.categ_id.name,
                                          price=float(p.lst_price),currency=p.currency_id.name))
        if 'stock' in roles and modules['inventory']:
            for p in stocked[:50]:
                code=p.default_code or ('ID-'+str(p.id))
                stock=procure(env,p)
                if stock is not None:
                    f['inventory'].append(dict(sku=code,**({'available':stock['available']} if ext else stock)))
    ref=v.get('reference','')
    if 'order' in roles:
        if modules['freight']:
            domain=[('sample','=',False),('published','=',True),('id','>',7)]
            if not ext:
                ship=records(env,'freight.shipment',domain)
                f['operations'].update(activeShipments=sum(s.status!='delivered' for s in ship),
                    delayedShipments=sum(bool(s.eta and s.eta<when and s.status!='delivered') for s in ship))
            if ref and CODE.fullmatch(ref):
                match=records(env,'freight.shipment',domain+[('tracking_code','=',ref)])
                if len(match)==1 and match.status:
                    f['order']=dict(id='Published shipment',status=dict(STAGES)[match.status],
                         late=bool(match.eta and match.eta<when and match.status!='delivered'),
                         eta=str(match.eta) if match.eta and match.status!='delivered' else None)
        if modules['sales']:
            if not ext:
                active=records(env,'sale.order',[('state','=','sale')])
                f['operations']['confirmedOrders']=len(active)
            customer=v.get('customer','')
            if ref and not f['order'] and (not ext or re.fullmatch('[1-9][0-9]{0,8}',customer)):
                dom=[('name','=',ref)]+([('partner_id','=',int(customer))] if ext else [])
                sales=records(env,'sale.order',dom)
                if len(sales)==1:
                    statuses={'sale':'Confirmed','cancel':'Cancelled','draft':'Quotation','sent':'Quotation sent'}
                    f['order']=dict(id=ref,status=statuses.get(sales.state,'Status unavailable'),late=False,eta=None)
            if report:
                end=datetime.combine(when,datetime.min.time(),tzinfo=LOCAL).astimezone(timezone.utc).replace(tzinfo=None)
                sales=records(env,'sale.order',[('date_order','>=',end-timedelta(days=1)),('date_order','<',end),('state','=','sale')])
                totals={}
                for order in sales:
                    cur=order.currency_id.name
                    totals[cur]=round(totals.get(cur,0)+order.amount_total,2)
                f['yesterday']=dict(date=str(when-timedelta(days=1)),orders=len(sales),totals=totals)
    if 'support' in roles:
        f['faq']={k:ANSWERS[k][1] for k in ('services','requirements','tracking_help') if k in ANSWERS}
        if not ext and modules['support']:
            cases=records(env,'freight.case',[('state','!=','closed'),('id','>',10)])
            f['operations'].update(openTickets=len(cases),overdueTickets=sum(bool(c.due and c.due<when) for c in cases))
            inquiries=records(env,'freight.inquiry',[('state','!=','closed'),('id','>',22)])
            f['operations'].update(openInquiries=len(inquiries),awaitingReview=sum(i.run=='manual' for i in inquiries))
    return f

class ShopDeskReader(http.Controller):
    @http.route('/shopdesk/v1/facts',type='http',methods=['POST'],auth='public',csrf=False,save_session=False,readonly=True)
    def facts(self,payload='',**kwargs):
        def reply(obj,status=200):
            return request.make_json_response(obj,status=status,headers=[('Cache-Control','private, no-store')])
        key=Path('/run/secrets/shopdesk-read').read_bytes().strip()
        got=request.httprequest.headers.get('X-ShopDesk-Read','').encode()
        if len(key)<32 or not secrets.compare_digest(key,got) or request.env.cr.dbname!='odoo_local':
            return reply({'error':'unauthorized'},403)
        try:
            if not isinstance(payload,str) or len(payload)>2048:raise ValueError()
            v=json.loads(payload)
            if not isinstance(v,dict) or set(v)-{'roles','external','report','skus','reference','customer'}:raise ValueError()
            if not isinstance(v.get('roles'),list) or not set(v['roles'])<=ROLES:raise ValueError()
            if not isinstance(v.get('skus',[]),list) or len(v.get('skus',[]))>8:raise ValueError()
            if any(not KEY.fullmatch(k) for k in v.get('skus',[])):raise ValueError()
            if v.get('reference') and not KEY.fullmatch(v['reference']):raise ValueError()
            if not isinstance(v.get('customer',''),str):raise ValueError()
        except (TypeError,ValueError):
            return reply({'error':'invalid request'},400)
        try:
            return reply({'facts':gather(request.env,v)})
        except ValueError:
            return reply({'error':'selection unavailable'},422)
