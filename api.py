"""Supabase HTTPS client. No service-role keys or database password used by the web app."""
import urllib.request, urllib.error, json, time
from urllib.parse import urlsplit
class ApiError(Exception):
    def __init__(self,message,status=0): super().__init__(message);self.status=status
class API:
    def __init__(self,url,key):
        parsed=urlsplit(url)
        if parsed.scheme!='https' or not parsed.hostname or parsed.path not in ('','/') or parsed.query or parsed.fragment:
            raise ValueError('Configure the HTTPS Supabase project URL.')
        self.url=url.rstrip('/'); self.key=key
    def request(self,path,body=None,token=None,method='POST'):
        headers={'apikey':self.key,'Content-Type':'application/json','Accept':'application/json'}
        if token: headers['Authorization']='Bearer '+token
        request=urllib.request.Request(self.url+path,data=json.dumps(body).encode() if body is not None else None,headers=headers,method=method)
        try:
            with urllib.request.urlopen(request,timeout=25) as resp:
                b=resp.read();return json.loads(b) if b else {}
        except urllib.error.HTTPError as exc:
            try: payload=json.loads(exc.read())
            except Exception: payload={}
            msg=payload.get('message') or payload.get('msg') or payload.get('error_description') or 'Request failed.'
            if not isinstance(msg,str): msg='Request failed.'
            # Only expose known application messages, avoid dumping infrastructure or SQL details.
            if exc.code==401: msg='Sign-in failed or session expired.'
            elif payload.get('code')=='40001': msg='Another user changed this record. Reload and review before saving.'
            elif exc.code>=500: msg='Database service unavailable; try again later.'
            elif not path.startswith('/auth/') and payload.get('code') not in ('P0001','42501','40001'): msg='Database rejected the request. Review required fields and amounts.'
            raise ApiError(msg,exc.code) from None
        except (OSError,ValueError):
            raise ApiError('Could not connect to the configured Supabase service.') from None
    def login(self,email,password):
        data=self.request('/auth/v1/token?grant_type=password',{'email':email,'password':password})
        data.setdefault('expires_at',time.time()+float(data.get('expires_in',3600)))
        return data
    def renew(self,session):
        if time.time()<float(session.get('expires_at',0))-60: return session
        refreshed=self.request('/auth/v1/token?grant_type=refresh_token',{'refresh_token':session['refresh_token']})
        refreshed.setdefault('expires_at',time.time()+float(refreshed.get('expires_in',3600)))
        return refreshed
    def rpc(self,name,token,body=None): return self.request('/rest/v1/rpc/'+name,body or {},token)
    def logout(self,token): return self.request('/auth/v1/logout?scope=local',{},token)
