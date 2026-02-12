from collections import defaultdict

from rest_framework import status
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.viewsets import ModelViewSet
from rest_framework.permissions import IsAuthenticated
from django_filters.rest_framework import DjangoFilterBackend
from rest_framework.filters import SearchFilter, OrderingFilter

from config.pagination import CustomPageNumberPagination
from config.tenant_context import get_current_tenant
from entities.models import EntityType, Entity
from entities.serializers import EntityTypeSerializer, EntitySerializer
from entities.filters import EntityTypeFilter, EntityFilter
from properties.models import Property
from django.db.models import DateField
from django.core.exceptions import ValidationError


from django.db.models.fields.json import KeyTextTransform
from django.db.models import Q, TextField
from django.db.models.functions import Cast


class EntityTypeViewSet(ModelViewSet):
    """
    CRUD + bulk operations for EntityType
    """
    serializer_class = EntityTypeSerializer
    permission_classes = [IsAuthenticated]

    # queryset = EntityType.objects.all()  # Avoid static evaluation
    def get_queryset(self):
        return EntityType.objects.all()
    pagination_class = CustomPageNumberPagination

    filter_backends = [
        DjangoFilterBackend,
        SearchFilter,
        OrderingFilter,
    ]

    filterset_class = EntityTypeFilter

    search_fields = [
        "name",
        "slug",
    ]
    ordering_fields = [
        "name",
        "slug",
        "created_at",
        "updated_at",
    ]

    ordering = ["created_at"]


    @action(detail=False, methods=["post"], url_path="bulk-create")
    def bulk_create(self, request):
        tenant_id = get_current_tenant()
        objs = [
            EntityType(tenant_id=tenant_id, **data)
            for data in request.data
        ]

        created = EntityType.objects.bulk_create(objs)

        return Response(
            EntityTypeSerializer(created, many=True).data,
            status=status.HTTP_201_CREATED
        )


    @action(detail=False, methods=["patch"], url_path="bulk-update")
    def bulk_update(self, request):
        objs = []
        fields = set()
        qs = EntityType.objects.all()
        errors = []

        for data in request.data:
            obj = qs.filter(id=data.get("id")).first()
            if not obj:
                errors.append({"id": data.get("id"), "error": "Not found"})
                continue
            for field, value in data.items():
                if field != "id":
                    setattr(obj, field, value)
                    fields.add(field)
            objs.append(obj)

        if objs:
            EntityType.objects.bulk_update(objs, fields=list(fields))

        return Response(
            {
                "updated": EntityTypeSerializer(objs, many=True).data,
                "errors": errors
            },
            status=status.HTTP_200_OK
        )

    @action(detail=False, methods=["delete"], url_path="bulk-delete")
    def bulk_delete(self, request):
        ids = request.data.get("ids", [])

        qs = EntityType.objects.filter(id__in=ids)
        deleted_count = qs.count()
        qs.delete()

        return Response(
            {"deleted": deleted_count},
            status=status.HTTP_200_OK
        )




