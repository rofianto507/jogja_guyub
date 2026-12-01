"""Tes form, dialog, filter, dan menu permasalahan.

Form diuji dengan odoo.tests.Form yang membaca arch asli. Tampilan di browser tidak
diperiksa di sini.
"""
from odoo import Command
from odoo.exceptions import AccessError, UserError
from odoo.tests import Form, tagged

from .test_alur import BUKTI, TENGGAT, KasusAlur
from .test_pendataan import PNG


class KasusTampilan(KasusAlur):

    def rec(self, user, record):
        return self.sebagai(user, record._name).browse(record.id)

    def tombol(self, user, masalah):
        satu = self.rec(user, masalah)
        nama = ('verifikasi', 'disposisi', 'mulai', 'lapor', 'evaluasi', 'pendukung', 'alihkan',
                'catat')
        return {n for n in nama if satu['guyub_boleh_%s' % n]}

    def dialog(self, user, record, aksi):
        """Form dialog persis seperti dibuka dari tombol."""
        buka = self.rec(user, record).with_context(guyub_aksi=aksi).action_guyub_dialog()
        Model = self.env[buka['res_model']].with_user(user).with_context(buka['context'])
        return Form(Model, view='jogja_guyub.view_guyub_masalah_aksi_form')

    def simpan(self, user, form):
        dialog = form.save()
        self.env.invalidate_all()
        return dialog.with_user(user).action_jalankan()


