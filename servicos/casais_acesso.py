"""Isolated ministry session; no general CRM role or JWT is issued."""
import os
import time
import hashlib
import hmac
from flask import session

def lider_config():
    return os.getenv("CASAIS_USER","").strip(), os.getenv("CASAIS_PASSWORD_HASH","").strip()

def versao_credencial():
    user,hash_=lider_config()
    if not user or not hash_: return None
    return hashlib.sha256((user+"\0"+hash_).encode()).hexdigest()

def lider_autenticado():
    version=versao_credencial()
    expiry=session.get("casais_expira",0)
    token=session.get("casais_credencial","")
    return bool(version and isinstance(token,str) and isinstance(expiry,(int,float))
        and expiry>time.time() and hmac.compare_digest(token,version))

def acesso_casais():
    return bool(session.get("crm_admin_authenticated") or lider_autenticado())
