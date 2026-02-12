from django.core.exceptions import ValidationError
from datetime import date
import re



EMAIL_REGEX = re.compile(r"[^@]+@[^@]+\.[^@]+")


def validate_property_value(prop, value):
    data_type = prop.data_type
    config = prop.config or {}
    
    # Check for null values
    if value is None:
        if not prop.allow_null:
            raise ValidationError(prop.error_message or f"{prop.slug} cannot be null")
        return

    # Check for blank values (empty strings)
    if isinstance(value, str) and not value.strip():
        if not prop.allow_blank:
            raise ValidationError(prop.error_message or f"{prop.slug} cannot be blank")

    if data_type == "text":
        if not isinstance(value, str):
            raise ValidationError(prop.error_message or f"{prop.slug} must be a string")

        if len(value) < prop.min_length:
            raise ValidationError(prop.error_message or f"{prop.slug} must be at least {prop.min_length} characters")
        
        if len(value) > prop.max_length:
            raise ValidationError(prop.error_message or f"{prop.slug} must be at most {prop.max_length} characters")

        if config.get("format") == "email":
            if not EMAIL_REGEX.match(value):
                raise ValidationError(prop.error_message or f"{prop.slug} must be a valid email")

    elif data_type == "number":
        try:
            val = float(value)
        except (ValueError, TypeError):
            raise ValidationError(prop.error_message or f"{prop.slug} must be a number")

        if "min" in config and val < config["min"]:
            raise ValidationError(prop.error_message or f"{prop.slug} must be >= {config['min']}")

        if "max" in config and val > config["max"]:
            raise ValidationError(prop.error_message or f"{prop.slug} must be <= {config['max']}")

    elif data_type == "boolean":
        if not isinstance(value, bool):
            raise ValidationError(prop.error_message or f"{prop.slug} must be boolean")

    elif data_type == "date":
        if not isinstance(value, str):
            raise ValidationError(prop.error_message or f"{prop.slug} must be ISO date string")

        try:
            date.fromisoformat(value)
        except ValueError:
            raise ValidationError(prop.error_message or f"{prop.slug} must be YYYY-MM-DD")

    elif data_type == "select":
        # Check both prop.options and config.get("options")
        options = prop.options or config.get("options", [])
        if value not in options:
            raise ValidationError(
                prop.error_message or f"{prop.slug} must be one of {options}"
            )

    elif data_type == "multi_select":
        options = prop.options or config.get("options", [])
        if not isinstance(value, list):
            raise ValidationError(prop.error_message or f"{prop.slug} must be a list")

        invalid = [v for v in value if v not in options]
        if invalid:
            raise ValidationError(
                prop.error_message or f"{prop.slug} has invalid values {invalid}"
            )

    else:
        raise ValidationError(f"Unsupported property type {data_type}")


def validate_entities_batch(tenant_id, entity_type_id, entities_data, exclude_ids=None):
    """
    Validates a batch of entity data against the schema (Property models).
    entities_data: list of dicts or Entity objects. Each should have a 'properties' dict.
    exclude_ids: list of IDs to exclude from DB uniqueness checks (for updates).
    
    Returns:
        tuple: (valid_indices, errors_dict)
        - valid_indices: list of indices that passed validation
        - errors_dict: {index: [error_messages]} for failed validations
    """
    from properties.models import Property
    from entities.models import Entity

    errors = {}  # index -> list of error messages
    
    # 1. Fetch schema
    schema_props = Property.all_objects.filter(
        tenant_id=tenant_id,
        entity_type_id=entity_type_id
    )
    schema_map = {p.slug: p for p in schema_props}
    unique_prop = next((p for p in schema_props if p.is_unique), None)

    if not unique_prop:
        raise ValidationError(f"No unique field defined for entity type {entity_type_id}. Please mark one property as unique.")

    # Values seen in this batch for internal uniqueness check
    # {prop_slug: {value: index}}
    batch_values = {p.slug: {} for p in schema_props if p.is_unique}

    for index, data in enumerate(entities_data):
        item_errors = []
        # Support both dicts (from views) and model instances (from clean)
        props = data.get('properties') if isinstance(data, dict) else data.properties
        
        if props is None:
            item_errors.append("Properties field is required")
            errors[index] = item_errors
            continue

        # Check for unknown keys
        for key in props.keys():
            if key not in schema_map:
                item_errors.append(f"Unknown property: {key}")

        # Validate each property in schema
        for prop_slug, prop in schema_map.items():
            value = props.get(prop_slug)
            
            # Required check
            if prop.is_required and prop_slug not in props:
                item_errors.append(f"Missing required property: {prop_slug}")
                continue

            # Skip if not provided and not required (handled by validate_property_value if null/blank rules exist)
            if prop_slug not in props:
                continue

            # Type & rules validation
            try:
                validate_property_value(prop, value)
            except ValidationError as e:
                for msg in e.messages:
                    item_errors.append(f"{prop_slug}: {msg}")

            # Internal Batch Uniqueness Check
            if prop.is_unique and value is not None:
                if value in batch_values[prop_slug]:
                    msg = prop.error_message or f"Duplicate value '{value}' for unique field '{prop_slug}' found in batch."
                    item_errors.append(msg)
                else:
                    batch_values[prop_slug][value] = index

                # DB Uniqueness Check
                qs = Entity.all_objects.filter(
                    tenant_id=tenant_id,
                    entity_type_id=entity_type_id
                ).filter(**{f"properties__{prop_slug}": value})
                
                if exclude_ids:
                    # If we are validating an object by index, we might need a better way to map index to ID
                    # For now, assume if exclude_ids is provided, it matches the entries_data list length or is handled by the caller
                    if isinstance(data, Entity) and data.pk:
                        qs = qs.exclude(pk=data.pk)
                    elif isinstance(data, dict) and data.get('id'):
                        qs = qs.exclude(pk=data.get('id'))

                if qs.exists():
                    msg = prop.error_message or f"{prop_slug} must be unique. Value '{value}' already exists."
                    item_errors.append(msg)

        if item_errors:
            errors[index] = item_errors

    # Return valid indices and errors
    valid_indices = [i for i in range(len(entities_data)) if i not in errors]
    return valid_indices, errors
