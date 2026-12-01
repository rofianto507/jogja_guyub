"""Data demo di luar Sleman agar peta DIY tidak hanya menyala di satu wilayah.

Seluruh nama dan kejadian REKAAN. Dijalankan lewat metode alur dengan akun demo.
Dipanggil hanya dari demo/06_wilayah.xml.
"""
import base64
import io
from datetime import timedelta

from PIL import Image

from odoo import api, fields, models

# kunci: (kode kabupaten, nama kapanewon/kemantren atau None, akun petugas Polri, instansi Pemda)
WILAYAH = {
    'bantul': ('3402', 'Sewon', 'demo_user_bhabin_sewon', 'demo_pemkab_bantul'),
    'kota': ('3471', 'Gondokusuman', 'demo_user_bhabin_gondokusuman', 'demo_pemkot_yogyakarta'),
    'kulonprogo': ('3401', None, 'demo_user_bhabin_kulonprogo', 'demo_pemkab_kulon_progo'),
    'gunungkidul': ('3403', None, 'demo_user_bhabin_gunungkidul', 'demo_pemkab_gunungkidul'),
}

# (xmlid, wilayah, desa ke-, pencatat, hari lalu, uraian, instansi peserta)
GIAT = [
    ('bantul_1', 'bantul', 0, None, 55, 'Sambang ke sentra kerajinan warga.',
     ['demo_koramil_sewon', 'demo_kapanewon_sewon']),
    ('bantul_2', 'bantul', 1, None, 23, 'Sambang ke pos ronda dan tokoh masyarakat.', []),
    ('bantul_3', 'bantul', 0, 'demo_user_babinsa_sewon', 12,
     'Komsos dengan kelompok tani mengenai saluran irigasi.', ['demo_kapanewon_sewon']),
    ('kota_1', 'kota', 0, None, 70, 'Sambang ke pedagang di sekitar pasar.',
     ['demo_kemantren_gondokusuman']),
    ('kota_2', 'kota', 1, None, 34, 'Sambang ke karang taruna setempat.',
     ['demo_koramil_gondokusuman', 'demo_kemantren_gondokusuman']),
    ('kota_3', 'kota', 0, None, 8, 'Sambang menindaklanjuti keluhan warga.', []),
    ('kulonprogo_1', 'kulonprogo', 0, None, 41, 'Sambang ke dusun bersama perangkat setempat.',
     ['demo_pemkab_kulon_progo']),
    ('gunungkidul_1', 'gunungkidul', 0, None, 64, 'Sambang terkait kebutuhan air warga.',
     ['demo_kodim_gunungkidul', 'demo_pemkab_gunungkidul']),
    ('gunungkidul_2', 'gunungkidul', 1, None, 17, 'Sambang ke kelompok usaha pemuda.', []),
]

# (xmlid, wilayah, desa ke-, kategori, judul, status akhir, tenggat dalam hari, pencatat)
MASALAH = [
    ('bantul_a', 'bantul', 0, 'kamtibmas', 'Balap liar pada malam akhir pekan', 'selesai', 6, None),
    ('bantul_b', 'bantul', 1, 'ekonomi', 'Perajin kesulitan memasarkan produk', 'ditangani', 12, None),
    ('bantul_c', 'bantul', 0, 'infrastruktur', 'Saluran irigasi rusak', 'ditangani', -6,
     'demo_user_babinsa_sewon'),
    ('kota_a', 'kota', 0, 'kamtibmas', 'Parkir liar memicu keributan', 'selesai', 4, None),
    ('kota_b', 'kota', 1, 'kamtibmas', 'Pencurian helm di area parkir', 'evaluasi', 8, None),
    ('kota_c', 'kota', 0, 'sosial', 'Anak putus sekolah perlu pendampingan', 'didisposisi', 15, None),
    ('kota_d', 'kota', 1, 'layanan', 'Antrean layanan administrasi panjang', 'baru', 0, None),
    ('kulonprogo_a', 'kulonprogo', 0, 'bencana', 'Tebing rawan longsor dekat permukiman',
     'didisposisi', 9, None),
    ('gunungkidul_a', 'gunungkidul', 0, 'sosial', 'Warga kesulitan air bersih', 'selesai', 3, None),
    ('gunungkidul_b', 'gunungkidul', 1, 'ekonomi', 'Usaha pemuda kekurangan keterampilan',
     'terverifikasi', 0, None),
]


