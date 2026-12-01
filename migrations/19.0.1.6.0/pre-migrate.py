"""Klasifikasi Rahasia pada permasalahan dihapus: perkara rahasia tidak dicatat di sistem ini.

Dijalankan sebelum kolom klasifikasi dibuang. Tanpa klasifikasi, permasalahan lama yang
Rahasia akan terlihat lebih luas, jadi upgrade dihentikan agar diputuskan manusia.
"""
from odoo.exceptions import UserError


def migrate(cr, version):
    cr.execute("""SELECT 1 FROM information_schema.columns
                   WHERE table_name = 'guyub_masalah' AND column_name = 'klasifikasi'""")
    if not cr.fetchone():
        return
    cr.execute("SELECT name FROM guyub_masalah WHERE klasifikasi = 'rahasia' ORDER BY name")
    nomor = [baris[0] for baris in cr.fetchall()]
    if nomor:
        raise UserError(
            'Upgrade dihentikan: masih ada permasalahan berklasifikasi Rahasia (%s). Perkara '
            'rahasia tidak lagi dicatat di sistem ini. Pindahkan atau hapus datanya lebih dulu.'
            % ', '.join(nomor))
