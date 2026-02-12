from django.core.exceptions import ValidationError
from django.db import models

from entities.validators import validate_property_value
from config.models.tenant_base import TenantModel
from django.contrib.postgres.indexes import GinIndex

class EntityType(TenantModel):
    name = models.CharField(max_length=100)
    slug = models.SlugField()
    is_system = models.BooleanField(default=False)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "entity_types"
        unique_together = ("tenant_id", "slug")
        indexes = [
            models.Index(fields=["tenant_id", "slug"]),
        ]



class Entity(TenantModel):
    """
    Represents a single record of an EntityType
    (Company, Contact, Deal, Custom).
    Dynamic attributes are stored in JSONB.
    """

    entity_type = models.ForeignKey(
        "entities.EntityType",
        on_delete=models.CASCADE,
        related_name="entities"
    )

    #  Dynamic data lives here
    properties = models.JSONField(default=dict)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "entities"
        indexes = [
            # Fast tenant + entity type filtering
            models.Index(fields=["tenant_id", "entity_type"]),

            # JSONB GIN index for dynamic filters
            GinIndex(fields=["properties"], name="entity_properties_gin"),
        ]


    def clean(self):
        from entities.validators import validate_entities_batch
        
        valid_indices, errors = validate_entities_batch(
            tenant_id=self.tenant_id,
            entity_type_id=self.entity_type_id,
            entities_data=[self]
        )
        
        # If this single entity has errors, raise them
        if 0 in errors:
            raise ValidationError({"properties": errors[0]})

    def save(self, *args, **kwargs):
        """
        Ensure tenant_id is always populated
        for TenantManager filtering.
        """
        self.full_clean()
        super().save(*args, **kwargs)


    def __str__(self):
        return f"{self.entity_type.name} ({self.id})"