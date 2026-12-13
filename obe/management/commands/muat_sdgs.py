from django.core.management.base import BaseCommand

from obe.models import SDGs
from obe.services.sdgs import SDGS_DATA


class Command(BaseCommand):
    help = "Memuat 16 SDGs awal. Hanya menambah yang belum ada; isian yang sudah diubah admin tidak ditimpa."

    def handle(self, *args, **options):
        baru = 0
        for kode, deskripsi in SDGS_DATA:
            _, dibuat = SDGs.objects.get_or_create(kode=kode, defaults={"deskripsi": deskripsi})
            baru += dibuat
        self.stdout.write(f"{baru} SDGs ditambahkan, {len(SDGS_DATA) - baru} sudah ada.")
