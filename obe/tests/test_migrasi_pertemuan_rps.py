from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.test import TransactionTestCase


class MigrasiPertemuanRpsTests(TransactionTestCase):
    def test_data_lama_dipertahankan(self):
        lama = [('obe', '0005_aiconfiguration')]
        baru = [('obe', '0006_pertemuan_rps_fields')]
        executor = MigrationExecutor(connection)
        executor.migrate(lama)
        apps = executor.loader.project_state(lama).apps
        Prodi, Kurikulum, MataKuliah, Pertemuan = [apps.get_model('obe', n) for n in
                                                    ('Prodi', 'Kurikulum', 'MataKuliah', 'Pertemuan')]
        prodi = Prodi.objects.create(kode='P', nama='Prodi')
        kurikulum = Kurikulum.objects.create(prodi=prodi, tahun_mulai=2023)
        mk = MataKuliah.objects.create(kurikulum=kurikulum, kode='M', nama='MK', sks=2)
        p = Pertemuan.objects.create(mata_kuliah=mk, nomor=1, materi='Materi lama')
        executor = MigrationExecutor(connection)
        executor.migrate(baru)
        Baru = executor.loader.project_state(baru).apps.get_model('obe', 'Pertemuan')
        hasil = Baru.objects.get(pk=p.pk)
        self.assertEqual((hasil.mata_kuliah_id, hasil.nomor, hasil.materi), (mk.pk, 1, 'Materi lama'))
        self.assertEqual((hasil.indikator, hasil.kriteria_teknik, hasil.metode_luring, hasil.aktivitas_daring),
                         ('', '', '', ''))
