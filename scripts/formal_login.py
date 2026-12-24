"""Explicit GitHub device authorization. No gh/config/env token lookup or storage."""
import json,time,webbrowser
from urllib.request import Request,build_opener,ProxyHandler
from urllib.parse import urlencode
from formal_io import NoRedirect

def official_post(url,data):
 if url not in ('https://github.com/login/device/code','https://github.com/login/oauth/access_token'):raise ValueError('untrusted_oauth_endpoint')
 try:
  req=Request(url,data=urlencode(data).encode(),headers={'Accept':'application/json','Content-Type':'application/x-www-form-urlencoded'},method='POST')
  with build_opener(ProxyHandler({}),NoRedirect()).open(req,timeout=20) as r:
   raw=r.read(65537)
   if len(raw)>65536:raise ValueError()
   return json.loads(raw)
 except Exception:raise ValueError('github_login_unavailable') from None

def login(client_id,*,post=official_post,open_browser=webbrowser.open,show=print,sleep=time.sleep,clock=time.monotonic):
 if not isinstance(client_id,str) or not client_id.strip():raise ValueError('github_oauth_client_not_configured')
 d=post('https://github.com/login/device/code',{'client_id':client_id,'scope':''})
 if d.get('verification_uri')!='https://github.com/login/device':raise ValueError('untrusted_verification_uri')
 if not all(isinstance(d.get(k),str) and d[k] for k in ('device_code','user_code')):raise ValueError('device_grant_invalid')
 if type(d.get('interval')) is not int or not 1<=d['interval']<=60 or type(d.get('expires_in')) is not int or not 1<=d['expires_in']<=900:raise ValueError('device_grant_invalid')
 show(d['user_code'])
 if not open_browser(d['verification_uri']):raise ValueError('browser_unavailable')
 deadline=clock()+d['expires_in'];interval=d['interval']
 while clock()+interval<deadline:
  sleep(interval)
  r=post('https://github.com/login/oauth/access_token',{'client_id':client_id,'device_code':d['device_code'],'grant_type':'urn:ietf:params:oauth:grant-type:device_code'})
  if r.get('error')=='authorization_pending':continue
  if r.get('error')=='slow_down':interval+=5;continue
  if r.get('error'):raise ValueError('github_authorization_denied_or_expired')
  if r.get('scope','')!='' or str(r.get('token_type','')).lower()!='bearer' or not isinstance(r.get('access_token'),str) or not r['access_token']:raise ValueError('minimum_identity_scope_required')
  return r['access_token']
 raise ValueError('github_authorization_expired')
