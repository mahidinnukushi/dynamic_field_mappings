from rest_framework import serializers
from properties.models import Property


class PropertySerializer(serializers.ModelSerializer):
    class Meta:
        model = Property
        fields = (
            "id",
            "tenant_id",
            "entity_type",
            "name",
            "slug",
            "data_type",
            "is_required",
            "config",
            "form",
            "config_type",
            "field_name",
            "label",
            "field_type",
            "allow_blank",
            "allow_null",
            "max_length",
            "min_length",
            "is_unique",
            "is_active",
            "is_static",
            "is_hidden",
            "default_value",
            "options",
            "sequence",
            "meta_data",
            "error_message",
            "orientation",
            "created_by",
            "updated_by",
            "bulk_import_is_required",
            "freezable",
            "column_width",
            "entity_name",
            "is_compulsory",
            "elastic_search_column_map",
            "system_prompt",
            "apply_validation_constraints",
            "created_at",
            "updated_at",
        )
        read_only_fields = ("id", "created_at", "updated_at")
