"""Tes data dan hak akses permasalahan (tidak bergantung pada data demo).

Alur disposisi belum ada di tahap ini, jadi penugasan dibuat dengan sudo untuk
meniru hasilnya.
"""
from psycopg2 import IntegrityError

from odoo import Command
from odoo.exceptions import AccessError, ValidationError
from odoo.tests import new_test_user, tagged

from .test_pendataan import PNG, KasusPendataan

TURUNAN = ('guyub.penugasan', 'guyub.perkembangan', 'guyub.masalah.foto')


class KasusMasalah(KasusPendataan):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        env = cls.env

        def instansi(name, pilar, tingkat, parent=None):
            return env['guyub.instansi'].create({
                'name': name, 'pilar': pilar, 'tingkat': tingkat,
                'parent_id': parent.id if parent else False})

        def user(login, group, unit):
            return new_test_user(env, login='uji.m.%s' % login,
                                 groups='base.group_user,jogja_guyub.%s' % group,
                                 guyub_instansi_id=unit.id)

        cls.koramil = instansi('Uji M Koramil', 'TNI', 'KECAMATAN', cls.tni)
        cls.dinas = instansi('Uji M Dinas', 'PEMDA', 'KABUPATEN', cls.pemda)
        cls.seksi = instansi('Uji M Seksi', 'PEMDA', 'KECAMATAN', cls.dinas)
        cls.babinsa = user('babinsa', 'group_petugas', cls.koramil)
        cls.staf_dinas = user('staf.dinas', 'group_petugas', cls.dinas)
        cls.staf_dinas2 = user('staf.dinas2', 'group_petugas', cls.dinas)
        cls.staf_seksi = user('staf.seksi', 'group_petugas', cls.seksi)
        cls.operator_dinas = user('op.dinas', 'group_operator', cls.dinas)
        cls.pimpinan_dinas = user('pim.dinas', 'group_pimpinan', cls.dinas)
        cls.kategori = env.ref('jogja_guyub.kategori_infrastruktur')

    def nilai_masalah(self, **nilai):
        return dict({'judul': 'Uji masalah', 'kategori_id': self.kategori.id, 'asal': 'pengaduan',
                     'desa_id': self.desa.id, 'uraian': 'Uji uraian'}, **nilai)

    def masalah(self, pembuat=None, **nilai):
        return self.baru(pembuat or self.petugas, 'guyub.masalah', self.nilai_masalah(**nilai))

    def tugaskan(self, masalah, instansi, peran='utama', petugas=None):
        return self.env['guyub.penugasan'].create({
            'masalah_id': masalah.id, 'instansi_id': instansi.id, 'peran': peran,
            'tenggat': '2030-01-01' if peran == 'utama' else False,
            'petugas_id': petugas.id if petugas else False})

    def cek_terlihat(self, record, ya=(), tidak=()):
        for user in ya:
            self.assertTrue(self.terlihat(user, record), '%s harus melihat' % user.login)
        for user in tidak:
            self.assertFalse(self.terlihat(user, record), '%s tidak boleh melihat' % user.login)


