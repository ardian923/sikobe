"""Grafik garis SVG sederhana dan label sebaran untuk halaman capaian. Murni Python, tanpa Django."""
from __future__ import annotations

import html
from typing import Dict, List, Optional, Sequence

WARNA = ["#0F766E", "#1D4ED8", "#B45309", "#BE123C", "#6D28D9", "#0E7490", "#4D7C0F", "#9D174D"]


def label_sebaran(batas: Sequence) -> List[str]:
    """batas [56, 70, 85] -> ['< 56', '56–69', '70–84', '≥ 85']."""
    b = [int(x) for x in batas]
    return [f"< {b[0]}"] + [f"{b[i]}–{b[i + 1] - 1}" for i in range(len(b) - 1)] + [f"≥ {b[-1]}"]


def grafik_garis(label_x: Sequence[str], seri: Dict[str, Sequence[Optional[float]]], ambang, lebar: int = 620,
                 tinggi: int = 250) -> str:
    """Satu garis per seri (nilai 0-100; None = belum ada). Garis putus-putus menandai ambang."""
    L, R, T, B = 44, 70, 14, 34
    n = len(label_x)
    X = lambda i: L + (lebar - L - R) * (i / max(1, n - 1) if n > 1 else 0.5)
    Y = lambda v: T + (tinggi - T - B) * (1 - float(v) / 100)
    s = (f'<svg viewBox="0 0 {lebar} {tinggi}" role="img" aria-label="Nilai sementara tiap CPL per semester" '
         f'style="width:100%;max-width:{lebar}px;font-family:sans-serif">')
    for v in (0, 25, 50, 75, 100):
        s += (f'<line x1="{L}" x2="{lebar - R}" y1="{Y(v):.1f}" y2="{Y(v):.1f}" stroke="#E2E8F0"/>'
              f'<text x="{L - 6}" y="{Y(v) + 4:.1f}" font-size="11" fill="#475569" text-anchor="end">{v}</text>')
    for i, lab in enumerate(label_x):
        s += f'<text x="{X(i):.1f}" y="{tinggi - 10}" font-size="12" fill="#475569" text-anchor="middle">{html.escape(str(lab))}</text>'
    a = f"{float(ambang):g}"
    s += (f'<line x1="{L}" x2="{lebar - R}" y1="{Y(ambang):.1f}" y2="{Y(ambang):.1f}" stroke="#991B1B" stroke-dasharray="5 4"/>'
          f'<text x="{L + 4}" y="{Y(ambang) - 5:.1f}" font-size="11" fill="#991B1B">Ambang {a}</text>')
    for k, (nama, nilai) in enumerate(seri.items()):
        warna = WARNA[k % len(WARNA)]
        titik = [(i, float(v)) for i, v in enumerate(nilai) if v is not None]
        if not titik:
            continue
        if len(titik) > 1:
            s += f'<polyline fill="none" stroke="{warna}" stroke-width="2.5" points="{" ".join(f"{X(i):.1f},{Y(v):.1f}" for i, v in titik)}"/>'
        for i, v in titik:
            s += f'<circle cx="{X(i):.1f}" cy="{Y(v):.1f}" r="4" fill="{warna}"/>'
        i, v = titik[-1]
        s += f'<text x="{X(i) + 9:.1f}" y="{Y(v) + 4:.1f}" font-size="12" font-weight="600" fill="{warna}">{html.escape(nama)}</text>'
    return s + "</svg>"
