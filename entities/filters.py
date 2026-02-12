import django_filters

from config.filters import LazyAllValuesMultipleFilter
from entities.models import EntityType, Entity


class EntityTypeFilter(django_filters.FilterSet):
    """
    Declarative filters for EntityType
    """

    name = django_filters.CharFilter(
        field_name="name",
        lookup_expr="icontains"
    )

    slug = django_filters.CharFilter(
        field_name="slug",
        lookup_expr="iexact"
    )

    is_system = django_filters.BooleanFilter()

    class Meta:
        model = EntityType
        fields = [
            "name",
            "slug",
            "is_system",
        ]





class EntityFilter(django_filters.FilterSet):
    """
    Filters for Entity records
    """

    tenant_id = LazyAllValuesMultipleFilter(
        field_name="tenant_id"
    )

    entity_type = LazyAllValuesMultipleFilter(
        field_name="entity_type_id"
    )

    created_from = django_filters.DateTimeFilter(
        field_name="created_at",
        lookup_expr="gte"
    )

    created_to = django_filters.DateTimeFilter(
        field_name="created_at",
        lookup_expr="lte"
    )

    class Meta:
        model = Entity
        fields = [
            "tenant_id",
            "entity_type",
            "created_from",
            "created_to",
        ]
