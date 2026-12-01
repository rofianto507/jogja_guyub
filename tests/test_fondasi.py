"""Tes fondasi: wilayah, instansi, dan hak akses (tidak bergantung pada data demo)."""
from psycopg2 import IntegrityError

from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests import TransactionCase, new_test_user, tagged

PERAN = ('group_petugas', 'group_operator', 'group_pimpinan', 'group_posko', 'group_poliran')
MODEL_MASTER = ('guyub.kabupaten', 'guyub.kecamatan', 'guyub.desa', 'guyub.instansi')


@tagged('post_install', '-at_install', 'jogja_guyub')
class TestWilayah(TransactionCase):

    def test_jumlah_wilayah(self):
        self.assertEqual(self.env['guyub.kabupaten'].search_count([]), 5)
        self.assertEqual(self.env['guyub.kecamatan'].search_count([]), 78)
        self.assertEqual(self.env['guyub.desa'].search_count([]), 438)

    def test_semua_punya_batas_wilayah(self):
        for model in ('guyub.kabupaten', 'guyub.kecamatan', 'guyub.desa'):
            self.assertFalse(self.env[model].search_count([('geometry', '=', False)]), model)

    def test_sebutan_kemantren_dan_kapanewon(self):
        kota = self.env.ref('jogja_guyub.kab_34_71')
        self.assertEqual(set(kota.kecamatan_ids.mapped('type')), {'KEMANTREN'})
        lain = self.env['guyub.kecamatan'].search([('kabupaten_id', '!=', kota.id)])
        self.assertEqual(set(lain.mapped('type')), {'KAPANEWON'})