@tagged('post_install', '-at_install', 'jogja_guyub')
class TestTombolDanDialog(KasusTampilan):

    def test_tombol_mengikuti_peran_dan_status(self):
        masalah = self.sampai('baru')
        self.assertEqual(self.tombol(self.operator_koramil, masalah), {'verifikasi', 'catat'})
        self.assertEqual(self.tombol(self.babinsa, masalah), {'catat'})
        masalah = self.sampai('didisposisi')
        self.assertEqual(self.tombol(self.operator_dinas, masalah), {'mulai', 'catat'})
        self.assertEqual(self.tombol(self.operator_koramil, masalah), {'pendukung', 'catat'})
        self.assertEqual(self.tombol(self.posko, masalah), {'pendukung', 'alihkan', 'catat'})
        self.assertEqual(self.tombol(self.pimpinan_dinas, masalah), set())
        masalah = self.sampai('evaluasi')
        self.assertEqual(self.tombol(self.operator_koramil, masalah), {'evaluasi', 'catat'})
        self.assertEqual(self.tombol(self.operator_dinas, masalah), {'catat'})
        self.jalankan(self.operator_koramil, masalah, 'action_selesaikan')
        for user in (self.operator_koramil, self.posko, self.babinsa):
            self.assertEqual(self.tombol(user, masalah), set(), user.login)

    def test_tombol_yang_tampil_memang_diterima_server(self):
        masalah = self.sampai('ditangani')
        for user in (self.babinsa, self.staf_dinas, self.pimpinan_dinas, self.operator_koramil):
            if 'lapor' not in self.tombol(user, masalah):
                self.ditolak(AccessError, user, masalah, 'action_lapor_hasil', 'Uji', BUKTI)
        self.assertIn('lapor', self.tombol(self.operator_dinas, masalah))

    def test_alur_penuh_lewat_form_dan_dialog(self):
        with Form(self.sebagai(self.babinsa, 'guyub.masalah'),
                  view='jogja_guyub.view_guyub_masalah_form') as form:
            form.judul = 'Uji lewat form'
            form.kategori_id = self.kategori
            form.desa_id = self.desa
            form.uraian = 'Uji uraian'
            with form.foto_laporan_ids.new() as foto:
                foto.foto = PNG
        masalah = form.record.sudo()
        self.assertEqual((masalah.petugas_id, masalah.state, len(masalah.foto_ids)),
                         (self.babinsa, 'baru', 1))
        self.rec(self.operator_koramil, masalah).action_verifikasi()

        form = self.dialog(self.operator_koramil, masalah, 'disposisi')
        form.instansi_id = self.dinas
        form.tenggat = TENGGAT
        form.pendukung_ids.add(self.koramil)
        # Verifikator beda matra tidak ditawari memilih petugas
        with self.assertRaises(AssertionError):
            form.petugas_id = self.staf_dinas
        self.simpan(self.operator_koramil, form)
        self.assertEqual((masalah.state, masalah.instansi_utama_id), ('didisposisi', self.dinas))

        pendukung = self.tugas(masalah, self.koramil)
        form = self.dialog(self.operator_koramil, pendukung, 'tunjuk')
        calon = self.env['guyub.masalah.aksi'].with_user(self.operator_koramil).new(
            {'aksi': 'tunjuk', 'masalah_id': masalah.id, 'penugasan_id': pendukung.id})
        self.assertIn(self.babinsa.id, calon.calon_petugas_ids._origin.ids)
        self.assertNotIn(self.staf_dinas.id, calon.calon_petugas_ids._origin.ids)
        form.petugas_id = self.babinsa
        self.simpan(self.operator_koramil, form)
        self.assertEqual(pendukung.petugas_id, self.babinsa)

        self.rec(self.babinsa, pendukung).action_mulai_tugas()
        form = self.dialog(self.babinsa, pendukung, 'selesai_tugas')
        form.teks = 'Uji bantuan selesai'
        self.simpan(self.babinsa, form)
        self.assertEqual(pendukung.state, 'selesai')

        self.rec(self.operator_dinas, masalah).action_mulai_tangani()
        form = self.dialog(self.operator_dinas, masalah, 'lapor')
        form.teks = 'Uji hasil dialog'
        with form.foto_ids.new() as foto:
            foto.foto = PNG
        self.simpan(self.operator_dinas, form)
        self.assertEqual(masalah.state, 'evaluasi')
        self.assertEqual(len(self.tugas(masalah, self.dinas).foto_ids), 1)

        form = self.dialog(self.operator_koramil, masalah, 'kembalikan')
        form.teks = 'Uji kurang lengkap'
        self.simpan(self.operator_koramil, form)
        self.assertEqual(masalah.state, 'ditangani')

    def test_dialog_tidak_menjadi_jalan_pintas(self):
        masalah = self.sampai('baru')
        Aksi = self.sebagai(self.babinsa, 'guyub.masalah.aksi')
        dialog = Aksi.create({'aksi': 'tolak', 'masalah_id': masalah.id, 'teks': 'Uji'})
        with self.assertRaises(AccessError), self.cr.savepoint():
            dialog.action_jalankan()
        asing = self.sebagai(self.petugas2, 'guyub.masalah.aksi').create(
            {'aksi': 'catat', 'masalah_id': masalah.id, 'teks': 'Uji'})
        with self.assertRaises(AccessError), self.cr.savepoint():
            asing.action_jalankan()
        for user in (self.pimpinan, self.poliran):
            with self.assertRaises(AccessError, msg=user.login):
                self.sebagai(user, 'guyub.masalah.aksi').create(
                    {'aksi': 'catat', 'masalah_id': masalah.id})
        lain = self.sampai('didisposisi')
        silang = self.sebagai(self.posko, 'guyub.masalah.aksi').create(
            {'aksi': 'batal_tugas', 'masalah_id': masalah.id,
             'penugasan_id': lain.penugasan_ids[:1].id, 'teks': 'Uji'})
        with self.assertRaises(UserError), self.cr.savepoint():
            silang.action_jalankan()
        self.assertEqual(masalah.state, 'baru')

    def test_catat_permasalahan_dari_giat(self):
        giat = self.baru(self.babinsa, 'guyub.sambang', self.nilai_sambang())
        self.assertTrue(self.rec(self.babinsa, giat).guyub_boleh_catat_masalah)
        for user in (self.operator_koramil, self.posko, self.admin):
            self.assertFalse(self.rec(user, giat).guyub_boleh_catat_masalah, user.login)
        aksi = self.rec(self.babinsa, giat).action_guyub_catat_masalah()
        Model = self.env['guyub.masalah'].with_user(self.babinsa).with_context(aksi['context'])
        with Form(Model, view='jogja_guyub.view_guyub_masalah_form') as form:
            self.assertEqual((form.asal, form.sambang_id, form.desa_id),
                             ('giat', giat, self.desa))
            form.judul = 'Uji dari giat'
            form.kategori_id = self.kategori
            form.uraian = 'Uji'
        self.assertEqual(giat.masalah_ids, form.record.sudo())
        self.assertEqual(self.rec(self.babinsa, giat).masalah_ids.sudo(), form.record.sudo())

    def test_mengganti_asal_mengosongkan_giat(self):
        giat = self.baru(self.babinsa, 'guyub.sambang', self.nilai_sambang())
        masalah = self.masalah(self.babinsa, asal='giat', sambang_id=giat.id)
        self.env.invalidate_all()
        with Form(masalah.with_user(self.babinsa),
                  view='jogja_guyub.view_guyub_masalah_form') as form:
            form.asal = 'temuan'
        self.assertFalse(masalah.sambang_id)

    def test_tab_giat_mengikuti_akses_masalah(self):
        giat = self.baru(self.petugas, 'guyub.sambang', self.nilai_sambang(
            peserta_instansi_ids=[Command.link(self.tni.id)]))
        self.masalah(asal='giat', sambang_id=giat.id)
        # Peserta melihat giatnya, tetapi tidak permasalahan yang tidak ditugaskan kepadanya
        self.assertFalse(self.rec(self.operator_tni, giat).masalah_ids)
        self.assertTrue(self.rec(self.operator, giat).masalah_ids)


