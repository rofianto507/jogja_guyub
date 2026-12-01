"""Tes form, dialog, kandidat, rekap, dan menu POLIRAN.

Form diuji dengan odoo.tests.Form yang membaca arch asli. Tampilan di browser tidak
diperiksa di sini.
"""
from odoo import Command
from odoo.exceptions import AccessError, UserError
from odoo.tests import Form, tagged

from .test_poliran import KasusPoliran


class KasusTampilan(KasusPoliran):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        env = cls.env
        # Keahlian baru agar angka rekap tidak tercampur data lain di database
        cls.baru_a = env['guyub.keahlian'].create({'name': 'Uji Keahlian A'})
        cls.baru_b = env['guyub.keahlian'].create({'name': 'Uji Keahlian B'})
        Desa = env['guyub.desa']
        cls.acuan = Desa.search([], order='code desc', limit=1)
        cls.sekecamatan = Desa.search([('kecamatan_id', '=', cls.acuan.kecamatan_id.id),
                                       ('id', '!=', cls.acuan.id)], limit=1)
        cls.sekabupaten = Desa.search([('kabupaten_id', '=', cls.acuan.kabupaten_id.id),
                                       ('kecamatan_id', '!=', cls.acuan.kecamatan_id.id)], limit=1)
        cls.jauh = Desa.search([('kabupaten_id', '!=', cls.acuan.kabupaten_id.id)], limit=1)

    def punya(self, nama, desa, keahlian=None, minat=None, **nilai):
        isian = {'desa_id': desa.id}
        if keahlian is not None:
            isian['keahlian_ids'] = [Command.set(keahlian.ids)]
        if minat is not None:
            isian['minat_ids'] = [Command.set(minat.ids)]
        return self.warga(nama, **dict(isian, **nilai))

    def butuh_di(self, desa, keahlian, **nilai):
        butuh = self.butuh(keahlian=keahlian, **nilai)
        butuh.usaha_id.desa_id = desa
        return butuh

    def buka(self, user, record, metode, **context):
        self.env.invalidate_all()
        aksi = getattr(record.with_user(user).with_context(**context), metode)()
        Model = self.env[aksi['res_model']].with_user(user)
        if aksi.get('res_id'):
            return Model.browse(aksi['res_id'])
        return Model.with_context(aksi['context'])


