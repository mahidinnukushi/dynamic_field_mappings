from django.db import models
from config.db.tenant_manager import TenantManager

class TenantModel(models.Model):
    """
    Base model for all tenant-owned models.
    """
    tenant_id = models.CharField(max_length=255, db_index=True)
    
    objects = TenantManager()
    all_objects = models.Manager()

    class Meta:
        abstract = True
