"""Cerita data demo permasalahan. Seluruh kejadian REKAAN.

Dijalankan lewat metode alur dengan akun demo, sehingga riwayat dan kewenangannya sama
seperti pemakaian sebenarnya. Dipanggil hanya dari demo/04_masalah.xml.
"""
import base64
import io
from datetime import timedelta

from PIL import Image

from odoo import api, fields, models


def _gambar(warna):
    """Foto pengganti polos untuk demo."""
    wadah = io.BytesIO()
    Image.new('RGB', (480, 320), warna).save(wadah, 'PNG')
    return base64.b64encode(wadah.getvalue())


class Masalah(models.Model):
    _inherit = 'guyub.masalah'

    @api.model
    def _guyub_muat_demo(self):
        ref = lambda nama: self.env.ref('jogja_guyub.%s' % nama)
        if self.env.ref('jogja_guyub.demo_masalah_air', raise_if_not_found=False):
            return

        def hari(n):
            return fields.Date.context_today(self) + timedelta(days=n)

        def sebagai(user, record):
            return record.with_user(ref(user))

        def catat(xid, user, kategori, judul, uraian, prioritas='2_sedang', asal='pengaduan',
                  giat=None):
            akun = ref(user)
            sambang = ref(giat) if giat else self.env['guyub.sambang']
            rec = self.with_user(akun).create({
                'judul': judul, 'uraian': uraian, 'kategori_id': ref('kategori_%s' % kategori).id,
                'prioritas': prioritas, 'asal': 'giat' if giat else asal,
                'sambang_id': sambang.id, 'desa_id': ref('desa_34_04_07_2001').id}).sudo()
            # noupdate agar upgrade berikutnya tidak menghapus data cerita
            self.env['ir.model.data']._update_xmlids(
                [{'xml_id': 'jogja_guyub.%s' % xid, 'record': rec, 'noupdate': True}])
            return rec

        def tugas(masalah, instansi):
            return masalah.penugasan_ids.filtered(
                lambda t: t.instansi_id == ref(instansi) and t.state != 'dibatalkan')

        # ── 1. Jalur TNI: dari Komsos sampai selesai ──
        air = catat('demo_masalah_air', 'demo_user_babinsa', 'infrastruktur',
                    'Saluran air tersumbat memicu genangan',
                    'Warga mengeluhkan saluran air tersumbat sehingga air menggenang saat hujan.',
                    '3_tinggi', giat='demo_komsos_1')
        sebagai('demo_user_operator_koramil', air).action_verifikasi()
        sebagai('demo_user_operator_koramil', air).action_disposisi(
            instansi_id=ref('demo_pemkab_sleman').id, tenggat=hari(10),
            instruksi='Bersihkan saluran dan periksa penyebab sumbatan.',
            pendukung_ids=[ref('demo_koramil_depok').id])
        sebagai('demo_user_operator_pemkab', air).action_mulai_tangani()
        pendukung = tugas(air, 'demo_koramil_depok')
        sebagai('demo_user_operator_koramil', pendukung).action_tunjuk_petugas(
            ref('demo_user_babinsa').id)
        sebagai('demo_user_babinsa', pendukung).action_mulai_tugas()
        sebagai('demo_user_babinsa', pendukung).action_selesai_tugas(
            'Kerja bakti bersama warga membersihkan saluran.')
        sebagai('demo_user_operator_pemkab', air).action_lapor_hasil(
            'Sumbatan diangkat dan aliran air kembali lancar.',
            [{'foto': _gambar((46, 125, 110)), 'name': 'Saluran sesudah dibersihkan'}])
        sebagai('demo_user_operator_koramil', air).action_selesaikan(
            'Sudah dicek di lapangan dan sesuai.')

        # ── 2. Jalur Polri: menunggu evaluasi ──
        lampu = catat('demo_masalah_lampu', 'demo_user_bhabin', 'kamtibmas',
                      'Penerangan jalan mati di titik rawan',
                      'Beberapa lampu jalan mati dan warga merasa tidak aman pada malam hari.',
                      '3_tinggi', giat='demo_sambang_1')
        sebagai('demo_user_operator_polresta', lampu).action_verifikasi()
        sebagai('demo_user_operator_polresta', lampu).action_disposisi(
            instansi_id=ref('demo_pemkab_sleman').id, tenggat=hari(5),
            instruksi='Perbaiki penerangan jalan.', pendukung_ids=[ref('demo_polsek_depok').id])
        sebagai('demo_user_operator_pemkab', lampu).action_mulai_tangani()
        sebagai('demo_user_operator_polresta', tugas(lampu, 'demo_polsek_depok')) \
            .action_tunjuk_petugas(ref('demo_user_bhabin').id)
        sebagai('demo_user_bhabin', lampu).action_catat_perkembangan(
            'Patroli malam ditambah selama lampu belum menyala.')
        sebagai('demo_user_operator_pemkab', lampu).action_lapor_hasil(
            'Lampu yang mati sudah diganti.',
            [{'foto': _gambar((38, 70, 120)), 'name': 'Lampu sesudah diganti'}])

        # ── 3. Sedang ditangani dan lewat tenggat ──
        sampah = catat('demo_masalah_sampah', 'demo_user_bhabin', 'sosial',
                       'Tumpukan sampah di lahan kosong',
                       'Sampah menumpuk di lahan kosong dekat permukiman dan menimbulkan bau.')
        sebagai('demo_user_operator_polresta', sampah).action_verifikasi()
        sebagai('demo_user_operator_polresta', sampah).action_disposisi(
            instansi_id=ref('demo_pemkab_sleman').id, tenggat=hari(-3),
            instruksi='Angkut sampah dan tertibkan lokasi.')
        sebagai('demo_user_operator_pemkab', sampah).action_mulai_tangani()

        # ── 4. Baru didisposisi ──
        kerja = catat('demo_masalah_pemuda', 'demo_user_bhabin', 'ekonomi',
                      'Banyak pemuda belum punya pekerjaan',
                      'Pengurus karang taruna meminta pelatihan keterampilan bagi pemuda.',
                      asal='temuan')
        sebagai('demo_user_operator_polresta', kerja).action_verifikasi()
        sebagai('demo_user_operator_polresta', kerja).action_disposisi(
            instansi_id=ref('demo_opd_tenaga_kerja').id, tenggat=hari(14),
            instruksi='Tinjau kebutuhan pelatihan.')

        # ── 5. Terverifikasi, 6. Baru, 7. Ditolak ──
        irigasi = catat('demo_masalah_irigasi', 'demo_user_babinsa', 'ekonomi',
                        'Kelompok tani membutuhkan pendampingan pengairan',
                        'Pasokan air ke lahan tidak merata menjelang musim tanam.',
                        giat='demo_komsos_2')
        sebagai('demo_user_operator_koramil', irigasi).action_verifikasi()
        catat('demo_masalah_parkir', 'demo_user_babinsa', 'layanan',
              'Parkir menutup akses jalan warga',
              'Kendaraan yang parkir di bahu jalan menyulitkan warga keluar masuk gang.',
              '1_rendah')
        ganda = catat('demo_masalah_ditolak', 'demo_user_bhabin', 'lainnya',
                      'Laporan ulang soal penerangan jalan',
                      'Isinya sama dengan laporan penerangan jalan yang sudah dicatat.',
                      '1_rendah')
        sebagai('demo_user_operator_polresta', ganda).action_tolak(
            'Sudah tercatat pada laporan lain.')
