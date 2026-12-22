"""Alur UI periode, salinan RPS, nilai kelas paralel dan ekspor."""
from decimal import Decimal
from io import BytesIO
import tarfile
from xml.etree import ElementTree

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.urls import reverse
from docx import Document
from openpyxl import load_workbook

from obe.models import (Asesmen, CPL, CPMK, Kelas, Kurikulum, MataKuliah, Nilai,
                        Mahasiswa, Pendaftaran, Periode, Pertemuan, PertemuanAsesmen, Prodi, RencanaCPLMK, RPS, SubCPMK)


class IntegrasiPeriodeUI(TestCase):
    def test_alur_salin_nilai_dan_ekspor(self):
        prodi = Prodi.objects.create(kode='TP', nama='Teknik Pertanian')
        kur = Kurikulum.objects.create(prodi=prodi, tahun_mulai=2023)
        mk = MataKuliah.objects.create(kurikulum=kur, kode='TP201', nama='Teknologi', sks=3)
        cpl = CPL.objects.create(kurikulum=kur, kode='CPL1', deskripsi='Capaian')
        RencanaCPLMK.objects.create(mata_kuliah=mk, cpl=cpl)
        for kode in ('20241', '20242'):
            response = self.client.post(reverse('obe:periode_daftar', args=[kur.pk]), {'kode': kode})
            self.assertEqual(response.status_code, 302)
        lama, baru = (Periode.objects.get(kurikulum=kur, kode=k) for k in ('20241', '20242'))
        response = self.client.post(reverse('obe:rps_daftar', args=[mk.pk]), {'periode': lama.pk})
        self.assertEqual(response.status_code, 302)
        sumber = RPS.objects.get(mata_kuliah=mk, periode=lama)
        sumber.deskripsi = 'Deskripsi sumber unik'
        sumber.save()
        c = CPMK.objects.create(rps=sumber, cpl=cpl, kode='CPMK1', deskripsi='Capaian mata kuliah')
        s = SubCPMK.objects.create(cpmk=c, cpl=cpl, kode='SUB1', deskripsi='Kemampuan')
        a = Asesmen.objects.create(sub_cpmk=s, jenis='tugas', persen_dalam_sub=100)
        p = Pertemuan.objects.create(rps=sumber, nomor=1, sub_cpmk=s, materi='Materi unik',
            indikator='Indikator', kriteria_teknik='Kriteria', metode_luring='Tatap muka', aktivitas_daring='Diskusi')
        PertemuanAsesmen.objects.create(pertemuan=p, asesmen=a)
        kelas_sumber = Kelas.objects.create(rps=sumber, nama_kelas='Lama')
        mhs_sumber = Mahasiswa.objects.create(nim='A1C023001', nama='Mahasiswa Lama', prodi=prodi)
        daftar_sumber = Pendaftaran.objects.create(kelas=kelas_sumber, mahasiswa=mhs_sumber)
        Nilai.objects.create(pendaftaran=daftar_sumber, asesmen=a, skor=70)
        response = self.client.post(reverse('obe:rps_daftar', args=[mk.pk]), {'periode': baru.pk, 'sumber': sumber.pk})
        self.assertEqual(response.status_code, 302)
        tujuan = RPS.objects.get(mata_kuliah=mk, periode=baru)
        self.assertIn(f'rps={tujuan.pk}', response.url)
        self.assertEqual(tujuan.deskripsi, sumber.deskripsi)
        c2 = tujuan.cpmk.get(); s2 = c2.sub_cpmk.get(); a2 = s2.asesmen.get(); p2 = tujuan.pertemuan.get()
        self.assertNotEqual(c.pk, c2.pk)
        self.assertNotEqual(s.pk, s2.pk)
        self.assertNotEqual(a.pk, a2.pk)
        self.assertEqual((c2.cpl, c2.kode, c2.deskripsi), (c.cpl, c.kode, c.deskripsi))
        self.assertEqual((s2.cpl, s2.kode, s2.deskripsi), (s.cpl, s.kode, s.deskripsi))
        self.assertEqual((a2.jenis, a2.persen_dalam_sub), (a.jenis, a.persen_dalam_sub))
        for field in ('nomor', 'materi', 'indikator', 'kriteria_teknik', 'metode_luring', 'aktivitas_daring'):
            self.assertEqual(getattr(p2, field), getattr(p, field))
        self.assertEqual(p2.sub_cpmk, s2)
        self.assertEqual(p2.tanda_asesmen.get().asesmen, a2)
        self.assertFalse(tujuan.kelas.exists())
        kelas = []
        for nama in ('A', 'B'):
            response = self.client.post(reverse('obe:kelas_daftar', args=[mk.pk]), {'rps': tujuan.pk, 'nama_kelas': nama})
            self.assertEqual(response.status_code, 302)
            kelas.append(Kelas.objects.get(rps=tujuan, nama_kelas=nama))
        template_a = self.client.get(reverse('obe:kelas_template', args=[kelas[0].pk]))
        self.assertEqual(template_a.status_code, 200)
        salah_kelas = SimpleUploadedFile('nilai.xlsx', template_a.content)
        response = self.client.post(reverse('obe:kelas_unggah', args=[kelas[1].pk]), {'berkas': salah_kelas})
        self.assertContains(response, 'kelas lain')
        self.assertFalse(Pendaftaran.objects.filter(kelas__in=kelas).exists())
        self.assertNotIn('nilai_pratinjau', self.client.session)
        for k, nim, nama, skor in zip(kelas, ('A1C024001', 'A1C024002'), ('Andi', 'Budi'), (85, 45)):
            template = self.client.get(reverse('obe:kelas_template', args=[k.pk]))
            self.assertEqual(template.status_code, 200)
            wb = load_workbook(BytesIO(template.content))
            wb['Nilai'].append([nim, nama, skor])
            buf = BytesIO(); wb.save(buf)
            upload = SimpleUploadedFile('nilai.xlsx', buf.getvalue(), content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
            response = self.client.post(reverse('obe:kelas_unggah', args=[k.pk]), {'berkas': upload})
            self.assertRedirects(response, reverse('obe:kelas_pratinjau', args=[k.pk]))
            self.assertContains(self.client.get(response.url), nim)
            self.assertRedirects(self.client.post(reverse('obe:kelas_simpan', args=[k.pk])), reverse('obe:kelas', args=[k.pk]))
        for k, nim, skor in zip(kelas, ('A1C024001', 'A1C024002'), (85, 45)):
            nilai = Nilai.objects.get(pendaftaran__kelas=k)
            self.assertEqual((nilai.pendaftaran.mahasiswa_id, nilai.asesmen_id, nilai.skor), (nim, a2.pk, Decimal(skor)))
            doc = self.client.get(reverse('obe:portofolio_unduh', args=[mk.pk]), {'kelas': k.pk})
            self.assertEqual(doc.status_code, 200)
            teks = '\n'.join(cell.text for table in Document(BytesIO(doc.content)).tables for row in table.rows for cell in row.cells)
            self.assertIn(nim, teks)
            self.assertNotIn('A1C024002' if nim.endswith('001') else 'A1C024001', teks)
        response = self.client.get(reverse('obe:rps_unduh', args=[mk.pk]), {'rps': tujuan.pk})
        self.assertEqual(response.status_code, 200)
        doc = Document(BytesIO(response.content))
        teks = '\n'.join([p.text for p in doc.paragraphs] + [c.text for t in doc.tables for r in t.rows for c in r.cells])
        self.assertIn('Materi unik', teks)
        response = self.client.get(reverse('obe:eldiru_unduh', args=[mk.pk]), {'rps': tujuan.pk})
        self.assertEqual(response.status_code, 200)
        with tarfile.open(fileobj=BytesIO(response.content), mode='r:gz') as arsip:
            self.assertIn('moodle_backup.xml', arsip.getnames())
            ElementTree.fromstring(arsip.extractfile('moodle_backup.xml').read())
