import threading

_thread_locals = threading.local()

def set_current_tenant(tenant_id):
    _thread_locals.tenant_id = tenant_id

def get_current_tenant():
    return getattr(_thread_locals, 'tenant_id', None)
