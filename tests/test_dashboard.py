"""Tes perhitungan dashboard (tidak bergantung pada data demo).

Angka dibandingkan sebagai selisih sebelum dan sesudah data uji dibuat, di wilayah yang
jauh dari area demo, sehingga data lain di database tidak memengaruhi hasil.
"""
import json
from datetime import timedelta

from odoo import Command, fields
from odoo.exceptions import AccessError, UserError
from odoo.service.model import get_public_method
from odoo.tests import new_test_user, tagged

from .test_alur import BUKTI, KasusAlur

KUNCI_POLIRAN = ('pencari', 'pencari_baru', 'pencari_terverifikasi', 'peserta', 'lulus',
                 'terserap', 'kebutuhan')


class KasusDashboard(KasusAlur):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        Desa = cls.env['guyub.desa']
        cls.sini = Desa.search([], order='code desc', limit=1)
        cls.tetangga = Desa.search([('kecamatan_id', '=', cls.sini.kecamatan_id.id),
                                    ('id', '!=', cls.sini.id)], limit=1)

    def ambil(self, user=None, **saring):
        saring.setdefault('tingkat', 'desa')
        if saring['tingkat'] == 'desa':
            saring.setdefault('wilayah_id', self.sini.id)
        return self.sebagai(user or self.posko, 'guyub.dashboard').ambil(saring)

    def selisih(self, buat, kunci, **saring):
        sebelum = self.ambil(**saring)['angka']
        buat()
        self.env.flush_all()
        sesudah = self.ambil(**saring)['angka']
        return tuple(sesudah[k] - sebelum[k] for k in kunci)

    def giat(self, pembuat, peserta=(), desa=None, **nilai):
        return self.baru(pembuat, 'guyub.sambang', self.nilai_sambang(
            desa_id=(desa or self.sini).id,
            peserta_instansi_ids=[Command.set([i.id for i in peserta])], **nilai))

    def lapor(self, pembuat=None, desa=None, **nilai):
        return self.masalah(pembuat or self.babinsa, desa_id=(desa or self.sini).id, **nilai)

    def proses(self, masalah, sampai, tenggat='2030-01-01'):
        langkah = [
            ('terverifikasi', self.posko, 'action_verifikasi', {}),
            ('didisposisi', self.posko, 'action_disposisi',
             {'instansi_id': self.dinas.id, 'tenggat': tenggat}),
            ('ditangani', self.operator_dinas, 'action_mulai_tangani', {}),
            ('evaluasi', self.operator_dinas, 'action_lapor_hasil',
             {'hasil': 'Uji', 'foto': BUKTI}),
            ('selesai', self.posko, 'action_selesaikan', {}),
        ]
        for status, user, metode, isian in langkah:
            self.jalankan(user, masalah, metode, **isian)
            if status == sampai:
                break
        self.assertEqual(masalah.state, sampai)
        return masalah


