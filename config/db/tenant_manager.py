from django.db import models, transaction
from django.utils import timezone

from config.db.tenant_queryset import TenantQuerySet
from config.tenant_context import get_current_tenant


class TenantManager(models.Manager):
    """
    Tenant-aware manager with SAFE create / bulk_create / bulk_update
    """

    def get_queryset(self):
        return TenantQuerySet(self.model, using=self._db)._filter_by_context()

    def for_tenant(self, tenant_id):
        return TenantQuerySet(self.model, using=self._db).for_tenant(tenant_id)


    def create(self, **kwargs):
        tenant_id = get_current_tenant()
        if not tenant_id:
            raise RuntimeError("Tenant context not set")

        kwargs["tenant_id"] = tenant_id

        obj = self.model(**kwargs)
        obj.full_clean()
        obj.save(using=self._db)
        return obj

    def bulk_create(self, objs, batch_size=None, **kwargs):
        tenant_id = get_current_tenant()
        if not tenant_id:
            raise RuntimeError("Tenant context not set")

        now = timezone.now()

        for obj in objs:
            obj.tenant_id = tenant_id


            if hasattr(obj, "created_at") and not obj.created_at:
                obj.created_at = now
            if hasattr(obj, "updated_at"):
                obj.updated_at = now


            obj.full_clean()

        with transaction.atomic():
            return super().bulk_create(
                objs,
                batch_size=batch_size,
                **kwargs
            )


    def bulk_update(self, objs, fields, batch_size=None, **kwargs):
        if not objs:
            return objs

        now = timezone.now()


        if "updated_at" in [f.name for f in self.model._meta.fields]:
            if "updated_at" not in fields:
                fields = list(fields) + ["updated_at"]

        for obj in objs:
            if hasattr(obj, "updated_at"):
                obj.updated_at = now


            obj.full_clean()

        with transaction.atomic():
            super().bulk_update(
                objs,
                fields=fields,
                batch_size=batch_size,
                **kwargs
            )

        return objs
