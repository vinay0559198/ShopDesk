"""Local, same-origin staff interface. The browser never receives a workflow key."""
import hashlib
import hmac
import http.client
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import re
import sqlite3
import threading
import time

ROOT = Path(__file__).resolve().parent
TOKEN = Path('/run/secrets/desk_key').read_text().strip()
if len(TOKEN) < 32:
    raise ValueError('Missing desk credential')
DB = '/state/odoo-requests.sqlite'
UPSTREAM = os.environ.get('SHOP_N8N_HOST','n8n-local')
HOSTS = {'127.0.0.1:8898','localhost:8898'}
SLOTS = threading.BoundedSemaphore(3)
with sqlite3.connect(DB) as db:
    db.execute('CREATE TABLE IF NOT EXISTS aliases (id TEXT PRIMARY KEY, canonical TEXT NOT NULL)')
    db.execute('CREATE TABLE IF NOT EXISTS requests (id TEXT PRIMARY KEY, fingerprint TEXT NOT NULL, created REAL NOT NULL, code INTEGER, body TEXT)')
    db.execute('CREATE INDEX IF NOT EXISTS by_question ON requests(fingerprint,created)')
    db.execute('DELETE FROM requests WHERE created < ?', (time.time()-86400,))
    db.execute("UPDATE requests SET code=409,body=? WHERE code IS NULL",(json.dumps({'error':'The previous run was interrupted. Check the workflow before resubmitting.'}),))

def upstream(data=None):
    c=http.client.HTTPConnection(UPSTREAM,5678,timeout=100 if data else 4)
    try:
        if data:
            c.request('POST','/webhook/shopdesk/desk',json.dumps(data),{'X-Shop-Key':TOKEN,'Content-Type':'application/json'})
        else:
            c.request('GET','/healthz')
        r=c.getresponse()
        if r.status!=200:raise ValueError('Upstream unavailable')
        return json.loads(r.read(1500000))
    finally:
        c.close()

def work(key,question):
    normalized=' '.join(question.casefold().split())
    fp=hmac.new(TOKEN.encode(),normalized.encode(),hashlib.sha256).hexdigest()
    now=time.time()
    with sqlite3.connect(DB,timeout=10) as db:
        db.execute('BEGIN IMMEDIATE')
        db.execute('DELETE FROM requests WHERE created < ?', (now-86400,))
        db.execute('DELETE FROM aliases WHERE canonical NOT IN (SELECT id FROM requests)')
        original=db.execute('SELECT canonical FROM aliases WHERE id=?',(key,)).fetchone()
        if original:
            row=db.execute('SELECT id,fingerprint,code,body FROM requests WHERE id=?',(original[0],)).fetchone()
        else:
            row=db.execute('SELECT id,fingerprint,code,body FROM requests WHERE fingerprint=? AND (created>? OR code IS NULL) ORDER BY created DESC LIMIT 1',(fp,now-60)).fetchone()
        if row:
            if row[1]!=fp:return 409,{'error':'This request ID belongs to another question.'}
            if not original:db.execute('INSERT INTO aliases VALUES(?,?)',(key,row[0]))
            if not row[2]:return 202,{'pending':True}
            result=json.loads(row[3])
            result['replayed']=True
            return row[2],result
        db.execute('INSERT INTO requests(id,fingerprint,created) VALUES(?,?,?)',(key,fp,now))
        db.execute('INSERT INTO aliases VALUES(?,?)',(key,key))
    try:
        raw=upstream({'question':question,'request_id':key})
        source=raw.get('source') or {}
        if source.get('database')!='odoo_local' or source.get('filtered') is not True or not isinstance(raw.get('answer'),str):
            raise ValueError('Missing verified Odoo source')
        result={k:raw[k] for k in ['answer','roles','review','status','alerts','draft','run_id','source','counts'] if k in raw}
        result['checked']=[k for k,v in raw.get('agents',{}).items() if isinstance(v,dict) and not v.get('error')]
        code=200
    except Exception:
        code,result=502,{'error':'Could not confirm this Odoo run. Check the workflow before starting a new request.'}
    with sqlite3.connect(DB,timeout=10) as db:
        db.execute('UPDATE requests SET code=?,body=? WHERE id=?',(code,json.dumps(result),key))
    return code,result

class Desk(BaseHTTPRequestHandler):
    def log_message(self,*args): pass
    def send(self,status,body,mime='application/json'):
        data=body if isinstance(body,bytes) else json.dumps(body).encode()
        self.send_response(status)
        for name,value in [
           ('Content-Type',mime+'; charset=utf-8'),('Content-Length',str(len(data))),
           ('Cache-Control','no-store'),('Referrer-Policy','no-referrer'),
           ('X-Frame-Options','DENY'),('X-Content-Type-Options','nosniff'),
           ('Content-Security-Policy',"default-src 'none'; connect-src 'self'; img-src 'self' data:; style-src 'self'; script-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'")]:
            self.send_header(name,value)
        self.end_headers()
        self.wfile.write(data)
    def do_GET(self):
        if self.headers.get('Host') not in HOSTS:return self.send(403,{})
        if self.path=='/health':
            try:
                if upstream().get('status')=='ok':return self.send(200,{'online':True})
            except Exception:pass
            return self.send(503,{'online':False})
        pages={'/':('index.html','text/html'),'/desk.css':('desk.css','text/css'),'/desk.js':('desk.js','text/javascript')}
        if self.path not in pages:return self.send(404,{})
        filename,mime=pages[self.path]
        return self.send(200,(ROOT/filename).read_bytes(),mime)
    def do_POST(self):
        host=self.headers.get('Host')
        if self.path!='/ask' or host not in HOSTS or self.headers.get('Origin')!='http://'+host or self.headers.get('X-ShopDesk')!='staff' or self.headers.get_content_type()!='application/json':
            return self.send(403,{'error':'Use the local ShopDesk page.'})
        try:
            length=int(self.headers.get('Content-Length','0'))
            if not 0<length<=8192:raise ValueError()
            b=json.loads(self.rfile.read(length))
            key=b['id']; question=b['question'].strip()
            if set(b)-{'question','id'} or not re.fullmatch('[a-f0-9-]{32,36}',key) or not 1<=len(question)<=1200: raise ValueError()
        except (ValueError,KeyError,TypeError,AttributeError):
            return self.send(400,{'error':'Use one question up to 1,200 characters.'})
        if not SLOTS.acquire(blocking=False):return self.send(429,{'error':'The desk is busy. Please try again shortly.'})
        try:
            status,result=work(key,question)
            self.send(status,result)
        finally:
            SLOTS.release()
if __name__=='__main__':
    ThreadingHTTPServer(('0.0.0.0',8898),Desk).serve_forever()
