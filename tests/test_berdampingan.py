"""Tes akses silang bila satu database juga memuat PetaPantau.

Ini satu-satunya tempat modul ini menyebut PetaPantau. Tidak ada dependensi:
bila modul itu tidak terpasang, tes dilewati.
"""
from odoo.tests import TransactionCase, new_test_user, tagged

LAIN = 'petapantau'
OPERASI = ('read', 'write', 'create', 'unlink')
PERAN_GUYUB = ('group_petugas', 'group_operator', 'group_pimpinan', 'group_posko', 'group_poliran',
               'group_admin')


@tagged('post_install', '-at_install', 'jogja_guyub')
class TestBerdampingan(TransactionCase):

    def setUp(self):
        super().setUp()
        modul = self.env['ir.module.module'].sudo().search([('name', '=', LAIN)])
        if modul.state != 'installed':
            self.skipTest('Modul %s tidak terpasang di database ini.' % LAIN)

    def _model(self, awalan):
        """Model berdata (bukan abstrak) milik satu modul."""
        return sorted(name for name in self.env.registry
                      if name.startswith(awalan) and not self.env[name]._abstract)

    def _pelanggaran(self, user, daftar_model):
        return ['%s: %s' % (model, operasi)
                for model in daftar_model for operasi in OPERASI
                if self.env[model].with_user(user).has_access(operasi)]

    def test_peran_guyub_tidak_mengakses_data_modul_lain(self):
        daftar = self._model('%s.' % LAIN)
        self.assertTrue(daftar)
        instansi = self.env['guyub.instansi'].create({'name': 'Uji X', 'pilar': 'POLRI',
                                                      'tingkat': 'DIY'})
        for peran in PERAN_GUYUB:
            user = new_test_user(self.env, login='uji.x.%s' % peran,
                                 groups='base.group_user,jogja_guyub.%s' % peran,
                                 guyub_instansi_id=instansi.id)
            self.assertEqual(self._pelanggaran(user, daftar), [], peran)

    def test_peran_modul_lain_tidak_mengakses_data_guyub(self):
        daftar = self._model('guyub.')
        self.assertTrue(daftar)
        for peran in ('group_admin', 'group_polres', 'group_polsek', 'group_subdit', 'group_viewer'):
            user = new_test_user(self.env, login='uji.y.%s' % peran,
                                 groups='base.group_user,%s.%s' % (LAIN, peran))
            self.assertEqual(self._pelanggaran(user, daftar), [], peran)
