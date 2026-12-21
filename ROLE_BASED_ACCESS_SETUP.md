# Role-Based Access Control Setup Guide

## Overview
Your Winners platform now has a comprehensive role-based access control system that restricts app access based on user roles.

## Available Roles

| Role | Permissions | Access |
|------|------------|--------|
| **ADMIN** | Inventory, Analytics, Customers, Sales, M-Pesa, Settings | Full management access; POS sales are separately delegated |
| **MANAGER** | Inventory, Analytics, Customers, Sales, M-Pesa, Reports | Management & analysis features |
| **STAFF** | Customers, Sales | Sales operations |
| **CASHIER** | Sales | Sales operations |
| **ANALYST** | Analytics, Reports | Reporting & analysis only |

POS access is granted per user with the **Can make sales on POS** checkbox in the user's Profile section in Django admin. Superusers always retain POS access. Newly created accounts do not receive POS sales access by default; the migration preserves existing POS access for users whose existing role was ADMIN, STAFF, or CASHIER.

## App Access Mapping

- **POS** → Requires: superuser status or the **Can make sales on POS** profile setting
- **INVENTORY** → Requires: ADMIN or MANAGER
- **ANALYTICS** → Requires: ADMIN, MANAGER, or ANALYST
- **CORE (Customers/Sales)** → Requires: ADMIN, MANAGER, STAFF, or CASHIER
- **MPESA** → Requires: ADMIN or MANAGER

## Setup Instructions

### 1. Create Default Roles
Run this command once to set up the role/group system:

```bash
python manage.py setup_roles
```

Output will show:
```
✓ Created role: ADMIN
✓ Created role: MANAGER
✓ Created role: STAFF
✓ Created role: CASHIER
✓ Created role: ANALYST

✓ Successfully created 5 new roles!

Role Permissions:
------------------------------------------------------------
ADMIN           → INVENTORY, ANALYTICS, CUSTOMERS, SALES, MPESA, SETTINGS
MANAGER         → INVENTORY, ANALYTICS, CUSTOMERS, SALES, MPESA, REPORTS
STAFF           → CUSTOMERS, SALES
CASHIER         → SALES
ANALYST         → ANALYTICS, REPORTS
```

### 2. Assign Roles to Users

You can assign roles to users via Django admin or programmatically:

#### Via Django Admin:
1. Go to `/admin/auth/user/`
2. Edit a user and expand the **Profile** section
3. Set their **Role** field to one of: ADMIN, MANAGER, STAFF, CASHIER, or ANALYST
4. Enable **Can make sales on POS** if they should be allowed to use the POS and create sales
5. Save

#### Programmatically:
```python
from core.models import Profile
from django.contrib.auth.models import User

user = User.objects.get(username='john_doe')
profile = Profile.objects.get(user=user)
profile.role = 'CASHIER'  # or 'STAFF', 'MANAGER', 'ANALYST', 'ADMIN'
profile.can_make_sales = True
profile.save()
```

### 3. Default Role Assignment

If a user doesn't have a profile or role assigned, they default to **STAFF** role. POS sales access remains disabled until delegated by an administrator.

```python
def get_user_role(user):
    try:
        profile = Profile.objects.get(user=user)
        return profile.role
    except Profile.DoesNotExist:
        return 'STAFF'  # Change this default if needed
```

## How It Works

### Access Control Layers

#### 1. **Middleware-Level Control** (App-wide)
The `RoleRequiredMiddleware` checks every request to an app and verifies the user has access before the view even loads.

#### 2. **View-Level Control** (Specific views)
Individual views use the `@require_role()` decorator for granular control:

```python
# Analytics views - Manager and Analyst only
@require_role('ADMIN', 'MANAGER', 'ANALYST')
@login_required
def analytics_dashboard(request):
    ...

# POS views - explicit superuser or per-user sales delegation
@require_pos_access
@login_required
def pos_dashboard(request):
    ...
```

### Behavior

**When Access is Denied:**
- Web requests → Redirect to dashboard with error message
- AJAX requests → Return JSON error response (status 403)

**Error Messages:**
```json
{
    "success": false,
    "error": "Access denied. You do not have permission to access this app."
}
```

## Usage Examples

### Check User Permissions Programmatically

```python
from core.permissions import user_has_role, user_has_permission, get_user_role

# Get user's role
role = get_user_role(request.user)  # Returns: 'STAFF', 'MANAGER', etc.

# Check if user has specific role
if user_has_role(request.user, 'MANAGER'):
    # Allow manager-specific action
    pass

# Check if user has permission
if user_has_permission(request.user, 'ANALYTICS'):
    # Allow analytics access
    pass
```

### Add Role Protection to New Views

```python
from core.permissions import require_role

@require_role('MANAGER', 'ADMIN')  # Only managers and admins
@login_required
def new_report_view(request):
    ...

# Multiple roles allowed
@require_role('MANAGER', 'ADMIN')  # Managers and admins
@login_required
def inventory_check_view(request):
    ...
```

## Currently Protected Views

### Analytics (Manager/Analyst only)
- Analytics Dashboard
- Sales Report
- Product Performance
- Customer Insights
- Financial Report
- Inventory Report

### Inventory (Manager only)
- Product List
- Product Create/Update
- Purchase Orders

### POS (Delegated users only)
- POS Dashboard and sales processing are available to superusers and users enabled in the user's Profile section in Django admin.

## Creating New Roles

To add new roles, edit `ROLE_PERMISSIONS` in [core/permissions.py](core/permissions.py):

```python
ROLE_PERMISSIONS = {
    'ADMIN': ['INVENTORY', 'ANALYTICS', ...],
    'MANAGER': ['INVENTORY', 'ANALYTICS', ...],
    'STAFF': ['CUSTOMERS', 'SALES'],
    'YOUR_NEW_ROLE': ['ANALYTICS'],  # Add here
    ...
}
```

Then run setup again:
```bash
python manage.py setup_roles
```

## Password/Access Protection

Currently, access control is based on user roles in the Profile model. To implement separate passwords for different features:

1. **Option 1: Use Session-Based Feature Flags**
   - Create a separate authentication flow in your frontend
   - Store feature access in session upon verification

2. **Option 2: Use Two-Factor Authentication**
   - Install: `pip install django-otp`
   - Set up per-app MFA requirements

3. **Option 3: Add a Feature Access Table**
   - Create a model: `FeatureAccess(user, feature, password_hash)`
   - Check during middleware execution

Let me know if you'd like me to implement option 2 or 3!

## Troubleshooting

### User can't access anything
- Check if user has a Profile record
- Verify Profile.role is set to a valid role
- Default role is 'STAFF' if not assigned

### "Access denied" but should have access
- Check ROLE_PERMISSIONS mapping in permissions.py
- Verify user's profile role matches required roles
- Check APP_PERMISSIONS for app configuration

### Role changes not taking effect immediately
- Roles are read on each request (no caching)
- Changes should be immediate
- Clear browser cache if issues persist
