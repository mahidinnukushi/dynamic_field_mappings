from config.tenant_context import set_current_tenant

class TenantMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        # Extract tenant_id from header
        tenant_id = request.headers.get('X-Tenant-Id')
        set_current_tenant(tenant_id)
        
        response = self.get_response(request)
        return response
