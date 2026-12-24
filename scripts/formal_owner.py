"""Explicit browser owner flow; no authorization URL or callback secrets logged."""
import threading,time,webbrowser
from http.server import HTTPServer,BaseHTTPRequestHandler
from urllib.parse import urlparse,parse_qs


def verify(url,session,request=None):
    if request is None: raise ValueError("formal_request_transport_required")
    done=threading.Event();result=[]
    class Callback(BaseHTTPRequestHandler):
        def log_message(self,*args):pass
        def do_GET(self):
            try:
                if len(self.path)>8192:raise ValueError()
                u=urlparse(self.path);q=parse_qs(u.query)
                if u.path!='/callback' or set(q)-{'code','state','iss'} or any(len(q.get(k,[]))!=1 for k in ('code','state')):raise ValueError()
                if q.get('iss') and q['iss']!=['https://mcp.zsxq.com']:raise ValueError()
                value=request(url,'owner/complete',{'state':q['state'][0],'code':q['code'][0]},session)
                result.append(value.get('verified') is True);self.send_response(200)
            except Exception:result.append(False);self.send_response(400)
            self.send_header('Cache-Control','no-store');self.send_header('Content-Type','text/plain');self.end_headers();self.wfile.write(b'Return to your local activation client.');done.set()
    server=HTTPServer(('127.0.0.1',18868),Callback);server.timeout=1
    try:
        value=request(url,'owner/start',{},session)
        target=value['authorization_url']
        if not target.startswith('https://mcp.zsxq.com/oauth/authorize?'):raise ValueError('untrusted_authorization_url')
        if not webbrowser.open(target):raise ValueError("browser_unavailable")
        deadline=time.monotonic()+min(600,value['expires_in'])
        while not done.is_set() and time.monotonic()<deadline:server.handle_request()
        if not result or result[-1] is not True:raise ValueError('owner_verification_unconfirmed')
        return {'status':'owner_verified','message':'本人绑定已核验，请查询原申请状态。'}
    finally:server.server_close()
