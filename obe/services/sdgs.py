"""Data awal SDGs dan pembantu. Murni Python, tanpa Django."""
import re
from typing import Union

# Dimuat dengan `python manage.py muat_sdgs`; admin dapat menambah atau mengubahnya lewat halaman admin.
SDGS_DATA = [
    ("SDGs 01", "Mengakhiri kemiskinan dalam segala bentuk dimanapun"),
    ("SDGs 02", "Mengakhiri kelaparan, mencapai ketahanan pangan dan peningkatan gizi, dan mencanangkan pertanian berkelanjutan"),
    ("SDGs 03", "Menjamin kehidupan yang sehat dan meningkatkan kesejahteraan seluruh penduduk semua usia"),
    ("SDGs 04", "Menjamin kualitas pendidikan yang inklusif dan merata, serta meningkatkan kesempatan belajar sepanjang hayat untuk semua"),
    ("SDGs 05", "Mencapai kesetaraan gender dan memberdayakan kaum perempuan"),
    ("SDGs 06", "Menjamin ketersediaan pengelolaan air bersih dan sanitasi yang berkelanjutan untuk semua"),
    ("SDGs 07", "Menjamin akses energi yang terjangkau, andal, berkelanjutan dan modern untuk semua"),
    ("SDGs 08", "Meningkatkan pertumbuhan ekonomi yang inklusif dan berkelanjutan, kesempatan kerja yang produktif dan menyeluruh, serta pekerjaan yang layak untuk semua"),
    ("SDGs 09", "Membangun infrastruktur yang tangguh, meningkatkan industri inklusif dan berkelanjutan, serta mendorong inovasi"),
    ("SDGs 10", "Mengurangi kesenjangan intra dan antar negara"),
    ("SDGs 11", "Menjadikan kota dan pemukiman inklusif, aman, tangguh, dan berkelanjutan"),
    ("SDGs 12", "Menjamin pola produksi dan konsumsi yang berkelanjutan"),
    ("SDGs 13", "Mengambil tindakan cepat untuk mengatasi perubahan iklim dan dampaknya"),
    ("SDGs 14", "Melestarikan dan memanfaatkan secara berkelanjutan sumber daya kelautan dan samudera untuk pembangunan berkelanjutan"),
    ("SDGs 15", "Melindungi, merestorasi, dan meningkatkan pemanfaatan berkelanjutan ekosistem daratan, mengelola hutan secara lestari, menghentikan penggurunan, memulihkan degradasi lahan, serta menghentikan kehilangan keanekaragaman hayati"),
    ("SDGs 16", "Menguatkan masyarakat yang inklusif dan damai untuk pembangunan berkelanjutan, Menyediakan akses keadilan untuk semua, dan membangun kelembagaan yang efektif, akuntabel, dan inklusif di semua tingkatan"),
]


def nomor_sdgs(kode: str) -> Union[int, str]:
    """'SDGs 02' -> 2 (angka di ujung kode); bila tidak ada angka, kembalikan kode apa adanya."""
    m = re.search(r"(\d+)\s*$", kode or "")
    return int(m.group(1)) if m else (kode or "")