@tagged('post_install', '-at_install', 'jogja_guyub')
class TestAksesDashboard(KasusDashboard):

    def test_hanya_pengguna_guyub(self):
        tanpa = new_test_user(self.env, login='uji.d.tanpa', groups='base.group_user')
        portal = new_test_user(self.env, login='uji.d.portal', groups='base.group_portal')
        publik = self.env.ref('base.public_user')
        for user in (tanpa, portal, publik):
            Model = self.sebagai(user, 'guyub.dashboard')
            for metode in ('pilihan', 'ambil', 'geometri', 'titik'):
                with self.assertRaises(AccessError, msg='%s %s' % (user.login, metode)) as tolak:
                    getattr(Model, metode)()
                # Harus ditolak pemeriksaan dashboard sendiri, bukan kebetulan oleh ACL wilayah
                self.assertIn('hanya untuk pengguna Guyub', str(tolak.exception),
                              '%s %s' % (user.login, metode))
        for user in (self.petugas, self.operator, self.pimpinan, self.posko, self.poliran,
                     self.admin, self.babinsa, self.operator_dinas, self.pimpinan_dinas):
            self.assertIn('angka', self.ambil(user), user.login)

    def test_poliran_tidak_dikirim_ke_tni_dan_pemda(self):
        for user in (self.petugas, self.operator, self.pimpinan, self.posko, self.poliran,
                     self.admin):
            hasil = self.ambil(user)
            self.assertTrue(set(KUNCI_POLIRAN) <= set(hasil['angka']), user.login)
            self.assertTrue({'pencari', 'kebutuhan'} <= set(hasil['peta']), user.login)
            self.assertTrue(self.sebagai(user, 'guyub.dashboard').pilihan()['boleh_poliran'])
        for user in (self.babinsa, self.operator_tni, self.pimpinan_tni, self.operator_dinas,
                     self.staf_dinas, self.pimpinan_dinas):
            hasil = self.ambil(user)
            self.assertFalse(set(KUNCI_POLIRAN) & set(hasil['angka']), user.login)
            self.assertFalse({'pencari', 'kebutuhan'} & set(hasil['peta']), user.login)
            pilihan = self.sebagai(user, 'guyub.dashboard').pilihan()
            self.assertNotIn('pencari', dict(pilihan['lapisan']), user.login)

    def test_angka_sama_lintas_jalur(self):
        self.giat(self.petugas)
        self.lapor()
        acuan = self.ambil(self.posko)
        for user in (self.petugas2, self.operator_lain, self.pimpinan, self.babinsa,
                     self.operator_dinas):
            hasil = self.ambil(user)
            for kunci in ('giat', 'sambang', 'masalah', 'selesai'):
                self.assertEqual(hasil['angka'][kunci], acuan['angka'][kunci],
                                 '%s %s' % (user.login, kunci))
            self.assertEqual(hasil['peta']['masalah'], acuan['peta']['masalah'], user.login)

    def test_tidak_membawa_data_pribadi_atau_isi_laporan(self):
        self.baru(self.petugas, 'guyub.pencari.kerja', self.nilai_pencari(
            name='Uji Nama Rahasia Warga', kontak='0899-7777-6666', desa_id=self.sini.id))
        self.lapor(judul='Uji Judul Tertutup', uraian='Uji uraian tertutup')
        self.giat(self.petugas, uraian='Uji uraian giat tertutup')
        for user in (self.posko, self.pimpinan, self.babinsa, self.petugas2):
            teks = json.dumps(self.ambil(user), default=str)
            for bocor in ('Uji Nama Rahasia Warga', '7777', 'Uji Judul Tertutup', 'tertutup'):
                self.assertNotIn(bocor, teks, '%s %s' % (user.login, bocor))

    def test_daftar_lewat_tenggat_mengikuti_hak_lihat(self):
        masalah = self.lapor(judul='Uji Terlambat')
        self.proses(masalah, 'didisposisi', tenggat=fields.Date.today() - timedelta(days=4))

        def daftar(user):
            return [b for b in self.ambil(user)['lewat_tenggat']['baris'] if b['id'] == masalah.id]

        for user in (self.babinsa, self.operator_koramil, self.operator_dinas,
                     self.pimpinan_dinas, self.posko, self.admin):
            self.assertEqual(len(daftar(user)), 1, user.login)
        satu = daftar(self.posko)[0]
        self.assertEqual((satu['judul'], satu['instansi']), ('Uji Terlambat', self.dinas.name))
        self.assertGreaterEqual(satu['hari'], 3)
        for user in (self.petugas2, self.operator_lain, self.pimpinan, self.staf_seksi,
                     self.poliran):
            self.assertFalse(daftar(user), user.login)

    def test_filter_dari_klien_diperiksa(self):
        Model = self.sebagai(self.petugas, 'guyub.dashboard')
        salah = (
            {'domain': [('id', '>', 0)]}, {'periode': 'kemarin'}, {'tingkat': 'rt'},
            {'pilar': 'LAIN'}, {'tingkat': 'desa'}, {'tingkat': 'desa', 'wilayah_id': 999999999},
            {'tingkat': 'desa', 'wilayah_id': '1'}, {'tingkat': 'desa', 'wilayah_id': [1]},
            {'tingkat': 'desa', 'wilayah_id': True}, {'kategori_id': [('id', '>', 0)]},
            {'kategori_id': 999999999},
        )
        for saring in salah:
            with self.assertRaises(UserError, msg=str(saring)):
                Model.ambil(saring)
        for nama in ('_guyub_masalah', '_guyub_poliran', '_guyub_filter'):
            with self.assertRaises(AccessError, msg=nama):
                get_public_method(self.env['guyub.dashboard'], nama)

    def test_geometri_per_tingkat(self):
        Model = self.sebagai(self.babinsa, 'guyub.dashboard')
        diy = Model.geometri()
        self.assertEqual((diy['tingkat_anak'], len(diy['wilayah'])), ('kabupaten', 5))
        for satu in diy['wilayah']:
            self.assertIn('type', json.loads(satu['geometry']))
        kabupaten = Model.geometri('kabupaten', self.sini.kabupaten_id.id)
        self.assertEqual((kabupaten['tingkat_anak'], len(kabupaten['wilayah'])),
                         ('kecamatan', len(self.sini.kabupaten_id.kecamatan_ids)))
        kecamatan = Model.geometri('kecamatan', self.sini.kecamatan_id.id)
        self.assertEqual(kecamatan['tingkat_anak'], 'desa')
        desa = Model.geometri('desa', self.sini.id)
        self.assertEqual([w['id'] for w in desa['wilayah']], [self.sini.id])


