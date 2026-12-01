"""Klasifikasi Rahasia pada giat dihapus: giat rahasia tidak dicatat di sistem ini.

Dijalankan sebelum kolom klasifikasi dibuang. Tanpa klasifikasi, giat lama yang Rahasia
akan terlihat oleh instansi peserta. Karena itu data demo rahasia dihapus, sedangkan
giat rahasia lain menghentikan upgrade agar diputuskan manusia.
"""
from odoo.exceptions import UserError


def migrate(cr, version):
    cr.execute("""
        SELECT s.id, s.name, d.name
          FROM guyub_sambang s
     LEFT JOIN ir_model_data d ON d.module = 'jogja_guyub' AND d.model = 'guyub.sambang'
                              AND d.res_id = s.id
         WHERE s.klasifikasi = 'rahasia'
    """)
    rahasia = cr.fetchall()
    lain = [nomor for _id, nomor, xmlid in rahasia if not (xmlid or '').startswith('demo_')]
    if lain:
        raise UserError(
            'Upgrade dihentikan: masih ada giat berklasifikasi Rahasia (%s). Giat rahasia tidak '
            'lagi dicatat di sistem ini. Pindahkan atau hapus datanya lebih dulu.' % ', '.join(lain))
    ids = [baris[0] for baris in rahasia]
    if ids:
        # Relasi peserta ikut terhapus; data lain yang masih menaut akan menggagalkan penghapusan
        cr.execute('DELETE FROM guyub_sambang WHERE id IN %s', [tuple(ids)])
        cr.execute("""DELETE FROM ir_model_data
                       WHERE module = 'jogja_guyub' AND model = 'guyub.sambang' AND res_id IN %s""",
                   [tuple(ids)])
