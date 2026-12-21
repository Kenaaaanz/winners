import django.db.models.deletion
from django.db import migrations, models


def grant_existing_pos_access(apps, schema_editor):
    Profile = apps.get_model('core', 'Profile')
    eligible_roles = {'ADMIN', 'STAFF', 'CASHIER'}

    for profile in Profile.objects.all().iterator():
        role = (profile.role or '').upper()
        profile.role = role
        profile.can_make_sales = role in eligible_roles
        profile.save(update_fields=['role', 'can_make_sales'])


class Migration(migrations.Migration):

    dependencies = [
        ('core', '0007_sale_email_tracking'),
    ]

    operations = [
        migrations.AlterField(
            model_name='profile',
            name='role',
            field=models.CharField(
                choices=[
                    ('ADMIN', 'Administrator'),
                    ('MANAGER', 'Manager'),
                    ('STAFF', 'Staff'),
                    ('CASHIER', 'Cashier'),
                    ('ANALYST', 'Analyst'),
                ],
                default='STAFF',
                max_length=50,
            ),
        ),
        migrations.AddField(
            model_name='profile',
            name='can_make_sales',
            field=models.BooleanField(
                default=False,
                verbose_name='Can make sales on POS',
            ),
        ),
        migrations.AlterField(
            model_name='stockreservation',
            name='sale',
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.CASCADE,
                related_name='stock_reservations',
                to='core.sale',
            ),
        ),
        migrations.RunPython(grant_existing_pos_access, migrations.RunPython.noop),
    ]