@tagged('post_install', '-at_install', 'jogja_guyub')
class TestIndikator(KasusDashboard):

    def test_giat_dan_kolaborasi(self):
        def buat():
            self.giat(self.petugas)                                  # satu pilar
            self.giat(self.petugas, [self.polres])                   # tetap satu pilar
            self.giat(self.petugas, [self.tni])                      # dua pilar
            self.giat(self.petugas, [self.tni, self.pemda])          # tiga pilar
            self.giat(self.babinsa, peserta_user_ids=[Command.link(self.petugas.id)])  # lewat akun
        self.assertEqual(
            self.selisih(buat, ('giat', 'sambang', 'kolaborasi', 'kolaborasi_lengkap')),
            (5, 4, 3, 1))

    def test_masalah_selesai_dan_belum(self):
        def buat():
            self.lapor()
            self.proses(self.lapor(), 'didisposisi')
            self.proses(self.lapor(), 'selesai')
            ditolak = self.lapor()
            self.jalankan(self.posko, ditolak, 'action_tolak', 'Uji')
            arsip = self.lapor()
            arsip.active = False
        self.assertEqual(self.selisih(buat, ('masalah', 'selesai', 'belum')), (3, 1, 2))

    def test_capaian_dan_tepat_tenggat(self):
        sebelum = self.ambil()['capaian_total']
        self.lapor()                                                  # baru: tidak dinilai
        self.proses(self.lapor(), 'ditangani')
        self.proses(self.lapor(), 'selesai')                          # tepat
        self.proses(self.lapor(), 'selesai', tenggat='2000-01-01')    # terlambat
        sesudah = self.ambil()['capaian_total']
        self.assertEqual(tuple(sesudah[k] - sebelum[k]
                               for k in ('terverifikasi', 'selesai', 'tepat')), (3, 2, 1))
        if not sebelum['terverifikasi']:
            self.assertEqual((sesudah['persen_selesai'], sesudah['persen_tepat']), (66.7, 50.0))

    def test_tepat_tenggat_memakai_waktu_laporan_terakhir(self):
        masalah = self.proses(self.lapor(), 'selesai', tenggat=fields.Date.today())
        Dashboard = self.env['guyub.dashboard']
        self.assertTrue(Dashboard._guyub_tepat_tenggat(masalah))
        masalah.penugasan_ids.tenggat = '2000-01-01'
        self.assertFalse(Dashboard._guyub_tepat_tenggat(masalah))

    def test_belum_ada_yang_dinilai(self):
        kosong = self.env['guyub.desa'].search([], order='code desc', offset=3, limit=1)
        if self.env['guyub.masalah'].search_count([('desa_id', '=', kosong.id)]):
            self.skipTest('Wilayah uji sudah berisi data.')
        total = self.ambil(wilayah_id=kosong.id)['capaian_total']
        self.assertEqual((total['persen_selesai'], total['persen_tepat']), (None, None))

    def test_lapisan_kamtibmas_dan_sosial_ekonomi(self):
        ref = lambda nama: self.env.ref('jogja_guyub.kategori_%s' % nama).id

        def lapisan(**saring):
            peta = self.ambil(**saring)['peta']
            return tuple(peta[k][self.sini.id] for k in ('masalah', 'kamtibmas', 'sosek'))

        sebelum = lapisan()
        self.lapor(kategori_id=ref('kamtibmas'))                      # belum diverifikasi
        for nama in ('kamtibmas', 'sosial', 'ekonomi', 'lainnya'):
            self.proses(self.lapor(kategori_id=ref(nama)), 'terverifikasi')
        self.assertEqual(tuple(b - a for a, b in zip(sebelum, lapisan())), (5, 1, 2))
        # Filter kategori memengaruhi lapisan umum, bukan dua lapisan bertema
        disaring = self.ambil(kategori_id=ref('kamtibmas'))
        self.assertEqual(disaring['angka']['masalah'], disaring['peta']['masalah'][self.sini.id])
        self.assertEqual(disaring['peta']['sosek'][self.sini.id], lapisan()[2])

    def test_angka_poliran(self):
        jahit = self.env.ref('jogja_guyub.keahlian_menjahit')

        def buat():
            warga = []
            for nama in ('Uji A', 'Uji B', 'Uji C'):
                warga.append(self.baru(self.petugas, 'guyub.pencari.kerja', self.nilai_pencari(
                    name=nama, desa_id=self.sini.id, keahlian_ids=[Command.set(jahit.ids)])))
            warga[0].state = warga[1].state = 'terverifikasi'
            lembaga = self.env['guyub.lembaga.pelatihan'].create({'name': 'Uji D BLK'})
            for nama in ('Uji K1', 'Uji K2'):
                kelas = self.baru(self.poliran, 'guyub.kelas.pelatihan', {
                    'name': nama, 'lembaga_id': lembaga.id, 'keahlian_id': jahit.id,
                    'tanggal_mulai': '2030-01-01', 'tanggal_selesai': '2030-01-02'})
                self.jalankan(self.poliran, kelas, 'action_daftarkan', warga[0].ids)
            # Lulus di satu kelas tetap dihitung satu orang
            self.jalankan(self.poliran, kelas, 'action_mulai')
            self.jalankan(self.poliran, kelas.peserta_ids, 'action_lulus')
            usaha = self.baru(self.petugas, 'guyub.usaha',
                              self.nilai_usaha(desa_id=self.sini.id))
            butuh = self.baru(self.petugas, 'guyub.kebutuhan.kerja', {
                'usaha_id': usaha.id, 'posisi': 'Uji', 'jumlah': 4,
                'keahlian_ids': [Command.set(jahit.ids)]})
            self.jalankan(self.poliran, butuh, 'action_usulkan', warga[1].ids)
            self.jalankan(self.poliran, butuh.penyaluran_ids, 'action_terima')

        self.assertEqual(self.selisih(buat, KUNCI_POLIRAN), (3, 1, 2, 1, 1, 1, 3))

    def test_periode(self):
        lama = fields.Date.today() - timedelta(days=800)

        def buat():
            self.giat(self.petugas, tanggal=lama)
            self.giat(self.petugas)
            masalah = self.lapor()
            self.env.flush_all()
            self.cr.execute('UPDATE guyub_masalah SET create_date = %s WHERE id = %s',
                            [lama, masalah.id])
            self.env.invalidate_all()
            self.lapor()

        sebelum = {p: self.ambil(periode=p)['angka'] for p in ('semua', 'bulan_ini', '12_bulan')}
        buat()
        for periode, harapan in (('semua', (2, 2)), ('bulan_ini', (1, 1)), ('12_bulan', (1, 1))):
            sesudah = self.ambil(periode=periode)['angka']
            self.assertEqual(tuple(sesudah[k] - sebelum[periode][k]
                                   for k in ('giat', 'masalah')), harapan, periode)

    def test_batas_bulan_memakai_wib(self):
        # 31 Jan 18.00 UTC sudah 1 Feb di Yogyakarta
        from ..models.dashboard import awal_hari_utc, hari_wib
        waktu = fields.Datetime.to_datetime('2026-01-31 18:00:00')
        self.assertEqual(str(hari_wib(waktu)), '2026-02-01')
        self.assertEqual(str(awal_hari_utc(fields.Date.to_date('2026-02-01'))),
                         '2026-01-31 17:00:00')

    def test_angka_kamtibmas_dan_terverifikasi(self):
        kamtibmas = self.env.ref('jogja_guyub.kategori_kamtibmas').id
        sebelum = self.ambil()['angka']

        def buat():
            self.lapor(kategori_id=kamtibmas)                         # belum diverifikasi
            self.proses(self.lapor(kategori_id=kamtibmas), 'terverifikasi')
            self.proses(self.lapor(kategori_id=kamtibmas), 'selesai')
            self.proses(self.lapor(), 'terverifikasi')

        self.assertEqual(self.selisih(buat, ('kamtibmas', 'kamtibmas_selesai', 'terverifikasi',
                                             'masalah')), (2, 1, 3, 4))
        sesudah = self.ambil()
        # Angka kartu sama dengan jumlah warna lapisan peta Kamtibmas
        self.assertEqual(sesudah['angka']['kamtibmas'], sum(sesudah['peta']['kamtibmas'].values()))
        if not sebelum['masalah']:
            self.assertEqual(sesudah['angka']['persen_terverifikasi'], 75.0)

    def test_filter_pilar(self):
        def buat():
            self.giat(self.petugas)
            self.giat(self.babinsa)
            self.lapor(self.babinsa)
            self.lapor(self.petugas)
            self.lapor(self.petugas)

        for pilar, harapan in (('POLRI', (1, 2)), ('TNI', (1, 1)), ('PEMDA', (0, 0))):
            with self.cr.savepoint(flush=True) as titik:
                self.assertEqual(self.selisih(buat, ('giat', 'masalah'), pilar=pilar), harapan,
                                 pilar)
                titik.rollback()
            self.env.invalidate_all()

    def test_tingkat_wilayah_dan_jumlah_per_anak(self):
        kecamatan = self.sini.kecamatan_id
        saring = {'tingkat': 'kecamatan', 'wilayah_id': kecamatan.id}
        sebelum = self.ambil(**saring)['peta']['masalah']
        self.lapor()
        self.lapor(desa=self.tetangga)
        self.lapor(desa=self.tetangga)
        sesudah = self.ambil(**saring)
        peta = sesudah['peta']['masalah']
        self.assertEqual((peta[self.sini.id] - sebelum[self.sini.id],
                          peta[self.tetangga.id] - sebelum[self.tetangga.id]), (1, 2))
        # Di setiap tingkat, jumlah warna peta sama dengan angka kartunya
        for isian in ({'tingkat': 'diy'},
                      {'tingkat': 'kabupaten', 'wilayah_id': self.sini.kabupaten_id.id}, saring):
            hasil = self.ambil(**isian)
            self.assertEqual(set(hasil['peta']['masalah']), {a['id'] for a in hasil['anak']})
            for lapisan, kunci in (('masalah', 'masalah'), ('giat', 'giat'),
                                   ('pencari', 'pencari'), ('kebutuhan', 'kebutuhan')):
                self.assertEqual(sum(hasil['peta'][lapisan].values()), hasil['angka'][kunci],
                                 '%s %s' % (isian['tingkat'], lapisan))
            self.assertEqual(len(hasil['capaian']), len(hasil['anak']))

    def test_grafik_konsisten(self):
        self.lapor()
        self.giat(self.petugas)
        hasil = self.ambil()
        total = hasil['angka']['masalah']
        self.assertEqual(sum(k['jumlah'] for k in hasil['per_kategori']), total)
        self.assertEqual(sum(s['jumlah'] for s in hasil['per_status']), total)
        self.assertNotIn('ditolak', [s['kunci'] for s in hasil['per_status']])
        self.assertEqual([len(hasil['tren'][k]) for k in ('bulan', 'giat', 'masalah')],
                         [12, 12, 12])
        self.assertGreaterEqual(hasil['tren']['masalah'][-1], 1)