@tagged('post_install', '-at_install', 'jogja_guyub')
class TestMasalahData(KasusMasalah):

    def test_tiga_pilar_mencatat(self):
        for user in (self.petugas, self.operator, self.babinsa, self.operator_tni,
                     self.staf_dinas, self.operator_dinas):
            masalah = self.masalah(user)
            self.assertEqual((masalah.petugas_id, masalah.instansi_id, masalah.state),
                             (user, user.guyub_instansi_id, 'baru'), user.login)
            self.assertTrue(masalah.name.startswith('MSL/'))

    def test_peran_tanpa_hak_catat(self):
        for user in (self.pimpinan, self.posko, self.admin, self.poliran):
            with self.assertRaises(AccessError, msg=user.login):
                self.masalah(user)

    def test_identitas_pelapor_tidak_disimpan(self):
        kolom = self.env['guyub.masalah']._fields
        self.assertFalse([n for n in kolom if 'pelapor' in n or 'nik' in n.split('_')])

    def test_field_alur_diisi_server(self):
        for nilai in ({'state': 'selesai'}, {'instansi_utama_id': self.polres.id}):
            with self.assertRaises(AccessError):
                self.masalah(**nilai)
        lewat_context = self.sebagai(self.petugas, 'guyub.masalah').with_context(
            default_state='selesai', default_instansi_utama_id=self.polres.id,
            default_petugas_id=self.petugas2.id).create(self.nilai_masalah(name='MSL/PALSU')).sudo()
        self.assertEqual((lewat_context.state, lewat_context.petugas_id),
                         ('baru', self.petugas))
        self.assertFalse(lewat_context.instansi_utama_id)
        self.assertNotEqual(lewat_context.name, 'MSL/PALSU')
        for user in (self.petugas, self.operator, self.posko, self.admin):
            for nilai in ({'state': 'terverifikasi'}, {'instansi_utama_id': self.polres.id},
                          {'name': 'MSL/PALSU'}):
                with self.assertRaises(AccessError, msg='%s %s' % (user.login, nilai)):
                    self.ubah(user, lewat_context, nilai)

    def test_isi_hanya_pembuat_selama_baru(self):
        masalah = self.masalah()
        self.ubah(self.petugas, masalah, {'judul': 'Diperbaiki', 'prioritas': '3_tinggi'})
        for user in (self.petugas2, self.operator, self.operator_lain, self.pimpinan, self.posko,
                     self.admin):
            with self.assertRaises(AccessError, msg=user.login):
                self.ubah(user, masalah, {'judul': 'Diubah pihak lain'})
        masalah.state = 'terverifikasi'
        with self.assertRaises(AccessError):
            self.ubah(self.petugas, masalah, {'judul': 'Sesudah diverifikasi'})
        self.assertEqual(masalah.judul, 'Diperbaiki')
        # Pembuat yang Operator juga terkunci
        milik_operator = self.masalah(self.operator)
        milik_operator.state = 'terverifikasi'
        with self.assertRaises(AccessError):
            self.ubah(self.operator, milik_operator, {'uraian': 'Sesudah diverifikasi'})

    def test_perubahan_klasifikasi(self):
        masalah = self.masalah()
        self.tugaskan(masalah, self.dinas)
        for user in (self.petugas, self.petugas2, self.pimpinan, self.operator_lain,
                     self.operator_dinas, self.operator_tni):
            with self.assertRaises(AccessError, msg=user.login):
                self.ubah(user, masalah, {'klasifikasi': 'rahasia'})
        for user, nilai in ((self.operator, 'rahasia'), (self.posko, 'biasa'),
                            (self.admin, 'rahasia')):
            self.ubah(user, masalah, {'klasifikasi': nilai})
            self.assertEqual(masalah.klasifikasi, nilai, user.login)
        # Verifikator tetap bisa mengubah klasifikasi sesudah status berjalan
        masalah.state = 'ditangani'
        self.ubah(self.operator, masalah, {'klasifikasi': 'biasa'})

    def test_arsip_hanya_admin_dan_tidak_bisa_dihapus(self):
        masalah = self.masalah()
        for user in (self.petugas, self.operator, self.posko):
            with self.assertRaises(AccessError, msg=user.login):
                self.ubah(user, masalah, {'active': False})
        for user in (self.petugas, self.operator, self.posko, self.admin):
            self.env.invalidate_all()
            with self.assertRaises(AccessError, msg=user.login):
                masalah.with_user(user).unlink()
        self.ubah(self.admin, masalah, {'active': False})

    def test_tautan_giat(self):
        giat = self.baru(self.petugas, 'guyub.sambang', self.nilai_sambang())
        masalah = self.masalah(asal='giat', sambang_id=giat.id)
        self.assertEqual(masalah.klasifikasi, 'biasa')
        with self.assertRaises(AccessError):
            self.masalah(self.petugas2, asal='giat', sambang_id=giat.id)
        with self.assertRaises(AccessError), self.cr.savepoint():
            self.sebagai(self.petugas2, 'guyub.masalah').with_context(
                default_sambang_id=giat.id).create(self.nilai_masalah(asal='giat'))
        for nilai in ({'asal': 'giat'}, {'asal': 'temuan', 'sambang_id': giat.id}):
            with self.assertRaises(IntegrityError, msg=str(nilai)), self.cr.savepoint(), \
                    self.assertLogs('odoo.sql_db', 'ERROR'):
                self.masalah(**nilai)

    def test_dari_giat_rahasia_otomatis_rahasia(self):
        giat = self.baru(self.petugas, 'guyub.sambang', self.nilai_sambang(klasifikasi='rahasia'))
        langsung = self.masalah(asal='giat', sambang_id=giat.id, klasifikasi='biasa')
        self.assertEqual(langsung.klasifikasi, 'rahasia')
        susulan = self.masalah()
        self.ubah(self.petugas, susulan, {'asal': 'giat', 'sambang_id': giat.id})
        self.assertEqual(susulan.klasifikasi, 'rahasia')

    def test_akses_masalah_tidak_membuka_giat_dan_sebaliknya(self):
        giat = self.baru(self.petugas, 'guyub.sambang', self.nilai_sambang(
            peserta_instansi_ids=[Command.link(self.tni.id)]))
        masalah = self.masalah(asal='giat', sambang_id=giat.id)
        self.tugaskan(masalah, self.dinas)
        self.cek_terlihat(masalah, ya=(self.operator_dinas,), tidak=(self.operator_tni,))
        self.cek_terlihat(giat, ya=(self.operator_tni,), tidak=(self.operator_dinas,))


