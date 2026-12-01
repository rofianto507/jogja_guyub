"""Tes verifikasi, penanda data serupa, form, dan menu.

Form diuji dengan odoo.tests.Form, yang membaca arch asli. Tampilan di browser tidak
diperiksa di sini.
"""
from odoo.exceptions import AccessError, UserError
from odoo.tests import Form, tagged

from .test_pendataan import KasusPendataan

MODEL_PENDATAAN = ('guyub.sambang', 'guyub.pencari.kerja', 'guyub.usaha', 'guyub.kebutuhan.kerja')


@tagged('post_install', '-at_install', 'jogja_guyub')
class TestVerifikasi(KasusPendataan):

    def setUp(self):
        super().setUp()
        self.warga = self.baru(self.petugas, 'guyub.pencari.kerja', self.nilai_pencari())

    def verifikasi(self, user, record):
        self.env.invalidate_all()
        return record.with_user(user).action_verifikasi()

    def test_pengelola_dan_admin(self):
        lain = self.baru(self.petugas, 'guyub.pencari.kerja', self.nilai_pencari(name='Uji Lain'))
        for user, record in ((self.poliran, self.warga), (self.admin, lain)):
            self.verifikasi(user, record)
            self.assertEqual(record.state, 'terverifikasi', user.login)
            self.assertEqual(record.verifikator_id, user)
            self.assertTrue(record.tanggal_verifikasi)
        with self.assertRaises(UserError):
            self.verifikasi(self.poliran, self.warga)

    def test_peran_lain_ditolak(self):
        for user in (self.petugas, self.petugas2, self.operator, self.pimpinan, self.posko,
                     self.petugas_tni):
            with self.assertRaises(AccessError, msg=user.login):
                self.verifikasi(user, self.warga)
        self.assertEqual(self.warga.state, 'baru')

    def test_catatan_verifikasi_tidak_bisa_dipalsukan(self):
        for user in (self.petugas, self.poliran, self.admin):
            with self.assertRaises(AccessError, msg=user.login):
                self.ubah(user, self.warga, {'verifikator_id': user.id})
        palsu = self.sebagai(self.petugas, 'guyub.pencari.kerja').with_context(
            default_verifikator_id=self.poliran.id).create(self.nilai_pencari()).sudo()
        self.assertFalse(palsu.verifikator_id)


@tagged('post_install', '-at_install', 'jogja_guyub')
class TestDataSerupa(KasusPendataan):

    def warga(self, user, **nilai):
        return self.baru(user, 'guyub.pencari.kerja', self.nilai_pencari(**nilai))

    def ganda(self, record):
        record = self.sebagai(self.poliran, record._name).browse(record.id)
        self.assertEqual(record.mungkin_ganda, bool(record.ganda_ids))
        return record.ganda_ids.sudo()

    def test_nama_dan_kalurahan_atau_kontak(self):
        desa_lain = self.env['guyub.desa'].search([('id', '!=', self.desa.id)], limit=1)
        asal = self.warga(self.petugas, name='Uji Serupa Satu', kontak='0899-1111-2222')
        sama_nama = self.warga(self.operator, name='  uji  SERUPA satu. ')
        sama_kontak = self.warga(self.petugas2, name='Uji Nama Berbeda', desa_id=desa_lain.id,
                                 kontak='+62 899 1111 2222')
        beda_desa = self.warga(self.petugas2, name='Uji Serupa Satu', desa_id=desa_lain.id)
        pendek = self.warga(self.petugas, name='Uji Kontak Pendek A', kontak='123')
        self.warga(self.petugas, name='Uji Kontak Pendek B', kontak='123')
        self.assertEqual(self.ganda(asal), sama_nama | sama_kontak)
        self.assertEqual(self.ganda(sama_kontak), asal)
        self.assertFalse(self.ganda(beda_desa))
        self.assertFalse(self.ganda(pendek))
        semua = asal | sama_nama | sama_kontak | beda_desa | pendek
        Model = self.sebagai(self.poliran, 'guyub.pencari.kerja')
        cari = [('id', 'in', semua.ids)]
        self.assertEqual(Model.search(cari + [('mungkin_ganda', '=', True)]).sudo(),
                         asal | sama_nama | sama_kontak)
        self.assertEqual(Model.search(cari + [('mungkin_ganda', '=', False)]).sudo(),
                         beda_desa | pendek)

    def test_arsip_tidak_dihitung(self):
        pertama = self.warga(self.petugas, name='Uji Arsip')
        kedua = self.warga(self.petugas2, name='Uji Arsip')
        self.assertEqual(self.ganda(pertama), kedua)
        self.ubah(self.poliran, kedua, {'active': False})
        self.assertFalse(self.ganda(pertama))

    def test_petugas_tidak_tahu_data_milik_orang_lain(self):
        milik = self.warga(self.petugas, name='Uji Rahasia Ganda')
        self.warga(self.petugas2, name='Uji Rahasia Ganda')
        for user in (self.petugas, self.operator):
            for kolom in ('mungkin_ganda', 'ganda_ids', 'nama_kunci', 'kontak_kunci'):
                with self.assertRaises(AccessError, msg='%s %s' % (user.login, kolom)):
                    self.sebagai(user, 'guyub.pencari.kerja').browse(milik.id).read([kolom])
            with self.assertRaises(AccessError, msg=user.login):
                self.sebagai(user, 'guyub.pencari.kerja').search([('mungkin_ganda', '=', True)])