@tagged('post_install', '-at_install', 'jogja_guyub')
class TestKinerja(KasusDashboard):

    def kinerja(self, user, **saring):
        return self.ambil(user, **saring)['kinerja']

    def satuan(self, user, **saring):
        return {b['id']: b for b in self.kinerja(user, **saring)['satuan']}

    def test_hanya_pimpinan_operator_posko_admin(self):
        for user in (self.petugas, self.petugas2, self.babinsa, self.staf_dinas,
                     self.petugas_pemda):
            self.assertIs(self.kinerja(user), False, user.login)
        for user in (self.pimpinan, self.operator, self.posko, self.admin, self.pimpinan_tni,
                     self.operator_dinas, self.pimpinan_dinas):
            self.assertIsInstance(self.kinerja(user), dict, user.login)

    def test_satuan_dibatasi_cakupan(self):
        milik = {self.polres.id, self.polsek.id}
        for user in (self.pimpinan, self.operator):
            self.assertEqual(set(self.satuan(user)), milik, user.login)
        self.assertEqual(set(self.satuan(self.operator_lain)), {self.polres_lain.id})
        self.assertEqual(set(self.satuan(self.pimpinan_tni)),
                         {self.tni.id, self.koramil.id, self.koramil_lain.id})
        # Satuan tingkat DIY tidak diperingkat; Pemda tidak mencatat giat
        semua = self.satuan(self.posko)
        self.assertTrue(milik | {self.polres_lain.id, self.tni.id, self.koramil.id} <= set(semua))
        self.assertFalse({self.polda.id, self.pemda.id, self.dinas.id} & set(semua))
        self.assertEqual(self.satuan(self.pimpinan_dinas), {})
        self.assertEqual(set(self.satuan(self.posko, pilar='TNI')) & milik, set())

    def test_angka_satuan_memuat_bawahan(self):
        self.giat(self.petugas)
        self.giat(self.petugas, [self.tni])
        self.giat(self.operator)
        self.proses(self.lapor(self.petugas), 'selesai')
        self.proses(self.lapor(self.petugas), 'didisposisi',
                    tenggat=fields.Date.today() - timedelta(days=5))
        self.lapor(self.operator)
        ditolak = self.lapor(self.petugas)
        self.jalankan(self.posko, ditolak, 'action_tolak', 'Uji')
        baris = self.satuan(self.pimpinan)
        kunci = ('giat', 'kolaborasi', 'laporan', 'selesai', 'lewat')
        self.assertEqual(tuple(baris[self.polsek.id][k] for k in kunci), (2, 1, 2, 1, 1))
        self.assertEqual(tuple(baris[self.polres.id][k] for k in kunci), (3, 1, 3, 1, 1))
        self.assertEqual(baris[self.polsek.id]['persen_selesai'], 50.0)
        self.assertEqual((baris[self.polres.id]['jenjang'], baris[self.polsek.id]['jenjang']),
                         (0, 1))
        urutan = [b['id'] for b in self.kinerja(self.pimpinan)['satuan']]
        self.assertEqual(urutan, [self.polres.id, self.polsek.id])

    def test_penanggung_jawab_mengikuti_cakupan(self):
        self.proses(self.lapor(self.petugas), 'selesai')
        self.proses(self.lapor(self.petugas), 'ditangani',
                    tenggat=fields.Date.today() - timedelta(days=5))

        def dinas(user):
            return [b for b in self.kinerja(user)['penanggung_jawab'] if b['id'] == self.dinas.id]

        # Pencatat, atasan pencatat, instansi penanggung jawab, dan Posko melihatnya
        for user in (self.pimpinan, self.operator_dinas, self.pimpinan_dinas, self.posko):
            self.assertEqual(len(dinas(user)), 1, user.login)
        satu = dinas(self.pimpinan)[0]
        self.assertEqual(tuple(satu[k] for k in ('ditugasi', 'selesai', 'belum', 'lewat')),
                         (2, 1, 1, 1))
        for user in (self.operator_lain, self.pimpinan_tni):
            self.assertFalse(dinas(user), user.login)