@tagged('post_install', '-at_install', 'jogja_guyub')
class TestKandidat(KasusTampilan):

    def test_urutan_dan_saringan_kandidat_kerja(self):
        keahlian = self.baru_a | self.baru_b
        butuh = self.butuh_di(self.acuan, keahlian, usia_max=30)
        urutan = [self.punya('Uji %s' % n, desa, keahlian) for n, desa in (
            ('Z Satu Desa', self.acuan), ('Y Sekapanewon', self.sekecamatan),
            ('X Sekabupaten', self.sekabupaten), ('W Jauh', self.jauh))]
        self.punya('Uji Satu Saja', self.acuan, self.baru_a)
        self.punya('Uji Tua', self.acuan, keahlian, usia=40)
        self.punya('Uji Belum Sah', self.acuan, keahlian, verifikasi=False)
        sudah = self.punya('Uji Sudah Kerja', self.acuan, keahlian)
        lain = self.butuh_di(self.acuan, keahlian)
        self.jalankan(self.poliran, self.usulkan(lain, sudah), 'action_terima')
        daftar = self.buka(self.poliran, butuh, 'action_guyub_cari_kandidat')
        self.assertEqual(daftar.baris_ids.pencari_id.ids, [w.id for w in urutan])
        self.assertEqual(daftar.baris_ids.mapped('kedekatan'),
                         ['1_desa', '2_kecamatan', '3_kabupaten', '4_lain'])

    def test_pilih_kandidat_lewat_form(self):
        butuh = self.butuh_di(self.acuan, self.baru_a)
        satu, dua = self.punya('Uji A', self.acuan, self.baru_a), \
            self.punya('Uji B', self.jauh, self.baru_a)
        daftar = self.buka(self.poliran, butuh, 'action_guyub_cari_kandidat')
        with Form(daftar, view='jogja_guyub.view_guyub_kandidat_form') as form:
            with form.baris_ids.edit(0) as baris:
                baris.pilih = True
        daftar.action_pilih()
        self.segar()
        self.assertEqual(butuh.penyaluran_ids.pencari_id, satu)
        # Yang sudah diusulkan tidak ditawarkan lagi
        daftar = self.buka(self.poliran, butuh, 'action_guyub_cari_kandidat')
        self.assertEqual(daftar.baris_ids.pencari_id.sudo(), dua)
        with self.assertRaises(UserError), self.cr.savepoint():
            daftar.action_pilih()

    def test_saran_peserta_dan_peserta_lain(self):
        self.lembaga.desa_id = self.acuan
        kelas = self.kelas(keahlian_id=self.baru_a.id)
        dekat = self.punya('Uji Dekat', self.acuan, minat=self.baru_a)
        jauh = self.punya('Uji A Jauh', self.jauh, minat=self.baru_a)
        sudah_bisa = self.punya('Uji Sudah Bisa', self.acuan, self.baru_a, minat=self.baru_a)
        tidak_minat = self.punya('Uji Tidak Minat', self.acuan, minat=self.baru_b)
        daftar = self.buka(self.poliran, kelas, 'action_guyub_cari_peserta')
        self.assertEqual(daftar.baris_ids.pencari_id.ids, [dekat.id, jauh.id])
        self.assertNotIn(sudah_bisa.id, daftar.baris_ids.pencari_id.ids)
        # Pengelola tetap boleh memilih di luar saran
        daftar.baris_ids[0].pilih = True
        daftar.lain_ids = [Command.set(tidak_minat.ids)]
        daftar.action_pilih()
        self.segar()
        self.assertEqual(kelas.peserta_ids.pencari_id, dekat | tidak_minat)
        lagi = self.buka(self.poliran, kelas, 'action_guyub_cari_peserta')
        self.assertEqual(lagi.baris_ids.pencari_id.sudo(), jauh)

    def test_pencarian_hanya_pengelola(self):
        butuh, kelas = self.butuh(), self.kelas()
        for user in (self.petugas, self.operator, self.pimpinan, self.posko, self.petugas_tni):
            for record, metode in ((butuh, 'action_guyub_cari_kandidat'),
                                   (kelas, 'action_guyub_cari_peserta')):
                self.ditolak(AccessError, user, record, metode)
            with self.assertRaises(AccessError, msg=user.login):
                self.sebagai(user, 'guyub.kandidat').create({'kebutuhan_id': butuh.id})

    def test_dialog_tidak_menjadi_jalan_pintas(self):
        kelas = self.kelas()
        with self.assertRaises(AccessError):
            self.sebagai(self.petugas, 'guyub.poliran.aksi').create(
                {'aksi': 'batal_kelas', 'kelas_id': kelas.id, 'teks': 'Uji'})
        kosong = self.sebagai(self.poliran, 'guyub.poliran.aksi').create(
            {'aksi': 'batal_salur', 'kelas_id': kelas.id, 'teks': 'Uji'})
        with self.assertRaises(UserError):
            kosong.action_jalankan()
        ganda = self.sebagai(self.poliran, 'guyub.kandidat').create(
            {'kelas_id': kelas.id, 'kebutuhan_id': self.butuh().id})
        with self.assertRaises(UserError):
            ganda.action_pilih()


