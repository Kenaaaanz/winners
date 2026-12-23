from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('core', '0008_pos_sales_delegation_and_reservations'),
    ]

    operations = [
        migrations.AlterField(
            model_name='sale',
            name='tax_rate',
            field=models.DecimalField(decimal_places=2, default=0, max_digits=5),
        ),
    ]