@tagged('post_install', '-at_install', 'jogja_guyub')
class TestInstansi(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        Instansi = cls.env['guyub.instansi']
        cls.atas = Instansi.create({'name': 'Uji Polri DIY', 'pilar': 'POLRI', 'tingkat': 'DIY'})
        cls.tengah = Instansi.create({'name': 'Uji Polres', 'pilar': 'POLRI', 'tingkat': 'KABUPATEN',
                                      'parent_id': cls.atas.id})
        cls.bawah = Instansi.create({'name': 'Uji Polsek', 'pilar': 'POLRI', 'tingkat': 'KECAMATAN',
                                     'parent_id': cls.tengah.id})
        cls.tni = Instansi.create({'name': 'Uji Korem', 'pilar': 'TNI', 'tingkat': 'DIY'})

    def test_child_of_mencakup_seluruh_bawahan(self):
        cakupan = self.env['guyub.instansi'].search([('id', 'child_of', self.atas.id)])
        self.assertEqual(cakupan, self.atas | self.tengah | self.bawah)
        cakupan = self.env['guyub.instansi'].search([('id', 'child_of', self.tengah.id)])
        self.assertEqual(cakupan, self.tengah | self.bawah)

    def test_atasan_beda_pilar_ditolak(self):
        with self.assertRaises(ValidationError):
            self.bawah.parent_id = self.tni

    def test_atasan_lebih_rendah_ditolak(self):
        with self.assertRaises(ValidationError):
            self.env['guyub.instansi'].create({'name': 'Uji Salah', 'pilar': 'POLRI', 'tingkat': 'DIY',
                                               'parent_id': self.bawah.id})

    def test_ubah_atasan_memeriksa_bawahan(self):
        with self.assertRaises(ValidationError):
            self.tengah.write({'parent_id': False, 'pilar': 'TNI'})

    def test_susunan_berputar_ditolak(self):
        sejajar = self.env['guyub.instansi'].create({'name': 'Uji Sejajar', 'pilar': 'POLRI',
                                                     'tingkat': 'DIY', 'parent_id': self.atas.id})
        # ValidationError turunan UserError; assertRaises Odoo tidak menerima tuple
        with self.assertRaises(UserError):
            self.atas.parent_id = sejajar

    def test_wilayah_harus_sesuai_tingkat(self):
        desa = self.env['guyub.desa'].search([], limit=1)
        with self.assertRaises(ValidationError):
            self.tengah.desa_ids = desa
        self.tengah.kabupaten_ids = desa.kabupaten_id
        self.assertEqual(self.tengah.wilayah_ringkas, desa.kabupaten_id.name)
        self.assertEqual(self.atas.wilayah_ringkas, 'Seluruh DIY')


@tagged('post_install', '-at_install', 'jogja_guyub')
class TestHakAkses(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        env = cls.env
        cls.instansi = env['guyub.instansi'].create({'name': 'Uji Instansi A', 'pilar': 'POLRI',
                                                     'tingkat': 'DIY'})
        cls.instansi_lain = env['guyub.instansi'].create({'name': 'Uji Instansi B', 'pilar': 'TNI',
                                                          'tingkat': 'DIY'})

        def user(login, *groups, **values):
            xml_ids = ','.join(['base.group_user'] + ['jogja_guyub.%s' % group for group in groups])
            return new_test_user(env, login=login, groups=xml_ids, **values)

        cls.per_peran = {peran: user('uji.g.%s' % peran, peran, guyub_instansi_id=cls.instansi.id)
                         for peran in PERAN}
        cls.admin = user('uji.g.admin', 'group_admin')
        cls.tanpa_grup = user('uji.g.tanpa')
        cls.portal = new_test_user(env, login='uji.g.portal', groups='base.group_portal')

    def test_tanpa_grup_guyub_tidak_bisa_membaca(self):
        publik = self.env.ref('base.public_user')
        for user in (self.tanpa_grup, self.portal, publik):
            for model in MODEL_MASTER:
                with self.assertRaises(AccessError, msg='%s %s' % (user.login, model)):
                    self.env[model].with_user(user).search([], limit=1)

    def test_semua_peran_hanya_membaca_data_master(self):
        for peran, user in self.per_peran.items():
            self.assertTrue(user.has_group('jogja_guyub.group_user'), peran)
            for model in MODEL_MASTER:
                Model = self.env[model].with_user(user)
                self.assertTrue(Model.has_access('read'), '%s %s' % (peran, model))
                for operasi in ('write', 'create', 'unlink'):
                    self.assertFalse(Model.has_access(operasi), '%s %s %s' % (peran, model, operasi))

    def test_admin_mengelola_instansi(self):
        Instansi = self.env['guyub.instansi'].with_user(self.admin)
        baru = Instansi.create({'name': 'Uji Instansi C', 'pilar': 'PEMDA', 'tingkat': 'DIY'})
        baru.name = 'Uji Instansi C2'
        baru.unlink()

    def test_instansi_berpengguna_tidak_bisa_dihapus(self):
        with self.assertRaises(IntegrityError), self.cr.savepoint(), \
                self.assertLogs('odoo.sql_db', 'ERROR'):
            self.instansi.unlink()
            self.env.flush_all()

    def test_pengguna_tidak_bisa_mengubah_cakupan_sendiri(self):
        desa = self.env['guyub.desa'].search([], limit=1)
        for peran, user in self.per_peran.items():
            diri = user.with_user(user)
            with self.assertRaises(AccessError, msg=peran):
                diri.write({'guyub_instansi_id': self.instansi_lain.id})
            with self.assertRaises(AccessError, msg=peran):
                diri.write({'guyub_desa_binaan_ids': [(6, 0, desa.ids)]})

    def test_pengguna_bisa_membaca_cakupan_sendiri(self):
        user = self.per_peran['group_petugas']
        self.assertEqual(user.with_user(user).guyub_instansi_id.id, self.instansi.id)

    def test_menu_hanya_untuk_pengguna_guyub(self):
        root = self.env.ref('jogja_guyub.menu_guyub_root')
        konfigurasi = self.env.ref('jogja_guyub.menu_guyub_konfigurasi')

        def terlihat(user):
            return self.env['ir.ui.menu'].with_user(user)._visible_menu_ids()

        self.assertNotIn(root.id, terlihat(self.tanpa_grup))
        for peran, user in self.per_peran.items():
            self.assertIn(root.id, terlihat(user), peran)
            self.assertNotIn(konfigurasi.id, terlihat(user), peran)
        self.assertIn(konfigurasi.id, terlihat(self.admin))