@tagged('post_install', '-at_install', 'jogja_guyub')
class TestRekap(KasusTampilan):

    def rekap(self, user, tingkat='diy', wilayah=None):
        nilai = {'tingkat': tingkat}
        if wilayah:
            nilai['%s_id' % tingkat] = wilayah.id
        satu = self.sebagai(user, 'guyub.rekap.keahlian').create(nilai)
        satu.action_tampilkan()
        return satu

    def angka(self, rekap, keahlian):
        baris = rekap.baris_ids.filtered(lambda b: b.keahlian_id.id == keahlian.id)
        return (baris.dibutuhkan, baris.tersedia, baris.dilatih, baris.kekurangan) \
            if baris else None

    def test_angka_per_tingkat(self):
        a = self.baru_a
        self.butuh_di(self.acuan, a, jumlah=5)
        self.butuh_di(self.sekecamatan, a, jumlah=3)
        self.butuh_di(self.sekabupaten, a, jumlah=2)
        self.butuh_di(self.jauh, a, jumlah=10)
        tidak_dihitung = [self.butuh_di(self.acuan, a, jumlah=50, batas_waktu='2000-01-01')]
        tutup = self.butuh_di(self.acuan, a, jumlah=50)
        tutup.state = 'ditutup'
        arsip = self.butuh_di(self.acuan, a, jumlah=50)
        arsip.usaha_id.active = False
        self.assertTrue(tidak_dihitung)
        self.punya('Uji Tersedia', self.acuan, a)
        self.punya('Uji Tersedia Jauh', self.jauh, a)
        self.punya('Uji Belum Sah', self.acuan, a, verifikasi=False)
        terdaftar = self.punya('Uji Dilatih', self.acuan, minat=a)
        # Dua kelas dengan keahlian sama tetap dihitung satu orang
        for nama in ('Uji K1', 'Uji K2'):
            self.daftar(self.kelas(name=nama, keahlian_id=a.id), terdaftar)
        self.assertEqual(self.angka(self.rekap(self.poliran, 'desa', self.acuan), a), (5, 1, 1, 3))
        self.assertEqual(self.angka(self.rekap(self.poliran, 'kecamatan',
                                               self.acuan.kecamatan_id), a), (8, 1, 1, 6))
        self.assertEqual(self.angka(self.rekap(self.poliran, 'kabupaten',
                                               self.acuan.kabupaten_id), a), (10, 1, 1, 8))
        self.assertEqual(self.angka(self.rekap(self.poliran), a), (20, 2, 1, 17))

    def test_penerimaan_mengurangi_kebutuhan_dan_ketersediaan(self):
        a = self.baru_a
        sebelum = self.rekap(self.poliran, 'desa', self.acuan)
        dasar = (sebelum.jumlah_peserta, sebelum.jumlah_terserap)
        butuh = self.butuh_di(self.acuan, a, jumlah=3)
        warga = self.punya('Uji A', self.acuan, a) | self.punya('Uji B', self.acuan, a)
        belajar = self.punya('Uji C', self.acuan, minat=a)
        for nama in ('Uji K1', 'Uji K2'):
            self.daftar(self.kelas(name=nama, keahlian_id=a.id), belajar)
        self.assertEqual(self.angka(self.rekap(self.poliran, 'desa', self.acuan), a), (3, 2, 1, 0))
        usul = self.usulkan(butuh, warga)
        self.jalankan(self.poliran, usul[0], 'action_terima')
        sesudah = self.rekap(self.poliran, 'desa', self.acuan)
        self.assertEqual(self.angka(sesudah, a), (2, 1, 1, 0))
        # Orang unik: dua kelas tetap satu peserta
        self.assertEqual((sesudah.jumlah_peserta - dasar[0], sesudah.jumlah_terserap - dasar[1]),
                         (1, 1))

    def test_sama_bagi_semua_yang_berhak_dan_tanpa_data_pribadi(self):
        a = self.baru_a
        self.butuh_di(self.acuan, a, jumlah=4)
        self.punya('Uji Milik Orang Lain', self.acuan, a, pembuat=self.petugas2)
        for user in (self.petugas, self.operator, self.pimpinan, self.posko, self.poliran,
                     self.admin):
            hasil = self.rekap(user, 'desa', self.acuan)
            self.assertEqual(self.angka(hasil, a), (4, 1, 0, 3), user.login)
        for model in ('guyub.rekap.keahlian', 'guyub.rekap.keahlian.baris'):
            relasi = {f.comodel_name for f in self.env[model]._fields.values() if f.relational}
            self.assertNotIn('guyub.pencari.kerja', relasi, model)

    def test_selain_polri_dan_posko_ditolak(self):
        for user in (self.petugas_tni, self.operator_tni, self.pimpinan_tni, self.operator_pemda):
            satu = self.sebagai(user, 'guyub.rekap.keahlian').create({'tingkat': 'diy'})
            with self.assertRaises(AccessError, msg=user.login):
                satu.action_tampilkan()
        with self.assertRaises(UserError):
            self.rekap(self.poliran, 'desa')

    def test_form_rekap(self):
        self.butuh_di(self.acuan, self.baru_a, jumlah=2)
        Model = self.sebagai(self.petugas, 'guyub.rekap.keahlian')
        with Form(Model, view='jogja_guyub.view_guyub_rekap_form') as form:
            form.tingkat = 'desa'
            form.desa_id = self.acuan
        satu = form.record
        satu.action_tampilkan()
        self.assertTrue(satu.sudah_dihitung)
        self.assertEqual(self.angka(satu, self.baru_a), (2, 0, 0, 2))
        # Mengganti wilayah membuang hasil lama
        with Form(satu, view='jogja_guyub.view_guyub_rekap_form') as form:
            form.tingkat = 'diy'
        self.assertFalse(satu.sudah_dihitung)
        self.assertFalse(satu.baris_ids)


