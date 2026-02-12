import os
import django
import uuid

# Set up Django environment
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
django.setup()

from properties.models import Property
from entities.models import Entity, EntityType
from django.core.exceptions import ValidationError

def test_validations():
    print("Starting verification tests...")
    
    # 1. Setup: Create a tenant and entity type
    tenant_id = str(uuid.uuid4())
    entity_type = EntityType.objects.create(tenant_id=tenant_id, name="Test Device", slug="test-device")
    
    # 2. Test max_length constraint
    prop_name = Property.objects.create(
        tenant_id=tenant_id,
        entity_type=entity_type,
        name="Device Name",
        slug="name",
        data_type="text",
        max_length=10,
        field_name="device_name"
    )
    
    print("Testing max_length...")
    try:
        e = Entity(tenant_id=tenant_id, entity_type=entity_type, properties={"name": "LengthIsWayTooLong"})
        e.full_clean()
        print("FAIL: Entity with too long name should have failed validation")
    except ValidationError as e:
        print(f"PASS: Correctly caught max_length violation: {e.message_dict}")

    # 3. Test is_unique constraint
    prop_sn = Property.objects.create(
        tenant_id=tenant_id,
        entity_type=entity_type,
        name="Serial Number",
        slug="sn",
        data_type="text",
        is_unique=True,
        field_name="serial_number"
    )
    
    print("Testing is_unique...")
    # Create first entity
    Entity.objects.create(tenant_id=tenant_id, entity_type=entity_type, properties={"sn": "SN123", "name": "Device 1"})
    
    # Try creating second entity with same SN
    try:
        e2 = Entity(tenant_id=tenant_id, entity_type=entity_type, properties={"sn": "SN123", "name": "Device 2"})
        e2.full_clean()
        print("FAIL: Entity with duplicate SN should have failed validation")
    except ValidationError as e:
        print(f"PASS: Correctly caught uniqueness violation: {e.message_dict}")

    # 4. Test allow_null/allow_blank constraint
    prop_req = Property.objects.create(
        tenant_id=tenant_id,
        entity_type=entity_type,
        name="Required Field",
        slug="req",
        data_type="text",
        allow_null=False,
        field_name="required_field"
    )
    
    print("Testing allow_null...")
    try:
        e3 = Entity(tenant_id=tenant_id, entity_type=entity_type, properties={"req": None, "name": "D3", "sn": "SN3"})
        e3.full_clean()
        print("FAIL: Entity with null required field should have failed validation")
    except ValidationError as e:
        print(f"PASS: Correctly caught null violation: {e.message_dict}")

    # 5. Test valid data
    print("Testing valid data...")
    try:
        e4 = Entity(tenant_id=tenant_id, entity_type=entity_type, properties={"req": "Value", "name": "D4", "sn": "SN4"})
        e4.full_clean()
        e4.save()
        print("PASS: Valid entity saved successfully")
    except ValidationError as e:
        print(f"FAIL: Valid entity failed validation: {e.message_dict}")

if __name__ == "__main__":
    try:
        test_validations()
    except Exception as e:
        print(f"Error during testing: {e}")