@tagged('post_install', '-at_install', 'jogja_guyub')
class TestFilterDanMenu(KasusTampilan):

    def cari(self, user, masalah, *syarat):
        Model = self.sebagai(user, 'guyub.masalah')
        return Model.search([('id', 'in', masalah.ids)] + list(syarat)).sudo()

    def test_lewat_tenggat(self):
        terlambat = self.sampai('didisposisi')
        belum = self.sampai('didisposisi')
        dilaporkan = self.sampai('evaluasi')
        tanpa = self.sampai('terverifikasi')
        for masalah in (terlambat, dilaporkan):
            self.tugas(masalah, self.dinas).tenggat = '2000-01-01'
        semua = terlambat | belum | dilaporkan | tanpa
        self.assertEqual(self.cari(self.posko, semua, ('lewat_tenggat', '=', True)), terlambat)
        self.assertEqual(self.cari(self.posko, semua, ('lewat_tenggat', '=', False)),
                         semua - terlambat)
        self.env.invalidate_all()
        self.assertEqual(semua.mapped('lewat_tenggat'), [m == terlambat for m in semua])
        # Pencarian tetap mengikuti hak lihat
        self.assertFalse(self.cari(self.operator_koramil_lain, semua, ('lewat_tenggat', '=', True)))

    def test_tugas_saya(self):
        masalah = self.sampai('didisposisi')
        self.jalankan(self.posko, masalah, 'action_tambah_pendukung', self.koramil.id)
        belum = self.sampai('terverifikasi')
        semua = masalah | belum

        def punya(user):
            hasil = self.cari(user, semua, ('guyub_tugas_saya', '=', True))
            self.assertEqual(self.rec(user, masalah).guyub_tugas_saya, masalah in hasil, user.login)
            return hasil

        for user in (self.operator_dinas, self.staf_dinas, self.operator_koramil, self.babinsa,
                     self.operator_tni):
            self.assertEqual(punya(user), masalah, user.login)
        # Verifikator tanpa penugasan dan Posko tidak punya "tugas"
        for user in (self.posko, self.petugas_tni):
            self.assertFalse(self.cari(user, semua, ('guyub_tugas_saya', '=', True)), user.login)
        # Tugas yang sudah selesai atau dibatalkan keluar dari daftar
        pendukung = self.tugas(masalah, self.koramil)
        self.jalankan(self.operator_koramil, pendukung, 'action_mulai_tugas')
        self.jalankan(self.operator_koramil, pendukung, 'action_selesai_tugas', 'Uji')
        self.assertFalse(punya(self.babinsa))
        self.assertEqual(punya(self.staf_dinas), masalah)

    def test_tampilan_termuat_untuk_tiap_peran(self):
        for user in (self.petugas, self.operator, self.pimpinan, self.posko, self.admin,
                     self.babinsa, self.staf_dinas):
            hasil = self.sebagai(user, 'guyub.masalah').get_views(
                [(False, 'list'), (False, 'form'), (False, 'search')])
            self.assertEqual(set(hasil['views']), {'list', 'form', 'search'}, user.login)
            self.sebagai(user, 'guyub.sambang').get_views([(False, 'form')])

    def test_menu(self):
        def menu(user):
            self.env.invalidate_all()
            data = self.env['ir.ui.menu'].with_user(user).load_menus(False)
            return {n for n in ('masalah', 'tugas_saya', 'kategori')
                    if self.env.ref('jogja_guyub.menu_guyub_%s' % n).id in data}

        for user, harapan in (
                (self.babinsa, {'masalah', 'tugas_saya'}),
                (self.operator_dinas, {'masalah', 'tugas_saya'}),
                (self.pimpinan_dinas, {'masalah'}), (self.posko, {'masalah'}),
                (self.admin, {'masalah', 'kategori'}), (self.poliran, set())):
            self.assertEqual(menu(user), harapan, user.login)