@tagged('post_install', '-at_install', 'jogja_guyub')
class TestFormDanMenuPoliran(KasusTampilan):

    def test_alur_lewat_form_dan_dialog(self):
        with Form(self.sebagai(self.poliran, 'guyub.kelas.pelatihan'),
                  view='jogja_guyub.view_guyub_kelas_form') as form:
            form.name = 'Uji Form'
            form.lembaga_id = self.lembaga
            form.keahlian_id = self.baru_a
            form.tanggal_mulai = '2030-01-01'
            form.tanggal_selesai = '2030-01-05'
            form.kuota = 4
        kelas = form.record.sudo()
        peserta = self.daftar(kelas, self.punya('Uji A', self.acuan))
        self.jalankan(self.poliran, kelas, 'action_mulai')
        Model = self.buka(self.poliran, peserta, 'action_guyub_dialog', guyub_aksi='tidak_lulus')
        with Form(Model, view='jogja_guyub.view_guyub_poliran_aksi_form') as dialog:
            dialog.teks = 'Uji belum lulus'
        dialog.record.action_jalankan()
        self.segar()
        self.assertEqual((peserta.state, peserta.alasan), ('tidak_lulus', 'Uji belum lulus'))
        # Alasan wajib pada pembatalan penyaluran
        butuh = self.butuh_di(self.acuan, self.env['guyub.keahlian'])
        usul = self.usulkan(butuh, self.punya('Uji B', self.acuan))
        Model = self.buka(self.poliran, usul, 'action_guyub_dialog', guyub_aksi='batal_salur')
        form = Form(Model, view='jogja_guyub.view_guyub_poliran_aksi_form')
        with self.assertRaises(AssertionError):
            form.save()

    def test_tutup_dan_buka_kebutuhan_lewat_tombol(self):
        butuh = self.butuh()
        self.jalankan(self.petugas, butuh, 'action_guyub_tutup')
        self.assertEqual(butuh.state, 'ditutup')
        self.jalankan(self.petugas, butuh, 'action_guyub_buka_kembali')
        self.assertEqual(butuh.state, 'dibuka')
        for user in (self.petugas2, self.pimpinan, self.posko):
            self.ditolak(AccessError, user, butuh, 'action_guyub_tutup')

    def test_tampilan_termuat_untuk_tiap_peran(self):
        model = ('guyub.lembaga.pelatihan', 'guyub.kelas.pelatihan', 'guyub.kebutuhan.kerja',
                 'guyub.pencari.kerja', 'guyub.rekap.keahlian')
        for user in (self.petugas, self.operator, self.pimpinan, self.posko, self.poliran,
                     self.admin):
            for nama in model:
                Model = self.sebagai(user, nama)
                if Model.has_access('read'):
                    Model.get_views([(False, 'form'), (False, 'list')])

    def test_menu(self):
        def menu(user):
            self.env.invalidate_all()
            data = self.env['ir.ui.menu'].with_user(user).load_menus(False)
            return {n for n in ('lembaga', 'kelas', 'rekap')
                    if self.env.ref('jogja_guyub.menu_guyub_%s' % n).id in data}

        semua = {'lembaga', 'kelas', 'rekap'}
        for user in (self.petugas, self.operator, self.pimpinan, self.posko, self.poliran,
                     self.admin):
            self.assertEqual(menu(user), semua, user.login)
        for user in (self.petugas_tni, self.operator_tni, self.operator_pemda):
            self.assertEqual(menu(user), set(), user.login)
