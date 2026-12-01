"""Cerita data demo pelatihan dan penyaluran. Seluruh nama dan kejadian REKAAN.

Dijalankan lewat metode alur dengan akun demo. Dipanggil hanya dari demo/05_poliran.xml.
"""
from datetime import timedelta

from odoo import api, fields, models


class KelasPelatihan(models.Model):
    _inherit = 'guyub.kelas.pelatihan'

    @api.model
    def _guyub_muat_demo(self):
        if self.env.ref('jogja_guyub.demo_lembaga_blk', raise_if_not_found=False):
            return
        ref = lambda nama: self.env.ref('jogja_guyub.%s' % nama)
        pengelola = ref('demo_user_poliran')

        def tandai(xid, record):
            # noupdate agar upgrade berikutnya tidak menghapus data cerita
            self.env['ir.model.data']._update_xmlids(
                [{'xml_id': 'jogja_guyub.%s' % xid, 'record': record.sudo(), 'noupdate': True}])
            return record

        def sebagai(record):
            return record.with_user(pengelola)

        def hari(n):
            return fields.Date.context_today(self) + timedelta(days=n)

        def warga(xid, nama, usia, jk, minat, kontak):
            rec = self.env['guyub.pencari.kerja'].with_user(ref('demo_user_bhabin')).create({
                'name': nama, 'usia': usia, 'jenis_kelamin': jk, 'pendidikan': '3_sma',
                'desa_id': ref('desa_34_04_07_2001').id, 'kontak': kontak, 'persetujuan': True,
                'minat_ids': [(6, 0, ref('keahlian_%s' % minat).ids)]})
            tandai(xid, rec)
            sebagai(rec).action_verifikasi()
            return rec.sudo()

        nur = warga('demo_pencari_9', 'Nur Hidayati Demo', 23, 'P', 'menjahit', '0800-0000-0109')
        rina = warga('demo_pencari_10', 'Rina Kurnia Demo', 29, 'P', 'menjahit', '0800-0000-0110')
        agus, dewi = ref('demo_pencari_1'), ref('demo_pencari_2')
        rizky, wulan = ref('demo_pencari_3'), ref('demo_pencari_6')

        lembaga = tandai('demo_lembaga_blk', sebagai(self.env['guyub.lembaga.pelatihan']).create({
            'name': 'Balai Latihan Kerja Rekaan Sleman', 'jenis': 'blk',
            'desa_id': ref('desa_34_04_07_2001').id, 'kontak': '0800-0000-0301'}))

        def kelas(xid, nama, keahlian, mulai, selesai, kuota):
            return tandai(xid, sebagai(self).create({
                'name': nama, 'lembaga_id': lembaga.id,
                'keahlian_id': ref('keahlian_%s' % keahlian).id, 'tanggal_mulai': hari(mulai),
                'tanggal_selesai': hari(selesai), 'kuota': kuota, 'lokasi': 'Ruang praktik BLK'}))

        # ── Kelas menjahit yang sudah selesai ──
        jahit = kelas('demo_kelas_jahit', 'Pelatihan Menjahit Dasar (Rekaan)', 'menjahit',
                      -40, -10, 8)
        sebagai(jahit).action_daftarkan([wulan.id, nur.id, rina.id])
        sebagai(jahit).action_mulai()
        for peserta in jahit.sudo().peserta_ids:
            if peserta.pencari_id == rina:
                sebagai(peserta).action_tidak_lulus('Belum memenuhi uji praktik.')
            else:
                sebagai(peserta).action_lulus()
        sebagai(jahit).action_selesai()

        # ── Kelas las yang masih dibuka ──
        las = kelas('demo_kelas_las', 'Pelatihan Pengelasan (Rekaan)', 'las', 7, 30, 6)
        sebagai(las).action_daftarkan([agus.id, rizky.id])

        # ── Penyaluran ke usaha konveksi ──
        butuh = ref('demo_butuh_1')
        sebagai(butuh).action_usulkan([dewi.id, wulan.id, nur.id])
        for usul in butuh.sudo().penyaluran_ids:
            if usul.pencari_id in (dewi | wulan):
                sebagai(usul).action_terima()
