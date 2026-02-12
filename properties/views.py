from django_filters.rest_framework import DjangoFilterBackend
from rest_framework.filters import SearchFilter, OrderingFilter
from rest_framework.viewsets import ModelViewSet
from rest_framework.permissions import IsAuthenticated
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework import status

from config.pagination import CustomPageNumberPagination
from config.tenant_context import get_current_tenant
from properties.filters import PropertyFilter
from properties.models import Property
from properties.serializers import PropertySerializer

class PropertyViewSet(ModelViewSet):
    """
    CRUD + bulk operations for Property
    """
    # queryset = Property.objects.all()
    def get_queryset(self):
        return Property.objects.all()
    serializer_class = PropertySerializer
    permission_classes = [IsAuthenticated]
    pagination_class = CustomPageNumberPagination

    filter_backends = [
        DjangoFilterBackend,
        SearchFilter,
        OrderingFilter,
    ]

    filterset_class = PropertyFilter

    search_fields = [
        "name",
        "slug",
    ]

    ordering_fields = [
        "name",
        "data_type",
        "created_at",
        "updated_at",
    ]

    ordering = ["created_at"]


    @action(detail=False, methods=["post"], url_path="bulk-create")
    def bulk_create(self, request):
        tenant_id = get_current_tenant()
        objs = [Property(tenant_id=tenant_id, **data) for data in request.data]

        created = Property.objects.bulk_create(objs)

        return Response(
            PropertySerializer(created, many=True).data,
            status=status.HTTP_201_CREATED
        )

    @action(detail=False, methods=["patch"], url_path="bulk-update")
    def bulk_update(self, request):
        objs = []
        fields = set()

        qs = Property.objects.all()

        for data in request.data:
            obj = qs.get(id=data["id"])
            for field, value in data.items():
                if field != "id":
                    setattr(obj, field, value)
                    fields.add(field)
            objs.append(obj)

        Property.objects.bulk_update(objs, fields=list(fields))

        return Response(
            PropertySerializer(objs, many=True).data,
            status=status.HTTP_200_OK
        )

    @action(detail=False, methods=["delete"], url_path="bulk-delete")
    def bulk_delete(self, request):
        ids = request.data.get("ids", [])
        qs = Property.objects.filter(id__in=ids)

        deleted_count = qs.count()
        qs.delete()

        return Response(
            {"deleted": deleted_count},
            status=status.HTTP_200_OK
        )


