"""Tes data pendataan dan hak aksesnya (tidak bergantung pada data demo)."""
from psycopg2 import IntegrityError

from odoo import Command
from odoo.exceptions import AccessError, ValidationError
from odoo.tests import TransactionCase, new_test_user, tagged

PNG = (b'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR4nGNgYGD4DwABBAEAX+bUDwAAAABJRU5E'
       b'rkJggg==')


class KasusPendataan(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        env = cls.env

        def instansi(name, pilar, tingkat, parent=None):
            return env['guyub.instansi'].create({
                'name': name, 'pilar': pilar, 'tingkat': tingkat,
                'parent_id': parent.id if parent else False})

        cls.polda = instansi('Uji P Polda', 'POLRI', 'DIY')
        cls.polres = instansi('Uji P Polres', 'POLRI', 'KABUPATEN', cls.polda)
        cls.polsek = instansi('Uji P Polsek', 'POLRI', 'KECAMATAN', cls.polres)
        cls.polres_lain = instansi('Uji P Polres Lain', 'POLRI', 'KABUPATEN', cls.polda)
        cls.tni = instansi('Uji P Kodim', 'TNI', 'KABUPATEN')

        def user(login, groups, unit=None):
            xml_ids = ','.join(['base.group_user'] + ['jogja_guyub.%s' % g for g in groups])
            return new_test_user(env, login='uji.p.%s' % login, groups=xml_ids,
                                 guyub_instansi_id=unit.id if unit else False)

        cls.petugas = user('petugas', ['group_petugas'], cls.polsek)
        cls.petugas2 = user('petugas2', ['group_petugas'], cls.polsek)
        cls.operator = user('operator', ['group_operator'], cls.polres)
        cls.operator_lain = user('operator.lain', ['group_operator'], cls.polres_lain)
        cls.pimpinan = user('pimpinan', ['group_pimpinan'], cls.polres)
        cls.posko = user('posko', ['group_posko'])
        cls.poliran = user('poliran', ['group_poliran'], cls.polda)
        cls.admin = user('admin', ['group_admin'])
        cls.petugas_tni = user('petugas.tni', ['group_petugas'], cls.tni)
        cls.operator_tni = user('operator.tni', ['group_operator'], cls.tni)
        cls.pimpinan_tni = user('pimpinan.tni', ['group_pimpinan'], cls.tni)
        cls.pemda = instansi('Uji P Pemkab', 'PEMDA', 'KABUPATEN')
        cls.petugas_pemda = user('petugas.pemda', ['group_petugas'], cls.pemda)
        cls.operator_pemda = user('operator.pemda', ['group_operator'], cls.pemda)

        cls.desa = env['guyub.desa'].search([], limit=1)

    def sebagai(self, user, model):
        # Cache dikosongkan agar pemeriksaan akses tidak memakai nilai yang dibaca pengguna lain
        self.env.invalidate_all()
        return self.env[model].with_user(user)

    def terlihat(self, user, record):
        return bool(self.sebagai(user, record._name).search([('id', '=', record.id)]))

    def baru(self, user, model, vals):
        return self.sebagai(user, model).create(vals).sudo()

    def ubah(self, user, record, vals):
        self.env.invalidate_all()
        record.with_user(user).write(vals)

    def nilai_sambang(self, **nilai):
        return dict({'desa_id': self.desa.id, 'uraian': 'Uji sambang'}, **nilai)

    def nilai_pencari(self, **nilai):
        return dict({'name': 'Uji Warga', 'usia': 25, 'jenis_kelamin': 'L', 'desa_id': self.desa.id,
                     'pendidikan': '3_sma', 'persetujuan': True}, **nilai)

    def nilai_usaha(self, **nilai):
        return dict({'name': 'Uji Usaha', 'jenis': 'umkm', 'desa_id': self.desa.id}, **nilai)


@tagged('post_install', '-at_install', 'jogja_guyub')
class TestSambang(KasusPendataan):

    def test_pembuat_dan_instansi_diisi_server(self):
        sambang = self.baru(self.petugas, 'guyub.sambang', self.nilai_sambang(name='Palsu'))
        self.assertEqual(sambang.petugas_id, self.petugas)
        self.assertEqual(sambang.instansi_id, self.polsek)
        self.assertTrue(sambang.name.startswith('GIAT/'))
        for palsu in ({'petugas_id': self.petugas2.id}, {'instansi_id': self.polres.id}):
            with self.assertRaises(AccessError):
                self.baru(self.petugas, 'guyub.sambang', self.nilai_sambang(**palsu))
            with self.assertRaises(AccessError):
                self.ubah(self.petugas, sambang, palsu)
        lewat_context = self.sebagai(self.petugas, 'guyub.sambang').with_context(
            default_petugas_id=self.petugas2.id, default_instansi_id=self.polres.id
        ).create(self.nilai_sambang()).sudo()
        self.assertEqual(lewat_context.petugas_id, self.petugas)
        self.assertEqual(lewat_context.instansi_id, self.polsek)
        with self.assertRaises(AccessError):
            self.ubah(self.petugas, sambang, {'name': 'SBG/PALSU'})

    def test_hanya_polri_dan_tni_yang_membuat(self):
        for user, jenis in ((self.petugas, 'sambang'), (self.operator, 'sambang'),
                            (self.petugas_tni, 'komsos'), (self.operator_tni, 'komsos')):
            giat = self.baru(user, 'guyub.sambang', self.nilai_sambang())
            self.assertEqual(giat.jenis, jenis, user.login)
        for user in (self.pimpinan, self.posko, self.poliran):
            with self.assertRaises(AccessError, msg=user.login):
                self.baru(user, 'guyub.sambang', self.nilai_sambang())
        # Validasi instansi pencatat berjalan lebih dulu daripada record rule
        for user in (self.petugas_pemda, self.operator_pemda):
            with self.assertRaises(ValidationError, msg=user.login), self.cr.savepoint():
                self.baru(user, 'guyub.sambang', self.nilai_sambang())
        with self.assertRaises(ValidationError):
            self.baru(self.admin, 'guyub.sambang', self.nilai_sambang(instansi_id=self.pemda.id))

    def test_matriks_keterlihatan(self):
        peserta = {'peserta_user_ids': [Command.link(self.petugas_tni.id)],
                   'peserta_instansi_ids': [Command.link(self.tni.id)]}
        biasa = self.baru(self.petugas, 'guyub.sambang', self.nilai_sambang(**peserta))
        rahasia = self.baru(self.petugas, 'guyub.sambang',
                            self.nilai_sambang(klasifikasi='rahasia', **peserta))
        # Jalur komando pembuat, Posko, dan Administrator melihat keduanya
        for user in (self.petugas, self.operator, self.pimpinan, self.posko, self.admin):
            self.assertTrue(self.terlihat(user, biasa), user.login)
            self.assertTrue(self.terlihat(user, rahasia), user.login)
        # Instansi peserta hanya melihat yang Biasa
        for user in (self.operator_tni, self.pimpinan_tni):
            self.assertTrue(self.terlihat(user, biasa), user.login)
            self.assertFalse(self.terlihat(user, rahasia), user.login)
        for user in (self.petugas2, self.operator_lain):
            self.assertFalse(self.terlihat(user, biasa), user.login)
            self.assertFalse(self.terlihat(user, rahasia), user.login)
        # Akun peserta: hanya yang Biasa
        self.assertTrue(self.terlihat(self.petugas_tni, biasa))
        self.assertFalse(self.terlihat(self.petugas_tni, rahasia))
        with self.assertRaises(AccessError):
            self.terlihat(self.poliran, biasa)

    def test_tanpa_peserta_tni_tidak_melihat(self):
        sambang = self.baru(self.petugas, 'guyub.sambang', self.nilai_sambang())
        for user in (self.petugas_tni, self.operator_tni, self.pimpinan_tni):
            self.assertFalse(self.terlihat(user, sambang), user.login)

    def test_isi_hanya_diubah_pembuat(self):
        sambang = self.baru(self.petugas, 'guyub.sambang', self.nilai_sambang(
            peserta_instansi_ids=[Command.link(self.tni.id)],
            peserta_user_ids=[Command.link(self.petugas_tni.id)]))
        self.ubah(self.petugas, sambang, {'uraian': 'Diperbaiki'})
        for user in (self.petugas2, self.operator, self.operator_lain, self.operator_tni,
                     self.petugas_tni, self.pimpinan, self.posko):
            with self.assertRaises(AccessError, msg=user.login):
                self.ubah(user, sambang, {'uraian': 'Diubah pihak lain'})
        self.assertEqual(sambang.uraian, 'Diperbaiki')

    def test_perubahan_klasifikasi(self):
        sambang = self.baru(self.petugas, 'guyub.sambang', self.nilai_sambang(
            peserta_instansi_ids=[Command.link(self.tni.id)]))
        for user in (self.petugas, self.operator_lain, self.operator_tni, self.pimpinan):
            with self.assertRaises(AccessError, msg=user.login):
                self.ubah(user, sambang, {'klasifikasi': 'rahasia'})
        self.ubah(self.operator, sambang, {'klasifikasi': 'rahasia'})
        self.assertEqual(sambang.klasifikasi, 'rahasia')
        self.ubah(self.posko, sambang, {'klasifikasi': 'biasa'})
        self.assertEqual(sambang.klasifikasi, 'biasa')

    def test_foto_mengikuti_akses_sambang(self):
        peserta = {'peserta_user_ids': [Command.link(self.petugas_tni.id)]}
        biasa = self.baru(self.petugas, 'guyub.sambang', self.nilai_sambang(**peserta))
        rahasia = self.baru(self.petugas, 'guyub.sambang',
                            self.nilai_sambang(klasifikasi='rahasia', **peserta))
        foto = self.baru(self.petugas, 'guyub.sambang.foto', {'sambang_id': biasa.id, 'foto': PNG})
        foto_rahasia = self.baru(self.petugas, 'guyub.sambang.foto',
                                 {'sambang_id': rahasia.id, 'foto': PNG})
        self.assertTrue(self.terlihat(self.petugas_tni, foto))
        self.assertFalse(self.terlihat(self.petugas_tni, foto_rahasia))
        self.assertTrue(self.terlihat(self.operator, foto_rahasia))
        self.assertFalse(self.terlihat(self.operator_tni, foto_rahasia))
        for user in (self.petugas2, self.operator_lain):
            self.assertFalse(self.terlihat(user, foto), user.login)
        for user in (self.petugas2, self.petugas_tni, self.operator, self.posko):
            with self.assertRaises(AccessError, msg=user.login):
                self.baru(user, 'guyub.sambang.foto', {'sambang_id': biasa.id, 'foto': PNG})
        # Berkas fisiknya juga tidak boleh terbaca lewat ir.attachment
        lampiran = self.env['ir.attachment'].sudo().search(
            [('res_model', '=', 'guyub.sambang.foto'), ('res_id', '=', foto_rahasia.id),
             ('res_field', '=', 'foto')])
        self.assertTrue(lampiran)
        for user in (self.petugas2, self.petugas_tni):
            self.env.invalidate_all()
            with self.assertRaises(AccessError, msg=user.login):
                lampiran.with_user(user).read(['datas'])
        milik_lain = self.baru(self.petugas2, 'guyub.sambang', self.nilai_sambang())
        with self.assertRaises(AccessError):
            self.ubah(self.petugas, foto, {'sambang_id': milik_lain.id})


@tagged('post_install', '-at_install', 'jogja_guyub')
class TestPencariKerja(KasusPendataan):

    def setUp(self):
        super().setUp()
        self.sambang = self.baru(self.petugas, 'guyub.sambang', self.nilai_sambang(
            peserta_instansi_ids=[Command.link(self.tni.id)],
            peserta_user_ids=[Command.link(self.petugas_tni.id)]))
        self.warga = self.baru(self.petugas, 'guyub.pencari.kerja',
                               self.nilai_pencari(sambang_id=self.sambang.id))

    def test_nik_tidak_disimpan(self):
        kolom = self.env['guyub.pencari.kerja']._fields
        self.assertFalse([nama for nama in kolom if 'nik' in nama.lower().split('_')])

    def test_keterlihatan(self):
        for user in (self.petugas, self.poliran, self.admin):
            self.assertTrue(self.terlihat(user, self.warga), user.login)
        for user in (self.petugas2, self.operator, self.operator_lain, self.petugas_tni,
                     self.operator_tni):
            self.assertFalse(self.terlihat(user, self.warga), user.login)
        for user in (self.pimpinan, self.pimpinan_tni, self.posko):
            with self.assertRaises(AccessError, msg=user.login):
                self.terlihat(user, self.warga)

    def test_operator_polri_mendata_dan_hanya_melihat_miliknya(self):
        milik = self.baru(self.operator, 'guyub.pencari.kerja', self.nilai_pencari())
        self.assertEqual(self.sebagai(self.operator, 'guyub.pencari.kerja').search(
            [('id', 'in', (milik | self.warga).ids)]).ids, milik.ids)
        self.assertFalse(self.terlihat(self.petugas, milik))

    def test_selain_polri_tidak_bisa_mendata(self):
        for user in (self.petugas_tni, self.operator_tni, self.pimpinan, self.posko):
            with self.assertRaises(AccessError, msg=user.login):
                self.baru(user, 'guyub.pencari.kerja', self.nilai_pencari())

    def test_tidak_bocor_lewat_sambang(self):
        for user in (self.petugas, self.operator, self.pimpinan, self.posko, self.petugas_tni):
            sambang = self.sebagai(user, 'guyub.sambang').browse(self.sambang.id)
            self.assertEqual(sambang.jumlah_pencari_kerja, 1, user.login)
        for user in (self.operator, self.petugas_tni, self.operator_tni):
            sambang = self.sebagai(user, 'guyub.sambang').browse(self.sambang.id)
            self.assertFalse(sambang.pencari_kerja_ids, user.login)
            self.assertFalse(self.sebagai(user, 'guyub.sambang').search(
                [('pencari_kerja_ids.name', '=', 'Uji Warga')]), user.login)
        for user in (self.pimpinan, self.posko):
            sambang = self.sebagai(user, 'guyub.sambang').browse(self.sambang.id)
            with self.assertRaises(AccessError, msg=user.login):
                sambang.read(['pencari_kerja_ids'])
            with self.assertRaises(AccessError, msg=user.login):
                self.sebagai(user, 'guyub.sambang').search(
                    [('pencari_kerja_ids.name', '=', 'Uji Warga')])

    def test_persetujuan_wajib(self):
        for nilai in (False, None):
            vals = self.nilai_pencari(persetujuan=nilai)
            if nilai is None:
                del vals['persetujuan']
            with self.assertRaises(IntegrityError), self.cr.savepoint(), \
                    self.assertLogs('odoo.sql_db', 'ERROR'):
                self.baru(self.petugas, 'guyub.pencari.kerja', vals)
        with self.assertRaises(IntegrityError), self.cr.savepoint(), \
                self.assertLogs('odoo.sql_db', 'ERROR'):
            self.ubah(self.petugas, self.warga, {'persetujuan': False})
            self.env.flush_all()

    def test_status_tidak_bisa_ditulis_langsung(self):
        for user in (self.petugas, self.poliran, self.admin):
            with self.assertRaises(AccessError, msg=user.login):
                self.ubah(user, self.warga, {'state': 'terverifikasi'})
            with self.assertRaises(AccessError, msg=user.login):
                self.baru(user, 'guyub.pencari.kerja', self.nilai_pencari(state='terverifikasi'))
        lewat_context = self.sebagai(self.petugas, 'guyub.pencari.kerja').with_context(
            default_state='terverifikasi').create(self.nilai_pencari()).sudo()
        self.assertEqual(lewat_context.state, 'baru')

    def test_terkunci_sesudah_diverifikasi(self):
        self.ubah(self.petugas, self.warga, {'kontak': '0800-1'})
        self.warga.state = 'terverifikasi'
        with self.assertRaises(AccessError):
            self.ubah(self.petugas, self.warga, {'kontak': '0800-2'})
        self.assertTrue(self.terlihat(self.petugas, self.warga))
        self.ubah(self.poliran, self.warga, {'kontak': '0800-3'})

    def test_tidak_bisa_dihapus_dan_arsip_terbatas(self):
        for user in (self.petugas, self.operator, self.poliran, self.admin):
            self.env.invalidate_all()
            with self.assertRaises(AccessError, msg=user.login):
                self.warga.with_user(user).unlink()
        with self.assertRaises(AccessError):
            self.ubah(self.petugas, self.warga, {'active': False})
        self.ubah(self.poliran, self.warga, {'active': False})
        self.assertFalse(self.warga.active)

    def test_tautan_hanya_ke_sambang_sendiri(self):
        with self.assertRaises(AccessError):
            self.baru(self.petugas2, 'guyub.pencari.kerja',
                      self.nilai_pencari(sambang_id=self.sambang.id))
        with self.assertRaises(AccessError):
            self.sebagai(self.petugas2, 'guyub.pencari.kerja').with_context(
                default_sambang_id=self.sambang.id).create(self.nilai_pencari())
        milik = self.baru(self.petugas2, 'guyub.pencari.kerja', self.nilai_pencari())
        with self.assertRaises(AccessError):
            self.ubah(self.petugas2, milik, {'sambang_id': self.sambang.id})
        # Mengubah data lain pada baris yang sudah tertaut tetap boleh bagi Pengelola
        self.ubah(self.poliran, self.warga, {'sambang_id': self.sambang.id, 'kontak': '0800'})

    def test_diisi_dari_form_sambang(self):
        self.ubah(self.petugas, self.sambang,
                  {'pencari_kerja_ids': [Command.create(self.nilai_pencari(name='Uji Dari Form'))]})
        baru = self.sambang.pencari_kerja_ids.filtered(lambda r: r.name == 'Uji Dari Form')
        self.assertEqual(baru.petugas_id, self.petugas)
        self.assertEqual(baru.state, 'baru')


@tagged('post_install', '-at_install', 'jogja_guyub')
class TestUsaha(KasusPendataan):

    def setUp(self):
        super().setUp()
        self.usaha = self.baru(self.petugas, 'guyub.usaha', self.nilai_usaha())
        self.butuh = self.baru(self.petugas, 'guyub.kebutuhan.kerja', {
            'usaha_id': self.usaha.id, 'posisi': 'Uji Penjahit', 'jumlah': 3,
            'keahlian_ids': [Command.link(self.env.ref('jogja_guyub.keahlian_menjahit').id)]})

    def test_keterlihatan(self):
        for record in (self.usaha, self.butuh):
            for user in (self.petugas, self.petugas2, self.operator, self.operator_lain,
                         self.pimpinan, self.posko, self.poliran, self.admin):
                self.assertTrue(self.terlihat(user, record), user.login)
            for user in (self.petugas_tni, self.operator_tni, self.pimpinan_tni):
                self.assertFalse(self.terlihat(user, record), user.login)

    def test_hak_ubah(self):
        for record, vals in ((self.usaha, {'alamat': 'Uji'}), (self.butuh, {'jumlah': 5})):
            for user in (self.petugas, self.operator, self.poliran, self.admin):
                self.ubah(user, record, vals)
            for user in (self.petugas2, self.operator_lain, self.pimpinan, self.posko,
                         self.petugas_tni, self.operator_tni):
                with self.assertRaises(AccessError, msg=user.login):
                    self.ubah(user, record, vals)
            for user in (self.petugas, self.poliran, self.admin):
                self.env.invalidate_all()
                with self.assertRaises(AccessError, msg=user.login):
                    record.with_user(user).unlink()

    def test_petugas_lain_menambah_kebutuhan_miliknya(self):
        butuh = self.baru(self.petugas2, 'guyub.kebutuhan.kerja',
                          {'usaha_id': self.usaha.id, 'posisi': 'Uji Kasir'})
        self.assertEqual(butuh.petugas_id, self.petugas2)
        self.assertEqual(butuh.desa_id, self.desa)

    def test_selain_polri_tidak_bisa_mendata(self):
        for user in (self.petugas_tni, self.operator_tni, self.pimpinan, self.posko):
            with self.assertRaises(AccessError, msg=user.login):
                self.baru(user, 'guyub.usaha', self.nilai_usaha())

    def test_nilai_tidak_sah_ditolak(self):
        for vals in ({'jumlah': 0}, {'usia_min': 30, 'usia_max': 20}):
            with self.assertRaises(IntegrityError), self.cr.savepoint(), \
                    self.assertLogs('odoo.sql_db', 'ERROR'):
                self.butuh.write(vals)
                self.env.flush_all()
        with self.assertRaises(ValidationError):
            self.usaha.latitude = 120

    def test_keahlian_dikelola_pengelola(self):
        self.baru(self.poliran, 'guyub.keahlian', {'name': 'Uji Keahlian'})
        for user in (self.petugas, self.operator, self.posko):
            with self.assertRaises(AccessError, msg=user.login):
                self.baru(user, 'guyub.keahlian', {'name': 'Uji Keahlian %s' % user.login})


@tagged('post_install', '-at_install', 'jogja_guyub')
class TestPeranDanCakupan(KasusPendataan):

    def grup(self, nama):
        return self.env.ref('jogja_guyub.%s' % nama)

    def test_satu_peran_utama(self):
        with self.assertRaises(ValidationError), self.cr.savepoint():
            self.petugas.write({'group_ids': [Command.link(self.grup('group_pimpinan').id)]})
        with self.assertRaises(ValidationError), self.cr.savepoint():
            self.grup('group_posko').write({'user_ids': [Command.link(self.petugas.id)]})

    def test_peran_wajib_instansi(self):
        for user in (self.petugas, self.operator, self.pimpinan):
            with self.assertRaises(ValidationError, msg=user.login), self.cr.savepoint():
                user.guyub_instansi_id = False

    def test_pengelola_poliran_hanya_polri(self):
        with self.assertRaises(ValidationError), self.cr.savepoint():
            self.operator_tni.write({'group_ids': [Command.link(self.grup('group_poliran').id)]})
        with self.assertRaises(ValidationError), self.cr.savepoint():
            self.poliran.guyub_instansi_id = self.tni
        unit = self.env['guyub.instansi'].create(
            {'name': 'Uji P Ganti', 'pilar': 'POLRI', 'tingkat': 'DIY'})
        self.poliran.guyub_instansi_id = unit
        with self.assertRaises(ValidationError), self.cr.savepoint():
            unit.pilar = 'PEMDA'

    def test_pindah_instansi_langsung_mencabut_akses(self):
        warga = self.baru(self.petugas, 'guyub.pencari.kerja', self.nilai_pencari())
        usaha = self.baru(self.petugas2, 'guyub.usaha', self.nilai_usaha())
        # Dibaca dulu agar rule tersimpan di cache
        self.assertTrue(self.terlihat(self.petugas, warga))
        self.assertTrue(self.terlihat(self.petugas, usaha))
        self.petugas.guyub_instansi_id = self.tni
        self.assertFalse(self.terlihat(self.petugas, warga))
        self.assertFalse(self.terlihat(self.petugas, usaha))

    def test_perubahan_susunan_instansi_langsung_berlaku(self):
        lama = self.baru(self.petugas, 'guyub.sambang', self.nilai_sambang())
        self.assertTrue(self.terlihat(self.operator, lama))
        unit = self.env['guyub.instansi'].create(
            {'name': 'Uji P Polsek Baru', 'pilar': 'POLRI', 'tingkat': 'KECAMATAN',
             'parent_id': self.polres.id})
        self.petugas2.guyub_instansi_id = unit
        baru = self.baru(self.petugas2, 'guyub.sambang', self.nilai_sambang())
        self.assertTrue(self.terlihat(self.operator, baru))
        unit.parent_id = self.polres_lain
        self.assertFalse(self.terlihat(self.operator, baru))
        self.assertTrue(self.terlihat(self.operator_lain, baru))

    def test_akun_tanpa_instansi_tidak_melihat_apa_pun(self):
        sambang = self.baru(self.petugas, 'guyub.sambang', self.nilai_sambang(
            peserta_user_ids=[Command.link(self.petugas2.id)]))
        usaha = self.baru(self.petugas, 'guyub.usaha', self.nilai_usaha())
        # Validasi sengaja dilewati untuk memastikan rule tetap aman dengan data seperti ini
        akun = self.petugas | self.petugas2 | self.operator | self.pimpinan
        self.env.flush_all()
        self.cr.execute('UPDATE res_users SET guyub_instansi_id = NULL WHERE id IN %s',
                        [tuple(akun.ids)])
        self.env.invalidate_all()
        self.env.registry.clear_cache()
        for user in akun:
            self.assertFalse(self.terlihat(user, sambang), user.login)
            self.assertFalse(self.terlihat(user, usaha), user.login)