@tagged('post_install', '-at_install', 'jogja_guyub')
class TestForm(KasusPendataan):

    def form(self, user, model, view, record=None):
        self.env.invalidate_all()
        Model = self.env[model].with_user(user)
        return Form(Model.browse(record.id) if record else Model,
                    view='jogja_guyub.%s' % view)

    def test_tampilan_termuat_untuk_tiap_peran(self):
        for user in (self.petugas, self.operator, self.pimpinan, self.posko, self.poliran,
                     self.admin, self.petugas_tni, self.pimpinan_tni):
            for model in MODEL_PENDATAAN + ('guyub.keahlian',):
                Model = self.sebagai(user, model)
                if not Model.has_access('read'):
                    continue
                hasil = Model.get_views([(False, 'list'), (False, 'form'), (False, 'search')])
                self.assertEqual(set(hasil['views']), {'list', 'form', 'search'},
                                 '%s %s' % (user.login, model))

    def test_petugas_mengisi_sambang_beserta_pendataan(self):
        with self.form(self.petugas, 'guyub.sambang', 'view_guyub_sambang_form') as form:
            form.desa_id = self.desa
            form.uraian = 'Uji lewat form'
            form.peserta_instansi_ids.add(self.tni)
            with form.pencari_kerja_ids.new() as warga:
                warga.name = 'Uji Warga Form'
                warga.usia = 23
                warga.jenis_kelamin = 'P'
                warga.desa_id = self.desa
                warga.pendidikan = '3_sma'
                warga.persetujuan = True
            with form.usaha_ids.new() as usaha:
                usaha.name = 'Uji Usaha Form'
                usaha.jenis = 'umkm'
                usaha.desa_id = self.desa
        sambang = form.record.sudo()
        self.assertEqual((sambang.petugas_id, sambang.instansi_id), (self.petugas, self.polsek))
        self.assertTrue(sambang.name.startswith('GIAT/'))
        for baris in (sambang.pencari_kerja_ids, sambang.usaha_ids):
            self.assertEqual(len(baris), 1)
            self.assertEqual((baris.petugas_id, baris.instansi_id), (self.petugas, self.polsek))
        self.assertEqual(sambang.pencari_kerja_ids.state, 'baru')

        # Menyunting sambang sendiri lewat form
        with self.form(self.petugas, 'guyub.sambang', 'view_guyub_sambang_form', sambang) as form:
            self.assertEqual(form.jumlah_pencari_kerja, 1)
            form.aspirasi = 'Uji aspirasi'
        self.assertEqual(sambang.aspirasi, 'Uji aspirasi')

    def test_field_terkunci_sesuai_peran(self):
        sambang = self.baru(self.petugas, 'guyub.sambang', self.nilai_sambang())

        def bendera(user):
            rec = self.sebagai(user, 'guyub.sambang').browse(sambang.id)
            return rec.guyub_bisa_ubah, rec.guyub_bisa_klasifikasi

        self.assertEqual(bendera(self.petugas), (True, False))
        self.assertEqual(bendera(self.operator), (False, True))
        self.assertEqual(bendera(self.posko), (False, True))
        self.assertEqual(bendera(self.pimpinan), (False, False))
        self.assertEqual(bendera(self.admin), (True, True))

        form = self.form(self.operator, 'guyub.sambang', 'view_guyub_sambang_form', sambang)
        with self.assertRaises(AssertionError):
            form.uraian = 'Diubah operator'
        form.klasifikasi = 'rahasia'
        form.save()
        self.assertEqual(sambang.klasifikasi, 'rahasia')

    def test_pencari_kerja_terkunci_sesudah_verifikasi(self):
        warga = self.baru(self.petugas, 'guyub.pencari.kerja', self.nilai_pencari())

        def bisa(user):
            return self.sebagai(user, 'guyub.pencari.kerja').browse(warga.id).guyub_bisa_ubah

        self.assertTrue(bisa(self.petugas))
        self.sebagai(self.poliran, 'guyub.pencari.kerja').browse(warga.id).action_verifikasi()
        self.assertFalse(bisa(self.petugas))
        self.assertTrue(bisa(self.poliran))
        form = self.form(self.petugas, 'guyub.pencari.kerja', 'view_guyub_pencari_kerja_form', warga)
        with self.assertRaises(AssertionError):
            form.kontak = '0800'

    def test_admin_membuat_sambang_atas_nama_instansi_polri(self):
        with self.form(self.admin, 'guyub.sambang', 'view_guyub_sambang_form') as form:
            form.instansi_id = self.polsek
            form.desa_id = self.desa
            form.uraian = 'Uji admin'
        self.assertEqual(form.record.sudo().instansi_id, self.polsek)

    def test_tambah_kebutuhan_pada_usaha_orang_lain(self):
        usaha = self.baru(self.petugas, 'guyub.usaha', self.nilai_usaha())
        aksi = self.sebagai(self.petugas2, 'guyub.usaha').browse(usaha.id) \
            .action_guyub_tambah_kebutuhan()
        Model = self.env[aksi['res_model']].with_user(self.petugas2).with_context(aksi['context'])
        with Form(Model, view='jogja_guyub.view_guyub_kebutuhan_form') as form:
            self.assertEqual(form.usaha_id, usaha)
            form.posisi = 'Uji Posisi Form'
            form.jumlah = 2
        self.assertEqual(form.record.sudo().petugas_id, self.petugas2)
        self.assertEqual(usaha.kebutuhan_ids.mapped('posisi'), ['Uji Posisi Form'])

    def test_kalurahan_dicari_dan_ditampilkan_dengan_kapanewon(self):
        desa = self.env.ref('jogja_guyub.desa_34_04_07_2001')
        self.assertEqual(desa.display_name, '%s (%s)' % (desa.name, desa.kecamatan_id.name))
        hasil = self.env['guyub.desa'].name_search(desa.kecamatan_id.name, limit=100)
        self.assertIn(desa.id, [baris[0] for baris in hasil])