@tagged('post_install', '-at_install', 'jogja_guyub')
class TestMasalahAkses(KasusMasalah):

    def test_sebelum_ditugaskan(self):
        for klasifikasi in ('biasa', 'rahasia'):
            masalah = self.masalah(klasifikasi=klasifikasi)
            self.cek_terlihat(
                masalah, ya=(self.petugas, self.operator, self.pimpinan, self.posko, self.admin),
                tidak=(self.petugas2, self.operator_lain, self.babinsa, self.operator_tni,
                       self.pimpinan_tni, self.operator_dinas, self.staf_dinas))
        with self.assertRaises(AccessError):
            self.terlihat(self.poliran, masalah)

    def test_penugasan_lintas_pilar_biasa(self):
        masalah = self.masalah()
        self.tugaskan(masalah, self.dinas)
        self.tugaskan(masalah, self.koramil, 'pendukung')
        self.cek_terlihat(
            masalah, ya=(self.staf_dinas, self.staf_dinas2, self.operator_dinas, self.pimpinan_dinas,
                         self.babinsa, self.operator_tni, self.pimpinan_tni),
            # Petugas hanya melihat tugas instansinya sendiri, bukan instansi bawahan atau atasan
            tidak=(self.staf_seksi, self.petugas_tni, self.petugas2, self.operator_lain))

    def test_penugasan_rahasia(self):
        masalah = self.masalah(klasifikasi='rahasia')
        self.tugaskan(masalah, self.dinas, petugas=self.staf_dinas)
        self.tugaskan(masalah, self.koramil, 'pendukung')
        self.cek_terlihat(
            masalah, ya=(self.staf_dinas, self.operator_dinas, self.pimpinan_dinas,
                         self.operator_tni, self.pimpinan_tni),
            tidak=(self.staf_dinas2, self.staf_seksi, self.babinsa, self.petugas2))

    def test_akun_ditunjuk_dari_instansi_bawahan(self):
        masalah = self.masalah(klasifikasi='rahasia')
        self.tugaskan(masalah, self.dinas, petugas=self.staf_seksi)
        self.cek_terlihat(masalah, ya=(self.staf_seksi,), tidak=(self.staf_dinas, self.staf_dinas2))

    def test_penugasan_dibatalkan_mencabut_akses(self):
        masalah = self.masalah()
        tugas = self.tugaskan(masalah, self.dinas, petugas=self.staf_dinas)
        akun = (self.staf_dinas, self.staf_dinas2, self.operator_dinas, self.pimpinan_dinas)
        self.cek_terlihat(masalah, ya=akun)
        tugas.state = 'dibatalkan'
        self.cek_terlihat(masalah, tidak=akun)
        self.cek_terlihat(masalah, ya=(self.petugas, self.operator))

    def test_pindah_instansi_langsung_mencabut_akses(self):
        masalah = self.masalah()
        self.tugaskan(masalah, self.dinas)
        self.cek_terlihat(masalah, ya=(self.staf_dinas, self.operator_dinas))
        for user in (self.staf_dinas, self.operator_dinas):
            user.guyub_instansi_id = self.seksi
        self.cek_terlihat(masalah, tidak=(self.staf_dinas, self.operator_dinas))

    def test_data_turunan_mengikuti_masalah(self):
        masalah = self.masalah(klasifikasi='rahasia')
        tugas = self.tugaskan(masalah, self.dinas, petugas=self.staf_dinas)
        perkembangan = self.env['guyub.perkembangan'].create(
            {'masalah_id': masalah.id, 'penugasan_id': tugas.id, 'catatan': 'Uji rahasia'})
        foto = self.env['guyub.masalah.foto'].create(
            {'masalah_id': masalah.id, 'perkembangan_id': perkembangan.id, 'foto': PNG})
        boleh = (self.petugas, self.staf_dinas, self.operator, self.operator_dinas, self.posko,
                 self.admin)
        tidak = (self.petugas2, self.staf_dinas2, self.operator_lain, self.babinsa,
                 self.operator_tni)
        for record in (tugas, perkembangan, foto):
            self.cek_terlihat(record, ya=boleh, tidak=tidak)
        lampiran = self.env['ir.attachment'].sudo().search(
            [('res_model', '=', 'guyub.masalah.foto'), ('res_id', '=', foto.id),
             ('res_field', '=', 'foto')])
        self.assertTrue(lampiran)
        for user in (self.petugas2, self.staf_dinas2):
            self.env.invalidate_all()
            with self.assertRaises(AccessError, msg=user.login):
                lampiran.with_user(user).read(['datas'])
        # Pencarian lewat relasi tidak membocorkan isi turunan
        for user in (self.petugas2, self.staf_dinas2):
            self.assertFalse(self.sebagai(user, 'guyub.masalah').search(
                [('perkembangan_ids.catatan', '=', 'Uji rahasia')]), user.login)

    def test_penugasan_dan_perkembangan_tidak_ditulis_langsung(self):
        masalah = self.masalah()
        tugas = self.tugaskan(masalah, self.dinas)
        lain = self.masalah(self.staf_dinas)
        catatan = self.env['guyub.perkembangan'].create({'masalah_id': masalah.id, 'catatan': 'Uji'})
        for user in (self.petugas, self.operator, self.operator_dinas, self.posko, self.admin):
            for model, nilai in (
                    ('guyub.penugasan', {'masalah_id': lain.id, 'instansi_id': self.polres.id,
                                         'peran': 'pendukung'}),
                    ('guyub.perkembangan', {'masalah_id': masalah.id, 'catatan': 'Sisipan'})):
                with self.assertRaises(AccessError, msg='%s %s' % (user.login, model)):
                    self.baru(user, model, nilai)
            for record, nilai in ((tugas, {'state': 'selesai'}), (tugas, {'masalah_id': lain.id}),
                                  (catatan, {'catatan': 'Diubah'})):
                with self.assertRaises(AccessError, msg=user.login):
                    self.ubah(user, record, nilai)
        # Lewat perintah relasi dari permasalahan milik sendiri
        milik = self.masalah(self.operator)
        for perintah in ({'penugasan_ids': [Command.create(
                             {'instansi_id': self.dinas.id, 'peran': 'pendukung'})]},
                         {'penugasan_ids': [Command.link(tugas.id)]},
                         {'perkembangan_ids': [Command.create({'catatan': 'Sisipan'})]}):
            with self.assertRaises(AccessError, msg=str(perintah)), self.cr.savepoint():
                self.ubah(self.operator, milik, perintah)
        self.assertEqual(tugas.masalah_id, masalah)

    def test_riwayat_dan_bukti_terkunci_termasuk_sudo(self):
        masalah = self.masalah()
        catatan = self.env['guyub.perkembangan'].create({'masalah_id': masalah.id, 'catatan': 'Uji'})
        foto = self.env['guyub.masalah.foto'].create({'masalah_id': masalah.id, 'foto': PNG})
        for record in (catatan, foto):
            with self.assertRaises(AccessError, msg=record._name):
                record.write({'name' if record == foto else 'catatan': 'Diubah'})
            with self.assertRaises(AccessError, msg=record._name):
                record.unlink()

    def test_foto_laporan(self):
        masalah = self.masalah()
        foto = self.baru(self.petugas, 'guyub.masalah.foto', {'masalah_id': masalah.id, 'foto': PNG})
        for user in (self.petugas2, self.operator, self.posko, self.admin):
            with self.assertRaises(AccessError, msg=user.login):
                self.baru(user, 'guyub.masalah.foto', {'masalah_id': masalah.id, 'foto': PNG})
        for nilai in ({'name': 'Diubah'}, {'foto': PNG}):
            with self.assertRaises(AccessError):
                self.ubah(self.petugas, foto, nilai)
        with self.assertRaises(AccessError):
            self.env.invalidate_all()
            foto.with_user(self.petugas).unlink()
        # Tidak bisa disamarkan sebagai bukti tugas
        tugas = self.tugaskan(masalah, self.dinas)
        with self.assertRaises(AccessError):
            self.baru(self.petugas, 'guyub.masalah.foto',
                      {'masalah_id': masalah.id, 'penugasan_id': tugas.id, 'foto': PNG})
        masalah.state = 'terverifikasi'
        with self.assertRaises(AccessError):
            self.baru(self.petugas, 'guyub.masalah.foto', {'masalah_id': masalah.id, 'foto': PNG})

    def test_batasan_penugasan(self):
        masalah = self.masalah()
        utama = self.tugaskan(masalah, self.dinas)
        for instansi, peran in ((self.koramil, 'utama'), (self.dinas, 'pendukung')):
            with self.assertRaises(IntegrityError), self.cr.savepoint(), \
                    self.assertLogs('odoo.sql_db', 'ERROR'):
                self.tugaskan(masalah, instansi, peran)
        with self.assertRaises(IntegrityError), self.cr.savepoint(), \
                self.assertLogs('odoo.sql_db', 'ERROR'):
            self.env['guyub.penugasan'].create(
                {'masalah_id': self.masalah().id, 'instansi_id': self.dinas.id, 'peran': 'utama'})
        # Sesudah dibatalkan, instansi lain bisa menjadi utama
        utama.state = 'dibatalkan'
        self.env.flush_all()
        self.tugaskan(masalah, self.koramil)
        for petugas in (self.petugas, self.pimpinan_dinas):
            with self.assertRaises(ValidationError, msg=petugas.login), self.cr.savepoint():
                self.tugaskan(self.masalah(), self.dinas, petugas=petugas)

    def test_perkembangan_tidak_menyilang_masalah(self):
        satu, dua = self.masalah(), self.masalah()
        tugas = self.tugaskan(satu, self.dinas)
        with self.assertRaises(ValidationError), self.cr.savepoint():
            self.env['guyub.perkembangan'].create({'masalah_id': dua.id, 'penugasan_id': tugas.id})
        with self.assertRaises(ValidationError), self.cr.savepoint():
            self.env['guyub.masalah.foto'].create(
                {'masalah_id': dua.id, 'penugasan_id': tugas.id, 'foto': PNG})

    def test_kategori_dikelola_admin(self):
        self.assertEqual(self.env['guyub.kategori.masalah'].search_count(
            [('id', 'in', [self.env.ref('jogja_guyub.kategori_%s' % k).id for k in (
                'kamtibmas', 'sosial', 'ekonomi', 'layanan', 'infrastruktur', 'bencana',
                'lainnya')])]), 7)
        self.baru(self.admin, 'guyub.kategori.masalah', {'name': 'Uji Kategori'})
        for user in (self.petugas, self.operator, self.posko, self.poliran):
            with self.assertRaises(AccessError, msg=user.login):
                self.baru(user, 'guyub.kategori.masalah', {'name': 'Uji %s' % user.login})
