from django.db import models
from config.models.tenant_base import TenantModel
class Property(TenantModel):
    """
    Defines a property (field) for a given EntityType.
    This is the schema layer.
    """

    TEXT = "text"
    NUMBER = "number"
    DATE = "date"
    BOOLEAN = "boolean"
    SELECT = "select"
    MULTI_SELECT = "multi_select"
    RELATION = "relation"

    PROPERTY_TYPES = [
        (TEXT, "Text"),
        (NUMBER, "Number"),
        (DATE, "Date"),
        (BOOLEAN, "Boolean"),
        (SELECT, "Select"),
        (MULTI_SELECT, "Multi Select"),
        (RELATION, "Relation"),
    ]

    entity_type = models.ForeignKey(
        'entities.EntityType',
        on_delete=models.CASCADE,
        related_name="properties_entity_type_related"
    )

    form = models.CharField(max_length=255, null=True, blank=True)
    config_type = models.CharField(max_length=255, null=True, blank=True)
    field_name = models.CharField(max_length=255)
    label = models.CharField(max_length=255, null=True)
    field_type = models.CharField(max_length=255, default="text-field")
    allow_blank = models.BooleanField(default=True)
    allow_null = models.BooleanField(default=True)
    max_length = models.BigIntegerField(default=25600)
    min_length = models.BigIntegerField(default=1)
    is_unique = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True)
    is_static = models.BooleanField(default=False)
    is_hidden = models.BooleanField(default=False)
    default_value = models.CharField(max_length=255, null=True, blank=True)
    options = models.JSONField(null=True, blank=True)
    sequence = models.IntegerField(null=True, blank=True)
    meta_data = models.JSONField(null=True, blank=True)
    error_message = models.CharField(max_length=255, null=True, blank=True)
    orientation = models.BooleanField(default=True)
    created_by = models.CharField(max_length=255, null=True, blank=True)
    updated_by = models.CharField(max_length=255, null=True, blank=True)
    bulk_import_is_required = models.BooleanField(default=False)
    freezable = models.BooleanField(default=False)
    column_width = models.FloatField(default=2)
    entity_name = models.CharField(max_length=255, null=True, blank=True)
    is_compulsory = models.BooleanField(default=False)
    elastic_search_column_map = models.CharField(max_length=255, null=True, blank=True)
    system_prompt = models.TextField(null=True, blank=True)
    apply_validation_constraints = models.BooleanField(default=True)

    name = models.CharField(max_length=100)
    slug = models.SlugField()

    data_type = models.CharField(
        max_length=20,
        choices=PROPERTY_TYPES
    )

    is_required = models.BooleanField(default=False)
    is_filterable = models.BooleanField(default=False)
    is_searchable = models.BooleanField(default=False)
    is_sortable = models.BooleanField(default=False)

    # Extra configuration (options, validation rules, etc.)
    config = models.JSONField(default=dict, blank=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "properties"
        unique_together = (("tenant_id", "entity_type", "slug"), ("tenant_id", "field_name"))
        indexes = [
            models.Index(fields=["tenant_id", "entity_type"]),
        ]

    def save(self, *args, **kwargs):
        if self.is_unique:
            # Unset is_unique for other properties of the same entity type and tenant
            Property.all_objects.filter(
                tenant_id=self.tenant_id,
                entity_type=self.entity_type,
                is_unique=True
            ).exclude(pk=self.pk).update(is_unique=False)
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.entity_type.name}.{self.name}"
