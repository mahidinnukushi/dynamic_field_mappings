import django_filters

from config.filters import LazyAllValuesMultipleFilter
from properties.models import Property


class PropertyFilter(django_filters.FilterSet):
    """
    Declarative filters for Property
    """

    tenant_id = LazyAllValuesMultipleFilter(
        field_name="tenant_id"
    )

    entity_type = LazyAllValuesMultipleFilter(
        field_name="entity_type_id"
    )

    name = django_filters.CharFilter(
        field_name="name",
        lookup_expr="icontains"
    )

    slug = django_filters.CharFilter(
        field_name="slug",
        lookup_expr="iexact"
    )

    data_type = django_filters.CharFilter(
        field_name="data_type",
        lookup_expr="iexact"
    )

    is_required = django_filters.BooleanFilter()

    class Meta:
        model = Property
        fields = [
            "entity_type",
            "name",
            "slug",
            "data_type",
            "is_required",
        ]