@tagged('post_install', '-at_install', 'jogja_guyub')
class TestMenu(KasusPendataan):

    def menu(self, user):
        self.env.invalidate_all()
        data = self.env['ir.ui.menu'].with_user(user).load_menus(False)
        ids = {kunci for kunci in data if isinstance(kunci, int)}
        nama = ('sambang', 'poliran', 'pencari_kerja', 'usaha', 'kebutuhan', 'keahlian')
        return {n for n in nama if self.env.ref('jogja_guyub.menu_guyub_%s' % n).id in ids}

    def test_menu_per_peran(self):
        usaha = {'poliran', 'usaha', 'kebutuhan'}
        harapan = {
            self.petugas: {'sambang', 'pencari_kerja'} | usaha,
            self.operator: {'sambang', 'pencari_kerja'} | usaha,
            self.pimpinan: {'sambang'} | usaha,
            self.posko: {'sambang'} | usaha,
            self.poliran: {'pencari_kerja', 'keahlian'} | usaha,
            self.admin: {'sambang', 'pencari_kerja', 'keahlian'} | usaha,
            self.petugas_tni: {'sambang'},
            self.operator_tni: {'sambang'},
            self.pimpinan_tni: {'sambang'},
        }
        for user, nama in harapan.items():
            self.assertEqual(self.menu(user), nama, user.login)

    def test_menu_langsung_berubah_saat_pindah_instansi(self):
        self.assertIn('poliran', self.menu(self.petugas))
        self.petugas.guyub_instansi_id = self.tni
        self.assertNotIn('poliran', self.menu(self.petugas))
