"""Tes giat lapangan Babinsa dan pelaporan bertingkat (tidak bergantung pada data demo)."""
from odoo import Command
from odoo.exceptions import AccessError, ValidationError
from odoo.tests import Form, new_test_user, tagged

from .test_pendataan import PNG, KasusPendataan


@tagged('post_install', '-at_install', 'jogja_guyub')
class TestJenjang(KasusPendataan):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        env = cls.env

        def instansi(name, tingkat, parent=None):
            return env['guyub.instansi'].create({
                'name': name, 'pilar': 'TNI', 'tingkat': tingkat,
                'parent_id': parent.id if parent else False})

        cls.korem = instansi('Uji J Korem', 'DIY')
        cls.kodim = instansi('Uji J Kodim', 'KABUPATEN', cls.korem)
        cls.kodim_lain = instansi('Uji J Kodim Lain', 'KABUPATEN', cls.korem)
        cls.koramil = instansi('Uji J Koramil', 'KECAMATAN', cls.kodim)
        cls.koramil_lain = instansi('Uji J Koramil Lain', 'KECAMATAN', cls.kodim_lain)

        def user(login, group, unit, **nilai):
            return new_test_user(env, login='uji.j.%s' % login,
                                 groups='base.group_user,jogja_guyub.%s' % group,
                                 guyub_instansi_id=unit.id, **nilai)

        cls.babinsa = user('babinsa', 'group_petugas', cls.koramil,
                           guyub_desa_binaan_ids=[Command.set(cls.desa.ids)])
        cls.babinsa2 = user('babinsa2', 'group_petugas', cls.koramil)
        cls.atasan = {
            'operator koramil': user('op.koramil', 'group_operator', cls.koramil),
            'operator kodim': user('op.kodim', 'group_operator', cls.kodim),
            'operator korem': user('op.korem', 'group_operator', cls.korem),
            'pimpinan kodim': user('pim.kodim', 'group_pimpinan', cls.kodim),
            'pimpinan korem': user('pim.korem', 'group_pimpinan', cls.korem),
        }
        cls.luar_jalur = {
            'operator kodim lain': user('op.kodim.lain', 'group_operator', cls.kodim_lain),
            'operator koramil lain': user('op.koramil.lain', 'group_operator', cls.koramil_lain),
        }

    def giat(self, **nilai):
        return self.baru(self.babinsa, 'guyub.sambang', self.nilai_sambang(**nilai))

    def test_laporan_naik_berjenjang_tanpa_persetujuan(self):
        for klasifikasi in ('biasa', 'rahasia'):
            giat = self.giat(klasifikasi=klasifikasi)
            self.assertEqual((giat.jenis, giat.instansi_id), ('komsos', self.koramil))
            for sebutan, user in self.atasan.items():
                self.assertTrue(self.terlihat(user, giat), '%s %s' % (sebutan, klasifikasi))
            for sebutan, user in self.luar_jalur.items():
                self.assertFalse(self.terlihat(user, giat), '%s %s' % (sebutan, klasifikasi))
            self.assertFalse(self.terlihat(self.babinsa2, giat))

    def test_jalur_polri_dan_tni_terpisah(self):
        komsos = self.giat()
        sambang = self.baru(self.petugas, 'guyub.sambang', self.nilai_sambang())
        for user in (self.petugas, self.operator, self.pimpinan):
            self.assertFalse(self.terlihat(user, komsos), user.login)
        for sebutan, user in self.atasan.items():
            self.assertFalse(self.terlihat(user, sambang), sebutan)
        for user in (self.posko, self.admin):
            self.assertTrue(self.terlihat(user, komsos) and self.terlihat(user, sambang), user.login)

    def test_rahasia_tertutup_bagi_instansi_peserta_di_kedua_arah(self):
        kasus = (
            (self.babinsa, self.polsek, self.petugas, (self.operator, self.pimpinan)),
            (self.petugas, self.koramil, self.babinsa,
             (self.atasan['operator kodim'], self.atasan['pimpinan korem'])),
        )
        for pembuat, instansi, akun, atasan_peserta in kasus:
            giat = self.baru(pembuat, 'guyub.sambang', self.nilai_sambang(
                peserta_instansi_ids=[Command.link(instansi.id)],
                peserta_user_ids=[Command.link(akun.id)]))
            for user in atasan_peserta + (akun,):
                self.assertTrue(self.terlihat(user, giat), user.login)
            self.ubah(self.posko, giat, {'klasifikasi': 'rahasia'})
            # Perubahan klasifikasi langsung mencabut akses peserta
            for user in atasan_peserta + (akun,):
                self.assertFalse(self.terlihat(user, giat), user.login)
            self.assertTrue(self.terlihat(pembuat, giat))

    def test_hak_ubah_di_jalur_tni(self):
        giat = self.giat()
        self.ubah(self.babinsa, giat, {'uraian': 'Diperbaiki Babinsa'})
        for sebutan in ('operator kodim', 'operator korem', 'pimpinan korem'):
            with self.assertRaises(AccessError, msg=sebutan):
                self.ubah(self.atasan[sebutan], giat, {'uraian': 'Diubah atasan'})
        for sebutan, nilai in (('operator koramil', 'rahasia'), ('operator korem', 'biasa')):
            self.ubah(self.atasan[sebutan], giat, {'klasifikasi': nilai})
            self.assertEqual(giat.klasifikasi, nilai, sebutan)
        for user in (self.babinsa, self.atasan['pimpinan korem'],
                     self.luar_jalur['operator kodim lain'], self.operator):
            with self.assertRaises(AccessError, msg=user.login):
                self.ubah(user, giat, {'klasifikasi': 'rahasia'})

    def test_foto_babinsa_terlihat_atasan(self):
        giat = self.giat()
        foto = self.baru(self.babinsa, 'guyub.sambang.foto', {'sambang_id': giat.id, 'foto': PNG})
        self.assertTrue(self.terlihat(self.atasan['pimpinan korem'], foto))
        for user in (self.babinsa2, self.operator, self.luar_jalur['operator kodim lain']):
            self.assertFalse(self.terlihat(user, foto), user.login)

    def test_babinsa_tidak_masuk_poliran(self):
        giat = self.giat()
        for model, nilai in (('guyub.pencari.kerja', self.nilai_pencari(sambang_id=giat.id)),
                             ('guyub.usaha', self.nilai_usaha(sambang_id=giat.id))):
            for user in (self.babinsa, self.atasan['operator korem']):
                with self.assertRaises(AccessError, msg='%s %s' % (user.login, model)):
                    self.baru(user, model, nilai)
        with self.assertRaises(AccessError), self.cr.savepoint():
            self.ubah(self.babinsa, giat,
                      {'pencari_kerja_ids': [Command.create(self.nilai_pencari())]})

    def test_giat_polri_atau_tni_saja(self):
        with self.assertRaises(ValidationError), self.cr.savepoint():
            self.baru(self.petugas_pemda, 'guyub.sambang', self.nilai_sambang())

    def test_kalurahan_binaan_terisi_otomatis(self):
        Model = self.sebagai(self.babinsa, 'guyub.sambang')
        self.assertEqual(Model.default_get(['desa_id']).get('desa_id'), self.desa.id)
        # Tanpa binaan, atau lebih dari satu, tidak ditebak
        self.assertFalse(self.sebagai(self.babinsa2, 'guyub.sambang')
                         .default_get(['desa_id']).get('desa_id'))
        self.babinsa2.guyub_desa_binaan_ids = self.env['guyub.desa'].search([], limit=2)
        self.assertFalse(self.sebagai(self.babinsa2, 'guyub.sambang')
                         .default_get(['desa_id']).get('desa_id'))

    def test_form_babinsa_tanpa_tab_poliran(self):
        self.env.invalidate_all()
        Model = self.env['guyub.sambang'].with_user(self.babinsa)
        with Form(Model, view='jogja_guyub.view_guyub_sambang_form') as form:
            self.assertEqual(form.jenis, 'komsos')
            self.assertEqual(form.desa_id, self.desa)
            form.uraian = 'Uji komsos lewat form'
            # Field pada tab yang disembunyikan tidak bisa diisi
            for kolom in ('pencari_kerja_ids', 'usaha_ids'):
                with self.assertRaises(AssertionError, msg=kolom):
                    getattr(form, kolom).new()
        self.assertEqual(form.record.sudo().jenis, 'komsos')
