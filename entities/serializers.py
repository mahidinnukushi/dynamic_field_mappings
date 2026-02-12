from rest_framework import serializers
from entities.models import EntityType, Entity


class EntityTypeSerializer(serializers.ModelSerializer):
    class Meta:
        model = EntityType
        fields = (
            "id",
            "tenant_id",
            "name",
            "slug",
            "is_system",
            "created_at",
            "updated_at",
        )
        read_only_fields = ("id", "created_at", "updated_at")


class EntitySerializer(serializers.ModelSerializer):
    class Meta:
        model = Entity
        fields = (
            "id",
            "tenant_id",
            "entity_type",
            "properties",
            "created_at",
            "updated_at",
        )
        read_only_fields = ("id", "created_at", "updated_at")