class EntityViewSet(ModelViewSet):
    """
    CRUD + bulk operations for Entity
    """

    serializer_class = EntitySerializer
    permission_classes = [IsAuthenticated]

    # queryset = Entity.objects.all() # Avoid static evaluation
    def get_queryset(self):
        return Entity.objects.all()
    pagination_class = CustomPageNumberPagination

    filter_backends = [
        DjangoFilterBackend,
        SearchFilter,
        OrderingFilter,
    ]

    filterset_class = EntityFilter

    search_fields = []

    ordering_fields = [
        "created_at",
        "updated_at",
    ]

    ordering = ["-created_at"]



    def filter_queryset(self, queryset):
        queryset = super().filter_queryset(queryset)

        request = self.request
        tenant_id = get_current_tenant()
        entity_type_id = request.query_params.get("entity_type")

        # entity_type is mandatory for dynamic filters/search
        if not entity_type_id:
            return queryset

        # ✅ ALWAYS scope base queryset
        # queryset = queryset.filter(
        #     tenant_id=tenant_id,
        #     entity_type_id=entity_type_id
        # )

        # -------------------------------------------------
        # Load filterable properties
        # -------------------------------------------------
        allowed_props = Property.objects.filter(
            tenant_id=tenant_id,
            entity_type_id=entity_type_id,
            is_filterable=True
        ).values_list("slug", "data_type")

        allowed_map = dict(allowed_props)

        # -------------------------------------------------
        # Apply dynamic JSON filters
        # -------------------------------------------------
        filters = self._extract_dynamic_filters(request, allowed_map)


        for prop, rules in filters.items():
            data_type = allowed_map[prop]
            queryset = self._apply_json_filter(
                queryset,
                prop,
                rules,
                data_type
            )

        search_term = request.query_params.get("search")
        if search_term:
            if entity_type_id:
                searchable_props = list(
                        Property.objects.filter(
                            tenant_id=tenant_id,
                            entity_type_id=entity_type_id,
                            is_searchable=True
                        ).values_list("slug", flat=True)
                    )
            else:
                searchable_props = list(
                    Property.objects.filter(
                        tenant_id=tenant_id,
                        is_searchable=True
                    ).values_list("slug", flat=True)
                )

            if searchable_props:
                queryset = self._apply_json_search(
                    queryset,
                    search_term,
                    searchable_props
                )

        return queryset



    def _extract_dynamic_filters(self, request, allowed_map):
        filters = defaultdict(list)

        for key, value in request.query_params.items():
            if not key.startswith("filters[") or not key.endswith("]"):
                continue

            raw = key[8:-1].lower()  # filters[...]
            if "__" in raw:
                prop, op = raw.split("__", 1)
            else:
                prop, op = raw, "eq"

            if prop not in allowed_map or op not in ("eq", "gte", "lte", "neq", "lt","gt"):
                continue

            values = request.query_params.getlist(key)

            for value in values:
                filters[prop].append((op, value))

        return filters


    def _apply_json_filter(self, queryset, key, rules, data_type):
        """
        queryset  : base queryset
        key       : JSON key inside `properties`
        rules     : list of (op, value)
        data_type : text | select | number | boolean | date
        """

        # 1️⃣ Group rules by operator
        op_groups = defaultdict(list)
        for op, value in rules:
            op_groups[op].append(value)

        final_q = Q()

        # 2️⃣ TEXT / SELECT
        if data_type in ("text", "select"):
            for op, values in op_groups.items():
                q = Q()

                if op == "eq":
                    # OR across same operator
                    for value in values:
                        q |= Q(**{f"properties__{key}__icontains": value})

                elif op == "neq":
                    # AND of negations
                    for value in values:
                        q &= ~Q(**{f"properties__{key}__icontains": value})

                final_q &= q

            return queryset.filter(final_q)

        # 3️⃣ NUMBER
        if data_type == "number":
            for op, values in op_groups.items():
                for value in values:
                    try:
                        num = float(value)
                    except ValueError:
                        continue

                    lookup = f"properties__{key}"
                    if op == "gte":
                        lookup += "__gte"
                    elif op == "lte":
                        lookup += "__lte"
                    elif op == "eq":
                        lookup += "__exact"

                    elif op == "lt":
                        lookup += "__lt"
                    elif op == "gt":
                        lookup += "__gt"
                    else:
                        continue

                    final_q &= Q(**{lookup: num})
                    print(final_q)

            return queryset.filter(final_q)

        # 4️⃣ BOOLEAN
        if data_type == "boolean":
            for op, values in op_groups.items():
                for value in values:
                    bool_val = value.lower() == "true"
                    final_q &= Q(**{f"properties__{key}": bool_val})

            return queryset.filter(final_q)

        # 5️⃣ DATE
        if data_type == "date":
            annotated_field = f"_date_{key}"

            queryset = queryset.annotate(
                **{
                    annotated_field: Cast(
                        KeyTextTransform(key, "properties"),
                        DateField()
                    )
                }
            )

            for op, values in op_groups.items():
                for value in values:
                    if op == "eq":
                        final_q &= Q(**{annotated_field: value})
                    elif op == "gte":
                        final_q &= Q(**{f"{annotated_field}__gte": value})
                    elif op == "lte":
                        final_q &= Q(**{f"{annotated_field}__lte": value})

            return queryset.filter(final_q)

        return queryset

    def _apply_json_search(self, queryset, search_term, searchable_props):
        annotations = {}

        for slug in searchable_props:
            annotation_name = f"_search_{slug}"

            # ✅ BOTH arguments must be STRINGS
            annotations[annotation_name] = Cast(
                KeyTextTransform(slug, "properties"),
                TextField()
            )

        queryset = queryset.annotate(**annotations)

        q = Q()
        for slug in searchable_props:
            q |= Q(**{f"_search_{slug}__icontains": search_term})

        print(q)

        return queryset.filter(q)

    @action(detail=False, methods=["post"], url_path="bulk-create")
    def bulk_create(self, request):
        from entities.validators import validate_entities_batch
        
        tenant_id = get_current_tenant()
        entity_type_id = request.query_params.get("entity_type") or (request.data[0].get("entity_type") if request.data else None)

        if not entity_type_id:
             return Response({"error": "entity_type is required"}, status=status.HTTP_400_BAD_REQUEST)

        # Validate and get valid/invalid indices
        try:
            valid_indices, errors = validate_entities_batch(
                tenant_id=tenant_id,
                entity_type_id=entity_type_id,
                entities_data=request.data
            )
        except ValidationError as e:
            # This only happens if no unique field is defined
            return Response({"error": str(e)}, status=status.HTTP_400_BAD_REQUEST)

        # Create only valid entities
        valid_data = [request.data[i] for i in valid_indices]
        created = []
        
        if valid_data:
            objs = [
                Entity(
                    tenant_id=tenant_id,
                    **data
                )
                for data in valid_data
            ]
            created = Entity.objects.bulk_create(objs)

        # Prepare response
        response_data = {
            "created": EntitySerializer(created, many=True).data,
            "created_count": len(created),
            "failed_count": len(errors),
        }
        
        if errors:
            response_data["errors"] = errors

        status_code = status.HTTP_201_CREATED if created else status.HTTP_400_BAD_REQUEST
        return Response(response_data, status=status_code)

    @action(detail=False, methods=["patch"], url_path="bulk-update")
    def bulk_update(self, request):
        from entities.validators import validate_entities_batch
        
        tenant_id = get_current_tenant()
        entity_type_id = request.query_params.get("entity_type")
        
        if not entity_type_id:
             # Try to get it from the first object if not in query params
             if request.data:
                 first_obj = Entity.objects.filter(id=request.data[0].get("id")).first()
                 if first_obj:
                     entity_type_id = first_obj.entity_type_id

        if not entity_type_id:
             return Response({"error": "entity_type is required (either in query params or inferred from data)"}, status=status.HTTP_400_BAD_REQUEST)

        # Validate and get valid/invalid indices
        try:
            valid_indices, errors = validate_entities_batch(
                tenant_id=tenant_id,
                entity_type_id=entity_type_id,
                entities_data=request.data,
                exclude_ids=[d.get("id") for d in request.data if d.get("id")]
            )
        except ValidationError as e:
            # This only happens if no unique field is defined
            return Response({"error": str(e)}, status=status.HTTP_400_BAD_REQUEST)

        # Update only valid entities
        valid_data = [request.data[i] for i in valid_indices]
        objs = []
        fields = set()

        qs = Entity.objects.all()

        for data in valid_data:
            obj = qs.get(id=data["id"])

            for field, value in data.items():
                if field != "id":
                    setattr(obj, field, value)
                    fields.add(field)

            objs.append(obj)

        if objs:
            Entity.objects.bulk_update(objs, fields=list(fields))

        # Prepare response
        response_data = {
            "updated": EntitySerializer(objs, many=True).data,
            "updated_count": len(objs),
            "failed_count": len(errors),
        }
        
        if errors:
            response_data["errors"] = errors

        status_code = status.HTTP_200_OK if objs else status.HTTP_400_BAD_REQUEST
        return Response(response_data, status=status_code)

    @action(detail=False, methods=["delete"], url_path="bulk-delete")
    def bulk_delete(self, request):
        ids = request.data.get("ids", [])

        qs = Entity.objects.filter(id__in=ids)
        deleted = qs.count()
        qs.delete()

        return Response(
            {"deleted": deleted},
            status=status.HTTP_200_OK
        )

    @action(detail=False, methods=["get"], url_path="csv-template")
    def csv_template(self, request):
        """Download CSV template for bulk import"""
        import csv
        from django.http import HttpResponse
        
        entity_type_id = request.query_params.get("entity_type")
        if not entity_type_id:
            return Response({"error": "entity_type is required"}, status=status.HTTP_400_BAD_REQUEST)
        
        tenant_id = get_current_tenant()
        
        # Get properties for this entity type
        properties = Property.objects.filter(
            tenant_id=tenant_id,
            entity_type_id=entity_type_id
        ).order_by('sequence', 'slug')
        
        if not properties.exists():
            return Response({"error": "No properties defined for this entity type"}, status=status.HTTP_400_BAD_REQUEST)
        
        # Create CSV response
        response = HttpResponse(content_type='text/csv')
        response['Content-Disposition'] = f'attachment; filename="entity_import_template.csv"'
        
        writer = csv.writer(response)
        
        # Write headers (property slugs)
        headers = ['id'] + [prop.slug for prop in properties]
        writer.writerow(headers)
        
        # Write example row with type hints
        example_row = ['']  # id is empty for new records
        for prop in properties:
            if prop.data_type == 'text':
                example_row.append(f'Example text ({prop.label or prop.name})')
            elif prop.data_type == 'number':
                example_row.append('123.45')
            elif prop.data_type == 'boolean':
                example_row.append('true')
            elif prop.data_type == 'date':
                example_row.append('2024-01-01')
            elif prop.data_type == 'select':
                options = prop.options or prop.config.get('options', [])
                example_row.append(options[0] if options else 'option1')
            elif prop.data_type == 'multi_select':
                example_row.append('["option1","option2"]')
            else:
                example_row.append('value')
        
        writer.writerow(example_row)
        
        return response

    @action(detail=False, methods=["post"], url_path="csv-import")
    def csv_import(self, request):
        """Import entities from CSV file"""
        import csv
        import io
        import json
        from entities.validators import validate_entities_batch
        
        entity_type_id = request.query_params.get("entity_type")
        if not entity_type_id:
            return Response({"error": "entity_type is required"}, status=status.HTTP_400_BAD_REQUEST)
        
        if 'file' not in request.FILES:
            return Response({"error": "CSV file is required"}, status=status.HTTP_400_BAD_REQUEST)
        
        tenant_id = get_current_tenant()
        csv_file = request.FILES['file']
        
        # Read and parse CSV
        try:
            decoded_file = csv_file.read().decode('utf-8')
            csv_reader = csv.DictReader(io.StringIO(decoded_file))
            
            # Convert CSV rows to entity data
            entities_data = []
            for row in csv_reader:
                # Parse properties
                properties = {}
                for key, value in row.items():
                    if key == 'id':
                        continue
                    if not value or value.strip() == '':
                        continue  # Skip empty values
                    
                    # Try to parse as JSON for arrays
                    if value.startswith('['):
                        try:
                            properties[key] = json.loads(value)
                        except json.JSONDecodeError:
                            properties[key] = value
                    elif value.lower() in ('true', 'false'):
                        properties[key] = value.lower() == 'true'
                    else:
                        properties[key] = value
                
                entities_data.append({
                    "entity_type": int(entity_type_id),
                    "properties": properties
                })
            
        except Exception as e:
            return Response({"error": f"Failed to parse CSV: {str(e)}"}, status=status.HTTP_400_BAD_REQUEST)
        
        if not entities_data:
            return Response({"error": "No valid data found in CSV"}, status=status.HTTP_400_BAD_REQUEST)
        
        # Validate and get valid/invalid indices
        try:
            valid_indices, errors = validate_entities_batch(
                tenant_id=tenant_id,
                entity_type_id=int(entity_type_id),
                entities_data=entities_data
            )
        except ValidationError as e:
            return Response({"error": str(e)}, status=status.HTTP_400_BAD_REQUEST)
        
        # Create only valid entities
        valid_data = [entities_data[i] for i in valid_indices]

        for data in valid_data:
            data.pop("entity_type", None)
            data["entity_type_id"] = int(entity_type_id)

        created = []
        
        if valid_data:
            objs = [
                Entity(
                    tenant_id=tenant_id,
                    **data
                )
                for data in valid_data
            ]
            created = Entity.objects.bulk_create(objs,batch_size=1000)
        
        # Prepare response
        response_data = {
            "imported": len(created),
            "failed": len(errors),
            "total": len(entities_data)
        }
        
        if errors:
            # Adjust error indices to match CSV row numbers (add 2 for header + 0-indexing)
            csv_errors = {f"row_{idx + 2}": msgs for idx, msgs in errors.items()}
            response_data["errors"] = csv_errors
        
        status_code = status.HTTP_201_CREATED if created else status.HTTP_400_BAD_REQUEST
        return Response(response_data, status=status_code)

    @action(detail=False, methods=["get"], url_path="csv-export")
    def csv_export(self, request):
        """Export entities to CSV file"""
        import csv
        import json
        from django.http import HttpResponse
        
        entity_type_id = request.query_params.get("entity_type")
        if not entity_type_id:
            return Response({"error": "entity_type is required"}, status=status.HTTP_400_BAD_REQUEST)
        
        tenant_id = get_current_tenant()
        
        # Get properties for this entity type
        properties = Property.objects.filter(
            tenant_id=tenant_id,
            entity_type_id=entity_type_id
        ).order_by('sequence', 'slug')
        
        # Get entities (apply same filtering as list view)
        queryset = self.filter_queryset(self.get_queryset())
        entities = queryset.filter(entity_type_id=entity_type_id)
        
        # Create CSV response
        response = HttpResponse(content_type='text/csv')
        response['Content-Disposition'] = f'attachment; filename="entities_export.csv"'
        
        writer = csv.writer(response)
        
        # Write headers
        headers = ['id'] + [prop.slug for prop in properties]
        writer.writerow(headers)
        
        # Write entity data
        for entity in entities:
            row = [entity.id]
            for prop in properties:
                value = entity.properties.get(prop.slug, '')
                # Convert lists to JSON string
                if isinstance(value, list):
                    value = json.dumps(value)
                row.append(value)
            writer.writerow(row)
        
        return response

    @action(detail=False, methods=["post"], url_path="csv-upsert")
    def csv_upsert(self, request):
        """Bulk create or update entities from CSV file (upsert based on unique field)"""
        import csv
        import io
        import json
        from entities.validators import validate_entities_batch
        
        entity_type_id = request.query_params.get("entity_type")
        if not entity_type_id:
            return Response({"error": "entity_type is required"}, status=status.HTTP_400_BAD_REQUEST)
        
        if 'file' not in request.FILES:
            return Response({"error": "CSV file is required"}, status=status.HTTP_400_BAD_REQUEST)
        
        tenant_id = get_current_tenant()
        csv_file = request.FILES['file']
        
        # Get the unique property for this entity type
        unique_prop = Property.objects.filter(
            tenant_id=tenant_id,
            entity_type_id=entity_type_id,
            is_unique=True
        ).first()
        
        if not unique_prop:
            return Response({"error": "No unique field defined for this entity type"}, status=status.HTTP_400_BAD_REQUEST)
        
        unique_field_slug = unique_prop.slug
        
        # Read and parse CSV
        try:
            decoded_file = csv_file.read().decode('utf-8')
            csv_reader = csv.DictReader(io.StringIO(decoded_file))
            
            # Convert CSV rows to entity data
            entities_data = []
            unique_values = []
            
            for row in csv_reader:
                # Parse properties
                properties = {}
                for key, value in row.items():
                    if key == 'id':
                        continue  # Ignore id column if present
                    if not value or value.strip() == '':
                        continue
                    
                    # Try to parse as JSON for arrays
                    if value.startswith('['):
                        try:
                            properties[key] = json.loads(value)
                        except json.JSONDecodeError:
                            properties[key] = value
                    elif value.lower() in ('true', 'false'):
                        properties[key] = value.lower() == 'true'
                    else:
                        properties[key] = value
                
                # Track unique field value for matching
                unique_value = properties.get(unique_field_slug)
                unique_values.append(unique_value)
                
                entities_data.append({
                    "entity_type": entity_type_id,
                    "properties": properties
                })
            
        except Exception as e:
            return Response({"error": f"Failed to parse CSV: {str(e)}"}, status=status.HTTP_400_BAD_REQUEST)
        
        if not entities_data:
            return Response({"error": "No valid data found in CSV"}, status=status.HTTP_400_BAD_REQUEST)
        
        # Find existing entities by unique field values
        existing_entities = {}
        if unique_values:
            # Filter out None values
            valid_unique_values = [v for v in unique_values if v is not None]

            if valid_unique_values:
                existing_qs = Entity.objects.filter(
                    tenant_id=tenant_id,
                    entity_type_id=int(entity_type_id)
                )
                for entity in existing_qs:
                    unique_val = entity.properties.get(unique_field_slug)
                    if unique_val in valid_unique_values:
                        existing_entities[unique_val] = entity
        
        # Separate into create and update operations
        create_data = []
        update_data = []
        
        for idx, data in enumerate(entities_data):
            unique_val = unique_values[idx]
            if unique_val and unique_val in existing_entities:
                # Update existing
                existing_entity = existing_entities[unique_val]
                update_data.append({
                    "id": existing_entity.id,
                    "entity_type": int(entity_type_id),
                    "properties": data["properties"]
                })
            else:
                # Create new
                create_data.append(data)
        
        # Validate all data (both create and update)
        all_data = create_data + update_data
        try:
            valid_indices, errors = validate_entities_batch(
                tenant_id=tenant_id,
                entity_type_id=entity_type_id,
                entities_data=all_data,
                exclude_ids=[d.get("id") for d in update_data if d.get("id")]
            )
        except ValidationError as e:
            return Response({"error": str(e)}, status=status.HTTP_400_BAD_REQUEST)
        
        # Separate valid indices into create and update
        create_count = len(create_data)
        valid_create_indices = [i for i in valid_indices if i < create_count]
        valid_update_indices = [i - create_count for i in valid_indices if i >= create_count]
        
        # Create new entities
        created = []
        if valid_create_indices:
            valid_create = [create_data[i] for i in valid_create_indices]
            objs = [
                Entity(
                    tenant_id=tenant_id,
                    **data
                )
                for data in valid_create
            ]
            created = Entity.objects.bulk_create(objs)
        
        # Update existing entities
        updated = []
        if valid_update_indices:
            valid_update = [update_data[i] for i in valid_update_indices]
            objs = []
            fields = set()
            
            qs = Entity.objects.all()
            
            for data in valid_update:
                try:
                    obj = qs.get(id=data["id"])
                    
                    for field, value in data.items():
                        if field != "id":
                            setattr(obj, field, value)
                            fields.add(field)
                    
                    objs.append(obj)
                except Entity.DoesNotExist:
                    pass
            
            if objs:
                Entity.objects.bulk_update(objs, fields=list(fields))
                updated = objs
        
        # Prepare response
        response_data = {
            "created": len(created),
            "updated": len(updated),
            "failed": len(errors),
            "total": len(entities_data)
        }
        
        if errors:
            # Adjust error indices to match CSV row numbers
            csv_errors = {f"row_{idx + 2}": msgs for idx, msgs in errors.items()}
            response_data["errors"] = csv_errors
        
        status_code = status.HTTP_200_OK if (created or updated) else status.HTTP_400_BAD_REQUEST
        return Response(response_data, status=status_code)
