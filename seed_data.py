import os
import django
from django.db import connection

# Setup Django environment
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')
django.setup()

from django.contrib.auth.models import User
from entities.models import EntityType, Entity
from properties.models import Property
from config.tenant_context import set_current_tenant

def create_tenant_if_missing(tenant_id):
    with connection.cursor() as cursor:
        cursor.execute("SELECT 1 FROM tenant_info WHERE tenant_id = %s", [tenant_id])
        if cursor.fetchone():
            print(f"Tenant '{tenant_id}' already exists in tenant_info.")
            return

        print(f"Creating tenant '{tenant_id}' in tenant_info...")
        
        # We'll copy values from 'dynamic-entity' if available, otherwise use defaults
        cursor.execute("SELECT country, state, revenue, employ_count, industry, sub_industry, host, port, user, password, database, engine FROM tenant_info WHERE tenant_id = 'dynamic-entity'")
        row = cursor.fetchone()
        
        if row:
            columns = ("tenant_id", "name", "referrer_id", "country", "state", "revenue", "employ_count", "industry", "sub_industry", "host", "port", "user", "password", "database", "engine", "billing_status", "status", "created_at", "updated_at")
            # Quote column names to avoid reserved keywords like 'user'
            quoted_columns = [f'"{col}"' for col in columns]
            
            from django.utils import timezone
            now = timezone.now()
            
            values = (tenant_id, tenant_id, tenant_id) + row + (True, True, now, now)
            placeholders = ", ".join(["%s"] * len(columns))
            sql = f"INSERT INTO tenant_info ({', '.join(quoted_columns)}) VALUES ({placeholders})"
            cursor.execute(sql, values)
        else:
            # Fallback for fresh DB
            from django.utils import timezone
            now = timezone.now()
            columns = ("tenant_id", "name", "referrer_id", "country", "host", "port", "user", "password", "database", "engine", "billing_status", "status", "created_at", "updated_at")
            quoted_columns = [f'"{col}"' for col in columns]
            placeholders = ", ".join(["%s"] * len(columns))
            sql = f"INSERT INTO tenant_info ({', '.join(quoted_columns)}) VALUES ({placeholders})"
            values = (tenant_id, tenant_id, tenant_id, "India", b"", 0, b"", b"", b"", "django.db.backends.mysql", True, True, now, now)
            cursor.execute(sql, values)
        
        print(f"Tenant '{tenant_id}' created.")

def seed_data():
    tenant_id = "new-tenant"
    
    # Ensure tenant exists in tenant_info due to FK constraint
    create_tenant_if_missing(tenant_id)
    
    set_current_tenant(tenant_id)
    print(f"Seeding data for tenant: {tenant_id}")

    # 1. Create Superuser
    username = "admin@newtenant.com"
    email = "admin@newtenant.com"
    password = "securepassword123"
    
    if not User.objects.filter(username=username).exists():
        User.objects.create_superuser(username=username, email=email, password=password)
        print(f"Superuser {username} created.")
    else:
        print(f"Superuser {username} already exists.")

    # 2. Create Entity Types
    company_et, created = EntityType.all_objects.get_or_create(
        tenant_id=tenant_id,
        slug="company",
        defaults={"name": "Company"}
    )
    if created: print("EntityType 'Company' created.")

    contact_et, created = EntityType.all_objects.get_or_create(
        tenant_id=tenant_id,
        slug="contact",
        defaults={"name": "Contact"}
    )
    if created: print("EntityType 'Contact' created.")

    # 3. Create Properties for Company
    # Name
    Property.all_objects.get_or_create(
        tenant_id=tenant_id,
        entity_type=company_et,
        slug="name",
        defaults={"name": "Name", "data_type": "text", "is_required": True}
    )
    # Industry
    Property.all_objects.get_or_create(
        tenant_id=tenant_id,
        entity_type=company_et,
        slug="industry",
        defaults={
            "name": "Industry", 
            "data_type": "select", 
            "config": {"options": ["Tech", "Finance", "Healthcare", "Retail"]}
        }
    )
    # Revenue
    Property.all_objects.get_or_create(
        tenant_id=tenant_id,
        entity_type=company_et,
        slug="revenue",
        defaults={"name": "Revenue", "data_type": "number"}
    )
    print("Properties for Company created.")

    # 4. Create Properties for Contact
    # First Name
    Property.all_objects.get_or_create(
        tenant_id=tenant_id,
        entity_type=contact_et,
        slug="first_name",
        defaults={"name": "First Name", "data_type": "text", "is_required": True}
    )
    # Last Name
    Property.all_objects.get_or_create(
        tenant_id=tenant_id,
        entity_type=contact_et,
        slug="last_name",
        defaults={"name": "Last Name", "data_type": "text"}
    )
    # Email
    Property.all_objects.get_or_create(
        tenant_id=tenant_id,
        entity_type=contact_et,
        slug="email",
        defaults={
            "name": "Email", 
            "data_type": "text", 
            "config": {"format": "email"}
        }
    )
    # Phone
    Property.all_objects.get_or_create(
        tenant_id=tenant_id,
        entity_type=contact_et,
        slug="phone",
        defaults={"name": "Phone", "data_type": "text"}
    )
    print("Properties for Contact created.")

    # 5. Create Entities
    # Companies
    companies_data = [
        {"name": "TechCorp", "industry": "Tech", "revenue": 1000000},
        {"name": "FinSafe", "industry": "Finance", "revenue": 5000000},
    ]
    for data in companies_data:
        # Using filter check to avoid duplicates since get_or_create is tricky with JSONField
        if not Entity.all_objects.filter(tenant_id=tenant_id, entity_type=company_et, properties__name=data["name"]).exists():
            Entity.objects.create(entity_type=company_et, properties=data)
            print(f"Company '{data['name']}' created.")

    # Contacts
    contacts_data = [
        {"first_name": "John", "last_name": "Doe", "email": "john.doe@techcorp.com", "phone": "123-456-7890"},
        {"first_name": "Jane", "last_name": "Smith", "email": "jane.smith@finsafe.com", "phone": "098-765-4321"},
    ]
    for data in contacts_data:
        if not Entity.all_objects.filter(tenant_id=tenant_id, entity_type=contact_et, properties__first_name=data["first_name"]).exists():
            Entity.objects.create(entity_type=contact_et, properties=data)
            print(f"Contact '{data['first_name']}' created.")

    print("Seeding completed successfully.")

if __name__ == "__main__":
    seed_data()
