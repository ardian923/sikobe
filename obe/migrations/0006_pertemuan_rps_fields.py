from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [('obe', '0005_aiconfiguration')]

    operations = [
        migrations.AddField(
            model_name='pertemuan', name=name,
            field=models.TextField(blank=True, default=''),
        )
        for name in ('indikator', 'kriteria_teknik', 'metode_luring', 'aktivitas_daring')
    ]