class Masalah(models.Model):
    _inherit = 'guyub.masalah'

    @api.model
    def _guyub_muat_demo_wilayah(self):
        if self.env.ref('jogja_guyub.demo_giat_bantul_1', raise_if_not_found=False):
            return
        ref = lambda nama: self.env.ref('jogja_guyub.%s' % nama)
        pengelola = ref('demo_user_poliran')
        korem = ref('demo_user_operator_korem')
        pemda = ref('demo_user_operator_pemda')

        def tandai(xid, record):
            # noupdate agar upgrade berikutnya tidak menghapus data cerita
            self.env['ir.model.data']._update_xmlids(
                [{'xml_id': 'jogja_guyub.%s' % xid, 'record': record.sudo(), 'noupdate': True}])
            return record.sudo()

        def hari(n):
            return fields.Date.context_today(self) + timedelta(days=n)

        def desa(kunci, ke=0):
            kabupaten, kapanewon = WILAYAH[kunci][:2]
            syarat = [('kabupaten_id.code', '=', kabupaten)]
            if kapanewon:
                syarat.append(('kecamatan_id.name', '=', kapanewon))
            semua = self.env['guyub.desa'].search(syarat, order='code')
            # Tanpa kapanewon tertentu, ambil dari dua tempat yang berjauhan
            return semua[ke if kapanewon else ke * (len(semua) // 2)]

        for xid, kunci, ke, pencatat, lalu, uraian, peserta in GIAT:
            akun = ref(pencatat or WILAYAH[kunci][2])
            tandai('demo_giat_%s' % xid, self.env['guyub.sambang'].with_user(akun).create({
                'tanggal': hari(-lalu), 'desa_id': desa(kunci, ke).id, 'uraian': uraian,
                'peserta_instansi_ids': [(6, 0, [ref(p).id for p in peserta])]}))

        foto = io.BytesIO()
        Image.new('RGB', (480, 320), (58, 110, 122)).save(foto, 'PNG')
        bukti = [{'foto': base64.b64encode(foto.getvalue()), 'name': 'Foto pengganti'}]

        for xid, kunci, ke, kategori, judul, akhir, tenggat, pencatat in MASALAH:
            akun = ref(pencatat or WILAYAH[kunci][2])
            rec = tandai('demo_masalah_%s' % xid, self.with_user(akun).create({
                'judul': judul, 'uraian': '%s (kejadian rekaan).' % judul, 'asal': 'temuan',
                'kategori_id': ref('kategori_%s' % kategori).id, 'desa_id': desa(kunci, ke).id}))
            if akhir == 'baru':
                continue
            # Laporan Polri diverifikasi dan dinilai Operator Polda; laporan TNI oleh Korem
            penilai = korem if pencatat else pengelola
            rec.with_user(penilai).action_verifikasi()
            if akhir == 'terverifikasi':
                continue
            rec.with_user(penilai).action_disposisi(
                instansi_id=ref(WILAYAH[kunci][3]).id, tenggat=hari(tenggat),
                instruksi='Tindak lanjuti sesuai kewenangan.')
            if akhir == 'didisposisi':
                continue
            rec.with_user(pemda).action_mulai_tangani()
            if akhir == 'ditangani':
                continue
            rec.with_user(pemda).action_lapor_hasil('Sudah ditindaklanjuti di lapangan.', bukti)
            if akhir == 'selesai':
                rec.with_user(penilai).action_selesaikan('Hasil sudah dicek.')

        self._guyub_muat_demo_wilayah_poliran(ref, tandai, desa, hari)

    @api.model
    def _guyub_muat_demo_wilayah_poliran(self, ref, tandai, desa, hari):
        pengelola = ref('demo_user_poliran')
        keahlian = lambda kode: ref('keahlian_%s' % kode)

        # (wilayah, nama, usia, jk, punya, minat, diverifikasi)
        warga = [
            ('bantul', 'Dimas Prakoso Demo', 22, 'L', ['kerajinan'], [], True),
            ('bantul', 'Ayu Wulandari Demo', 26, 'P', ['kerajinan'], [], True),
            ('bantul', 'Fitri Handayani Demo', 24, 'P', [], ['pemasaran_daring'], True),
            ('bantul', 'Galih Saputra Demo', 31, 'L', ['bangunan'], [], False),
            ('kota', 'Intan Permata Demo', 23, 'P', ['kasir'], [], True),
            ('kota', 'Joko Susilo Demo', 28, 'L', ['mengemudi'], [], True),
            ('kota', 'Kartika Dewi Demo', 21, 'P', [], ['tata_boga'], False),
            ('kulonprogo', 'Lukman Hakim Demo', 25, 'L', [], ['las'], True),
            ('gunungkidul', 'Maya Anggraini Demo', 27, 'P', ['olah_pangan'], [], True),
            ('gunungkidul', 'Nanang Kurniawan Demo', 33, 'L', ['tani_ternak'], [], True),
        ]
        orang = {}
        for nomor, (kunci, nama, usia, jk, punya, minat, sah) in enumerate(warga, 1):
            rec = tandai('demo_pencari_w%d' % nomor, self.env['guyub.pencari.kerja'].with_user(
                ref(WILAYAH[kunci][2])).create({
                    'name': nama, 'usia': usia, 'jenis_kelamin': jk, 'pendidikan': '3_sma',
                    'desa_id': desa(kunci).id, 'kontak': '0800-0000-04%02d' % nomor,
                    'persetujuan': True,
                    'keahlian_ids': [(6, 0, [keahlian(k).id for k in punya])],
                    'minat_ids': [(6, 0, [keahlian(k).id for k in minat])]}))
            if sah:
                rec.with_user(pengelola).action_verifikasi()
            orang[nama.split()[0]] = rec

        # (xmlid, wilayah, usaha, jenis, posisi, jumlah, keahlian)
        usaha = [
            ('bantul', 'bantul', 'Sentra Kerajinan Rekaan Sewon', 'umkm', 'Perajin', 5, 'kerajinan'),
            ('kota', 'kota', 'Toko Serba Ada Contoh', 'perusahaan', 'Kasir', 3, 'kasir'),
            ('gunungkidul', 'gunungkidul', 'Olahan Singkong Fiktif', 'umkm', 'Tenaga Produksi', 4,
             'olah_pangan'),
            ('kulonprogo', 'kulonprogo', 'Bengkel Konstruksi Ilustrasi', 'umkm', 'Tenaga Las', 2,
             'las'),
        ]
        butuh = {}
        for xid, kunci, nama, jenis, posisi, jumlah, kode in usaha:
            akun = ref(WILAYAH[kunci][2])
            tempat = tandai('demo_usaha_w_%s' % xid, self.env['guyub.usaha'].with_user(akun).create(
                {'name': nama, 'jenis': jenis, 'desa_id': desa(kunci).id}))
            butuh[xid] = tandai('demo_butuh_w_%s' % xid, self.env['guyub.kebutuhan.kerja']
                                .with_user(akun).create({
                                    'usaha_id': tempat.id, 'posisi': posisi, 'jumlah': jumlah,
                                    'keahlian_ids': [(6, 0, keahlian(kode).ids)]}))

        for kunci, nama in (('bantul', 'Dimas'), ('bantul', 'Ayu'), ('kota', 'Intan'),
                            ('gunungkidul', 'Maya')):
            rec = butuh[kunci].with_user(pengelola)
            rec.action_usulkan(orang[nama].ids)
            rec.sudo().penyaluran_ids.filtered(
                lambda p: p.pencari_id == orang[nama]).with_user(pengelola).action_terima()

        lembaga = tandai('demo_lembaga_bantul', self.env['guyub.lembaga.pelatihan']
                         .with_user(pengelola).create({
                             'name': 'Lembaga Pelatihan Rekaan Bantul', 'jenis': 'lpk',
                             'desa_id': desa('bantul').id}))
        kelas = tandai('demo_kelas_pemasaran', self.env['guyub.kelas.pelatihan']
                       .with_user(pengelola).create({
                           'name': 'Pelatihan Pemasaran Daring (Rekaan)', 'lembaga_id': lembaga.id,
                           'keahlian_id': keahlian('pemasaran_daring').id,
                           'tanggal_mulai': hari(-5), 'tanggal_selesai': hari(9), 'kuota': 10}))
        kelas.with_user(pengelola).action_daftarkan(orang['Fitri'].ids)
        kelas.with_user(pengelola).action_mulai()