@tagged('post_install', '-at_install', 'jogja_guyub')
class TestTitikPeta(KasusDashboard):

    def titik(self, user, **saring):
        saring.setdefault('tingkat', 'desa')
        saring.setdefault('wilayah_id', self.sini.id)
        return self.sebagai(user, 'guyub.dashboard').titik(saring)

    def ids(self, user, jenis, **saring):
        return {t['id'] for t in self.titik(user, **saring)[jenis]['baris']}

    def test_titik_mengikuti_hak_lihat(self):
        lokasi = {'latitude': -7.9, 'longitude': 110.5}
        masalah = self.lapor(self.petugas, judul='Uji Judul Titik', uraian='Uji uraian titik',
                             **lokasi)
        giat = self.giat(self.petugas, uraian='Uji uraian giat titik', **lokasi)
        tanpa = self.lapor(self.petugas)
        for jenis, rec in (('masalah', masalah), ('giat', giat)):
            for user in (self.petugas, self.petugas2, self.operator, self.operator_lain,
                         self.pimpinan, self.pimpinan_tni, self.babinsa, self.operator_dinas,
                         self.posko, self.admin):
                # Persis sama dengan yang bisa dibuka pengguna itu sendiri
                self.assertEqual(rec.id in self.ids(user, jenis), self.terlihat(user, rec),
                                 '%s %s' % (jenis, user.login))
            self.assertIn(rec.id, self.ids(self.posko, jenis))
        self.assertNotIn(masalah.id, self.ids(self.operator_lain, 'masalah'))
        self.assertNotIn(tanpa.id, self.ids(self.posko, 'masalah'))
        teks = json.dumps(self.titik(self.posko))
        for bocor in ('Uji Judul Titik', 'uraian titik', 'uraian giat titik'):
            self.assertNotIn(bocor, teks)

    def test_titik_mengikuti_filter(self):
        lokasi = {'latitude': -7.9, 'longitude': 110.5}
        polisi = self.lapor(self.petugas, **lokasi)
        tentara = self.lapor(self.babinsa, **lokasi)
        ditolak = self.lapor(self.petugas, **lokasi)
        self.jalankan(self.posko, ditolak, 'action_tolak', 'Uji')
        hasil = self.ids(self.posko, 'masalah', pilar='TNI')
        self.assertIn(tentara.id, hasil)
        self.assertNotIn(polisi.id, hasil)
        self.assertNotIn(ditolak.id, self.ids(self.posko, 'masalah'))
        self.assertNotIn(polisi.id, self.ids(self.posko, 'masalah', wilayah_id=self.tetangga.id))
        lain = self.env.ref('jogja_guyub.kategori_kamtibmas').id
        self.assertNotIn(polisi.id, self.ids(self.posko, 'masalah', kategori_id=lain))
        with self.assertRaises(UserError):
            self.sebagai(self.posko, 'guyub.dashboard').titik({'domain': [('id', '>', 0)]})


@tagged('post_install', '-at_install', 'jogja_guyub')
class TestLayarDashboard(KasusDashboard):

    def test_menu_pertama_untuk_semua_peran(self):
        menu = self.env.ref('jogja_guyub.menu_guyub_dashboard')
        akar = self.env.ref('jogja_guyub.menu_guyub_root')
        self.assertEqual(akar.child_id.sorted('sequence')[0], menu)
        self.assertEqual(menu.action.tag, 'guyub_dashboard')
        for user in (self.petugas, self.operator, self.pimpinan, self.posko, self.poliran,
                     self.admin, self.babinsa, self.operator_dinas, self.pimpinan_dinas):
            self.env.invalidate_all()
            data = self.env['ir.ui.menu'].with_user(user).load_menus(False)
            self.assertIn(menu.id, data, user.login)

    def test_lapisan_peta_punya_data(self):
        for user in (self.pimpinan, self.pimpinan_dinas):
            Model = self.sebagai(user, 'guyub.dashboard')
            kode = [k for k, _label in Model.pilihan()['lapisan']]
            self.assertTrue(set(kode) <= set(Model.ambil({})['peta']), user.login)
