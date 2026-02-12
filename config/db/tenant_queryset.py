from django.db import models
from config.tenant_context import get_current_tenant


class TenantQuerySet(models.QuerySet):

    def for_tenant(self, tenant_id):
        return self.filter(tenant_id=tenant_id)

    def _filter_by_context(self):
        tenant_id = get_current_tenant()
        if tenant_id:
            return self.filter(tenant_id=tenant_id)
        return self.none()

    def create(self, **kwargs):
        obj = self.model(**kwargs)
        obj.full_clean()
        obj.save(using=self.db)
        return obj
