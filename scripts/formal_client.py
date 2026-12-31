"""Formal personal-client flow. Only the user performs browser OAuth and binding."""
import argparse
import json
from pathlib import Path
import re
import time
from urllib.request import Request,build_opener,ProxyHandler
from formal_io import NoRedirect,private_dir,read_state,write_state
from formal_login import login

ORIGIN='https://members.mbgai.vip'
ACTIONS={'login','apply','recover','owner/start','owner/complete','code','confirm','submit','status'}


class SessionExpired(ValueError):
    """Only a saved session with a known expiry permits recovery guidance."""


def request(action,body=None,token=None):
    if action not in ACTIONS|{'config'}: raise ValueError('route_denied')
    headers={'Accept':'application/json'}
    if token: headers['Authorization']='Bearer '+token
    if action=='config': method,raw='GET',None
    else:
        method,raw='POST',json.dumps(body).encode()
        headers['Content-Type']='application/json'
    req=Request(ORIGIN+'/v1/'+action,data=raw,method=method,headers=headers)
    try:
        with build_opener(ProxyHandler({}),NoRedirect()).open(req,timeout=25) as response:
            raw=response.read(65537)
            if len(raw)>65536: raise ValueError()
            result=json.loads(raw)
        if not isinstance(result,dict) or 'error' in result: raise ValueError()
        return result
    except Exception: raise ValueError('formal_request_unconfirmed_keep_original') from None


def run(action,state_dir,*,transport=request,authenticate=login,submission=None,confirm=False,clock=time.time):
    directory=private_dir(state_dir)
    state=directory/'formal-session.json';pending=directory/'formal-pending.json'
    saved,reservation=read_state(state),read_state(pending)
    for record in (saved,reservation):
        if record and record.get('origin')!=ORIGIN: raise ValueError('original_service_required')
    if action=='login':
        meta=transport('config')
        if (meta.get('protocol')!=1 or meta.get('origin')!=ORIGIN
                or not isinstance(meta.get('github_client_id'),str) or not meta['github_client_id']):
            raise ValueError('formal_login_not_available')
        device=directory/'formal-device.json'
        try:
            if authenticate is login:
                provider=login(meta['github_client_id'],show=lambda code:write_state(device,{'verification_uri':'https://github.com/login/device','user_code':code}))
            else: provider=authenticate(meta['github_client_id'])
        finally:
            if device.exists(): read_state(device);device.unlink()
        try: boot=transport('login',{},provider)
        finally: provider=None
        if (not isinstance(boot.get('subject'),str) or not re.fullmatch('[a-f0-9]{64}',boot['subject'])
                or not isinstance(boot.get('token'),str)): raise ValueError('personal_session_invalid')
        known=saved or reservation
        if known and known['subject']!=boot['subject']: raise ValueError('use_original_github_account')
        if saved:
            result=transport('recover',{'request_id':saved['request_id']},boot['token'])
            if result.get('request_id')!=saved['request_id']: raise ValueError('original_request_changed')
        else:
            if not reservation:
                data=submission() if submission else {'number':input('星球编号：').strip(),'nickname':input('完整星球昵称：').strip()}
                if set(data)!={'number','nickname'}: raise ValueError('submission_invalid')
                reservation={'origin':ORIGIN,'subject':boot['subject'],'submission':data}
                write_state(pending,reservation,exclusive=True)
            # Server resolves this stable identity to its single original request.
            result=transport('apply',reservation['submission'],boot['token'])
        if (not isinstance(result.get('request_id'),str) or not re.fullmatch('[A-Za-z0-9_-]{1,128}',result['request_id'])
                or not isinstance(result.get('token'),str) or len(result['token'])<32
                or type(result.get('expires_in')) is not int or not 0<result['expires_in']<=900):
            raise ValueError('personal_session_invalid')
        write_state(state,{'origin':ORIGIN,'subject':boot['subject'],'request_id':result['request_id'],
                           'token':result['token'],'expires_at':clock()+result['expires_in']})
        if pending.exists(): read_state(pending);pending.unlink()
        binding=directory/'formal-binding.json'
        if binding.exists(): read_state(binding);binding.unlink()
        return {'status':'personal_session_saved','message':'已保存本人短期会话，继续原申请；尚不代表权限已开通。'}
    if not saved: raise ValueError('personal_session_missing')
    token,rid=saved['token'],saved['request_id']
    if saved['expires_at']<=clock(): raise SessionExpired('personal_session_expired_login_to_recover')
    def invoke(a,b): return transport(a,dict(b,request_id=rid),token)
    if action=='owner':
        from formal_owner import verify
        return verify(ORIGIN,token,request=lambda _url,a,b,_token:invoke(a,b))
    if action=='code':
        value=invoke('code',{})
        if not isinstance(value.get('code'),str): raise ValueError('binding_code_invalid')
        write_state(directory/'formal-binding.json',{'command':'bind '+rid+' '+value['code']})
        return {'status':'binding_code_saved','message':'绑定指令仅保存在私密状态目录 formal-binding.json，由本人查看并发送给正式机器人 MBG 会员服务助手；本人完成后明确确认，再运行 confirm --confirm-own-binding。'}
    if action=='confirm':
        if not confirm: raise ValueError('explicit_personal_binding_confirmation_required')
        return invoke('confirm',{})
    if action=='submit': return invoke('submit',{})
    if action=='status':
        value=invoke('status',{})
        return {k:value[k] for k in ('github','group','qualification','binding') if k in value}
    raise ValueError('action_denied')


def main(argv=None):
    parser=argparse.ArgumentParser(description='本人正式申请；不使用共享票据或管理员登录。')
    parser.add_argument('action',choices=['login','owner','code','confirm','submit','status'])
    parser.add_argument('--state-dir',default=str(Path.home()/'.local/state/mbg-formal'))
    parser.add_argument('--confirm-own-binding',action='store_true')
    args=parser.parse_args(argv)
    try:
        print(json.dumps(run(args.action,args.state_dir,confirm=args.confirm_own_binding),ensure_ascii=False))
        return 0
    except SessionExpired:
        print(json.dumps({'status':'not_completed','reason':'session_expired',
                          'message':'本地短期会话已过期。续办时请本人用原 GitHub 账号在同一目录重新授权，再查原申请进度。'},ensure_ascii=False))
        return 1
    except Exception:
        print(json.dumps({'status':'not_completed',
                          'message':'这一步的结果还不能确认。请保留现有记录，核对原申请所在目录和服务状态；不要换号重开或重复提交。'},ensure_ascii=False))
        return 1
if __name__=='__main__': raise SystemExit(main())
