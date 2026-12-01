"""Tes alur permasalahan (tidak bergantung pada data demo)."""
from odoo import Command
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.service.model import get_public_method
from odoo.tests import new_test_user, tagged

from .test_masalah import KasusMasalah
from .test_pendataan import PNG

BUKTI = [{'foto': PNG, 'name': 'Uji bukti'}]
TENGGAT = '2030-01-01'


class KasusAlur(KasusMasalah):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        env = cls.env

        def instansi(name, tingkat, parent):
            return env['guyub.instansi'].create(
                {'name': name, 'pilar': 'TNI', 'tingkat': tingkat, 'parent_id': parent.id})

        def user(login, group, unit):
            return new_test_user(env, login='uji.a.%s' % login,
                                 groups='base.group_user,jogja_guyub.%s' % group,
                                 guyub_instansi_id=unit.id)

        # self.tni (tingkat Kabupaten) membawahi self.koramil
        cls.koramil_lain = instansi('Uji A Koramil Lain', 'KECAMATAN', cls.tni)
        cls.operator_koramil = user('op.koramil', 'group_operator', cls.koramil)
        cls.operator_koramil_lain = user('op.koramil.lain', 'group_operator', cls.koramil_lain)

    def jalankan(self, user, record, metode, *args, **kwargs):
        self.env.invalidate_all()
        return getattr(record.with_user(user), metode)(*args, **kwargs)

    def ditolak(self, galat, user, record, metode, *args, **kwargs):
        pesan = '%s %s' % (user.login, metode)
        with self.assertRaises(galat, msg=pesan), self.cr.savepoint():
            self.jalankan(user, record, metode, *args, **kwargs)

    def tugas(self, masalah, instansi):
        return masalah.penugasan_ids.filtered(
            lambda t: t.instansi_id == instansi and t.state != 'dibatalkan')

    def sampai(self, status, pembuat=None, utama=None, pelaksana=None, **nilai):
        """Laporan Babinsa yang ditangani dinas Pemda, dijalankan sampai status tertentu."""
        masalah = self.masalah(pembuat or self.babinsa, **nilai)
        utama = utama or self.dinas
        pelaksana = pelaksana or self.operator_dinas
        langkah = [
            ('terverifikasi', self.operator_koramil, 'action_verifikasi', {}),
            ('didisposisi', self.operator_koramil, 'action_disposisi',
             {'instansi_id': utama.id, 'tenggat': TENGGAT}),
            ('ditangani', pelaksana, 'action_mulai_tangani', {}),
            ('evaluasi', pelaksana, 'action_lapor_hasil', {'hasil': 'Uji hasil', 'foto': BUKTI}),
        ]
        for tujuan, user, metode, kwargs in langkah:
            if masalah.state == status:
                break
            self.jalankan(user, masalah, metode, **kwargs)
            self.assertEqual(masalah.state, tujuan)
        self.assertEqual(masalah.state, status)
        return masalah


@tagged('post_install', '-at_install', 'jogja_guyub')
class TestAlurUtama(KasusAlur):

    def test_alur_penuh_dengan_riwayat(self):
        masalah = self.sampai('evaluasi')
        self.assertEqual(masalah.instansi_utama_id, self.dinas)
        utama = self.tugas(masalah, self.dinas)
        self.assertEqual((utama.state, utama.hasil), ('selesai', 'Uji hasil'))
        self.assertEqual(len(utama.foto_ids), 1)
        self.jalankan(self.operator_koramil, masalah, 'action_selesaikan', 'Uji sesuai')
        self.assertEqual(masalah.state, 'selesai')
        riwayat = masalah.perkembangan_ids.filtered(lambda p: p.jenis == 'status').sorted('id')
        self.assertEqual(riwayat.mapped('state_baru'),
                         ['terverifikasi', 'didisposisi', 'ditangani', 'evaluasi', 'selesai'])
        self.assertEqual(riwayat.mapped('user_id'),
                         self.operator_koramil | self.operator_dinas)

    def test_verifikasi_dan_penolakan(self):
        bukan_verifikator = (self.babinsa, self.operator_koramil_lain, self.operator_dinas,
                             self.operator, self.petugas_tni)
        masalah = self.masalah(self.babinsa)
        for user in bukan_verifikator:
            self.ditolak(AccessError, user, masalah, 'action_verifikasi')
            self.ditolak(AccessError, user, masalah, 'action_tolak', 'Uji')
        self.assertEqual(masalah.state, 'baru')
        # Operator pembuat, atasannya, Posko, dan Administrator
        for user in (self.operator_koramil, self.operator_tni, self.posko, self.admin):
            satu = self.masalah(self.babinsa)
            self.jalankan(user, satu, 'action_verifikasi')
            self.assertEqual(satu.state, 'terverifikasi', user.login)
        for kosong in (None, '', '   ', 5):
            self.ditolak(UserError, self.operator_koramil, masalah, 'action_tolak', kosong)
        self.jalankan(self.operator_koramil, masalah, 'action_tolak', 'Uji bukan masalah')
        self.assertEqual(masalah.state, 'ditolak')
        self.assertIn('Uji bukan masalah', masalah.perkembangan_ids.mapped('catatan'))

    def test_pimpinan_tidak_bisa_bertindak(self):
        masalah = self.masalah(self.petugas)
        for metode, args in (('action_verifikasi', ()), ('action_tolak', ('Uji',)),
                             ('action_catat_perkembangan', ('Uji',))):
            self.ditolak(AccessError, self.pimpinan, masalah, metode, *args)

    def test_perpindahan_di_luar_urutan_ditolak(self):
        semua = {
            'action_verifikasi': {}, 'action_tolak': {'alasan': 'Uji'},
            'action_disposisi': {'instansi_id': 0, 'tenggat': TENGGAT},
            'action_mulai_tangani': {}, 'action_lapor_hasil': {'hasil': 'Uji', 'foto': BUKTI},
            'action_selesaikan': {}, 'action_kembalikan': {'alasan': 'Uji'},
        }
        sah = {'baru': {'action_verifikasi', 'action_tolak'},
               'terverifikasi': {'action_disposisi'},
               'didisposisi': {'action_mulai_tangani'}, 'ditangani': {'action_lapor_hasil'},
               'evaluasi': {'action_selesaikan', 'action_kembalikan'}}
        for status, boleh in sah.items():
            masalah = self.sampai(status)
            for metode in set(semua) - boleh:
                # Admin berwenang seperti Posko tetapi bukan pelaksana
                pelaku = self.operator_dinas \
                    if metode in ('action_mulai_tangani', 'action_lapor_hasil') else self.admin
                # AccessError turunan UserError (assertRaises Odoo tidak menerima tuple)
                self.ditolak(UserError, pelaku, masalah, metode, **semua[metode])
                self.env.invalidate_all()
                self.assertEqual(masalah.state, status, '%s %s' % (status, metode))

    def test_status_akhir_tidak_bisa_dibuka(self):
        selesai = self.sampai('evaluasi')
        self.jalankan(self.operator_koramil, selesai, 'action_selesaikan')
        ditolak = self.masalah(self.babinsa)
        self.jalankan(self.posko, ditolak, 'action_tolak', 'Uji')
        for masalah in (selesai, ditolak):
            for metode, args in (('action_verifikasi', ()), ('action_kembalikan', ('Uji',)),
                                 ('action_catat_perkembangan', ('Uji',)),
                                 ('action_alihkan', (self.koramil.id, TENGGAT, 'Uji'))):
                self.ditolak(UserError, self.posko, masalah, metode, *args)

    def test_arsip_tidak_bisa_diproses(self):
        masalah = self.masalah(self.babinsa)
        masalah.active = False
        self.ditolak(UserError, self.operator_koramil, masalah, 'action_verifikasi')

    def test_disposisi(self):
        masalah = self.sampai('terverifikasi')
        for user in (self.babinsa, self.operator_dinas, self.operator_koramil_lain):
            self.ditolak(AccessError, user, masalah, 'action_disposisi',
                         instansi_id=self.dinas.id, tenggat=TENGGAT)
        arsip = self.env['guyub.instansi'].create(
            {'name': 'Uji A Arsip', 'pilar': 'PEMDA', 'tingkat': 'DIY', 'active': False})
        for kwargs in ({'tenggat': TENGGAT}, {'instansi_id': self.dinas.id},
                       {'instansi_id': arsip.id, 'tenggat': TENGGAT},
                       {'instansi_id': self.dinas.id, 'tenggat': TENGGAT,
                        'pendukung_ids': [self.dinas.id]},
                       {'instansi_id': self.dinas.id, 'tenggat': TENGGAT,
                        'pendukung_ids': [self.polres.id, self.polres.id]}):
            self.ditolak(UserError, self.operator_koramil, masalah, 'action_disposisi', **kwargs)
        self.assertEqual((masalah.state, len(masalah.penugasan_ids)), ('terverifikasi', 0))
        self.jalankan(self.operator_koramil, masalah, 'action_disposisi', instansi_id=self.dinas.id,
                      tenggat=TENGGAT, instruksi='Uji instruksi',
                      pendukung_ids=[self.koramil.id, self.polres.id])
        self.assertEqual(sorted(masalah.penugasan_ids.mapped('peran')),
                         ['pendukung', 'pendukung', 'utama'])
        self.cek_terlihat(masalah, ya=(self.operator_dinas, self.operator, self.staf_dinas))

    def test_default_dari_klien_tidak_dipakai(self):
        masalah = self.sampai('terverifikasi')
        self.env.invalidate_all()
        masalah.with_user(self.operator_koramil).with_context(
            default_user_id=self.posko.id, default_waktu='2000-01-01 00:00:00',
            default_hasil='Hasil palsu', default_state='selesai',
            default_foto_ids=[Command.create({'masalah_id': masalah.id, 'foto': PNG})],
        ).action_disposisi(instansi_id=self.dinas.id, tenggat=TENGGAT)
        tugas = self.tugas(masalah, self.dinas)
        self.assertEqual((tugas.state, tugas.hasil, masalah.state),
                         ('ditugaskan', False, 'didisposisi'))
        terakhir = masalah.perkembangan_ids.sorted('id')[-1]
        self.assertEqual(terakhir.user_id, self.operator_koramil)
        self.assertGreater(terakhir.waktu.year, 2000)
        # Dihitung dari database; daftar pada record bisa masih berasal dari cache lama
        self.env.flush_all()
        self.env.invalidate_all()
        self.assertEqual(self.env['guyub.masalah.foto'].search_count(
            [('masalah_id', '=', masalah.id)]), 0, 'foto sisipan dari klien ikut tercipta')

    def test_metode_bantu_tidak_bisa_dipanggil_lewat_rpc(self):
        Masalah = self.env['guyub.masalah']
        for nama in ('_guyub_pindah', '_guyub_catat', '_guyub_buat_tugas'):
            with self.assertRaises(AccessError, msg=nama):
                get_public_method(Masalah, nama)


@tagged('post_install', '-at_install', 'jogja_guyub')
class TestAlurPelaksanaEvaluator(KasusAlur):

    def test_pelaksana_instansi_utama(self):
        masalah = self.sampai('didisposisi')
        # Petugas instansi utama yang tidak ditunjuk bisa melihat, tetapi bukan pelaksana
        for user in (self.staf_dinas, self.operator_koramil, self.babinsa, self.posko, self.admin):
            self.ditolak(AccessError, user, masalah, 'action_mulai_tangani')
        self.jalankan(self.operator_dinas, self.tugas(masalah, self.dinas),
                      'action_tunjuk_petugas', self.staf_seksi.id)
        self.jalankan(self.staf_seksi, masalah, 'action_mulai_tangani')
        self.assertEqual(masalah.state, 'ditangani')
        self.ditolak(UserError, self.staf_seksi, masalah, 'action_lapor_hasil', 'Uji', [])
        self.ditolak(UserError, self.staf_seksi, masalah, 'action_lapor_hasil', '', BUKTI)
        self.ditolak(UserError, self.staf_seksi, masalah, 'action_lapor_hasil', 'Uji',
                     [{'name': 'tanpa berkas'}])
        self.jalankan(self.staf_seksi, masalah, 'action_lapor_hasil', 'Uji hasil petugas', BUKTI)
        self.assertEqual(masalah.state, 'evaluasi')

    def test_petugas_yang_pindah_tidak_lagi_pelaksana(self):
        masalah = self.sampai('didisposisi')
        self.jalankan(self.posko, self.tugas(masalah, self.dinas), 'action_tunjuk_petugas',
                      self.staf_seksi.id)
        self.staf_seksi.guyub_instansi_id = self.koramil
        self.ditolak(AccessError, self.staf_seksi, masalah, 'action_mulai_tangani')

    def test_siapa_boleh_menunjuk_petugas(self):
        masalah = self.sampai('didisposisi')
        tugas = self.tugas(masalah, self.dinas)
        for user in (self.operator_koramil, self.staf_dinas, self.pimpinan_dinas, self.babinsa):
            self.ditolak(AccessError, user, tugas, 'action_tunjuk_petugas', self.staf_dinas.id)
        for salah in (self.babinsa, self.pimpinan_dinas):
            self.ditolak(ValidationError, self.operator_dinas, tugas, 'action_tunjuk_petugas',
                         salah.id)
        self.ditolak(UserError, self.operator_dinas, tugas, 'action_tunjuk_petugas', 999999999)
        # Verifikator beda matra tidak bisa memilih petugas saat disposisi
        lain = self.sampai('terverifikasi')
        self.ditolak(AccessError, self.operator_koramil, lain, 'action_disposisi',
                     instansi_id=self.dinas.id, tenggat=TENGGAT, petugas_id=self.staf_dinas.id)
        self.jalankan(self.posko, lain, 'action_disposisi', instansi_id=self.dinas.id,
                      tenggat=TENGGAT, petugas_id=self.staf_dinas.id)
        self.assertEqual(self.tugas(lain, self.dinas).petugas_id, self.staf_dinas)

    def test_ditangani_atasan_pembuat_maka_atasan_di_atasnya_yang_menilai(self):
        korem = self.env['guyub.instansi'].create(
            {'name': 'Uji A Korem', 'pilar': 'TNI', 'tingkat': 'DIY'})
        self.tni.parent_id = korem
        operator_korem = new_test_user(
            self.env, login='uji.a.op.korem', groups='base.group_user,jogja_guyub.group_operator',
            guyub_instansi_id=korem.id)
        # Dibuat Koramil, ditangani Kodim: Kodim dan Koramil (bawahannya) tidak boleh menilai
        masalah = self.sampai('evaluasi', utama=self.tni, pelaksana=self.operator_tni)
        for user in (self.operator_tni, self.operator_koramil):
            self.ditolak(AccessError, user, masalah, 'action_selesaikan')
            self.ditolak(AccessError, user, masalah, 'action_kembalikan', 'Uji')
        self.jalankan(operator_korem, masalah, 'action_selesaikan')
        self.assertEqual(masalah.state, 'selesai')

    def test_tanpa_atasan_yang_memenuhi_posko_menilai(self):
        masalah = self.sampai('evaluasi', utama=self.tni, pelaksana=self.operator_tni)
        for user in (self.operator_tni, self.operator_koramil, self.operator_koramil_lain):
            self.ditolak(AccessError, user, masalah, 'action_selesaikan')
        self.jalankan(self.posko, masalah, 'action_selesaikan')
        self.assertEqual(masalah.state, 'selesai')

    def test_pelapor_hasil_tidak_menilai_sendiri(self):
        # Atasan yang melaporkan hasil atas nama bawahannya tidak boleh menilainya
        masalah = self.sampai('evaluasi', utama=self.koramil_lain, pelaksana=self.operator_tni)
        self.ditolak(AccessError, self.operator_tni, masalah, 'action_selesaikan')
        self.ditolak(AccessError, self.operator_koramil_lain, masalah, 'action_selesaikan')
        self.jalankan(self.operator_koramil, masalah, 'action_selesaikan')

    def test_bukan_evaluator(self):
        masalah = self.sampai('evaluasi')
        for user in (self.babinsa, self.operator_dinas, self.operator_koramil_lain,
                     self.staf_dinas):
            self.ditolak(AccessError, user, masalah, 'action_selesaikan')
        self.jalankan(self.posko, masalah, 'action_selesaikan')

    def test_dikembalikan_lalu_dilaporkan_ulang(self):
        masalah = self.sampai('evaluasi')
        self.ditolak(UserError, self.operator_koramil, masalah, 'action_kembalikan', ' ')
        self.jalankan(self.operator_koramil, masalah, 'action_kembalikan', 'Uji belum tuntas')
        tugas = self.tugas(masalah, self.dinas)
        self.assertEqual((masalah.state, tugas.state), ('ditangani', 'dikerjakan'))
        self.jalankan(self.operator_dinas, masalah, 'action_lapor_hasil', 'Uji hasil kedua', BUKTI)
        self.assertEqual(tugas.hasil, 'Uji hasil kedua')
        catatan = masalah.perkembangan_ids.mapped('catatan')
        for teks in ('Uji hasil', 'Uji belum tuntas', 'Uji hasil kedua'):
            self.assertIn(teks, catatan)
        self.assertEqual(len(tugas.foto_ids), 2)


@tagged('post_install', '-at_install', 'jogja_guyub')
class TestAlurPendukungDanPengalihan(KasusAlur):

    def test_tugas_pendukung(self):
        masalah = self.sampai('didisposisi')
        self.jalankan(self.operator_koramil, masalah, 'action_tambah_pendukung', self.polres.id,
                      'Uji bantu')
        tugas = self.tugas(masalah, self.polres)
        for user in (self.operator_dinas, self.staf_dinas, self.operator_koramil):
            self.ditolak(AccessError, user, tugas, 'action_mulai_tugas')
        self.ditolak(UserError, self.operator, tugas, 'action_selesai_tugas', 'Uji')
        self.jalankan(self.operator, tugas, 'action_mulai_tugas')
        self.ditolak(UserError, self.operator, tugas, 'action_selesai_tugas', ' ')
        self.jalankan(self.operator, tugas, 'action_selesai_tugas', 'Uji dibantu', BUKTI)
        self.assertEqual((tugas.state, masalah.state), ('selesai', 'didisposisi'))
        # Tugas utama tidak bisa diproses lewat jalur pendukung
        utama = self.tugas(masalah, self.dinas)
        self.ditolak(UserError, self.operator_dinas, utama, 'action_mulai_tugas')

    def test_pendukung_belum_selesai_tidak_menghalangi_evaluasi(self):
        masalah = self.sampai('didisposisi')
        self.jalankan(self.posko, masalah, 'action_tambah_pendukung', self.polres.id)
        self.jalankan(self.operator_dinas, masalah, 'action_mulai_tangani')
        self.jalankan(self.operator_dinas, masalah, 'action_lapor_hasil', 'Uji', BUKTI)
        self.jalankan(self.operator_koramil, masalah, 'action_selesaikan')
        self.assertEqual(masalah.state, 'selesai')
        self.ditolak(UserError, self.operator, self.tugas(masalah, self.polres),
                     'action_mulai_tugas')

    def test_pembatalan_pendukung_mencabut_akses(self):
        masalah = self.sampai('didisposisi')
        self.jalankan(self.posko, masalah, 'action_tambah_pendukung', self.polres.id)
        tugas = self.tugas(masalah, self.polres)
        self.cek_terlihat(masalah, ya=(self.operator,))
        self.ditolak(AccessError, self.operator, tugas, 'action_batalkan_tugas', 'Uji')
        self.ditolak(UserError, self.operator_koramil, tugas, 'action_batalkan_tugas', '')
        self.ditolak(UserError, self.posko, self.tugas(masalah, self.dinas),
                     'action_batalkan_tugas', 'Uji')
        self.jalankan(self.operator_koramil, tugas, 'action_batalkan_tugas', 'Uji tidak perlu')
        self.assertEqual(tugas.state, 'dibatalkan')
        self.cek_terlihat(masalah, tidak=(self.operator,))

    def test_alihkan(self):
        masalah = self.sampai('ditangani')
        self.jalankan(self.posko, masalah, 'action_tambah_pendukung', self.polres.id)
        for user in (self.operator_koramil, self.operator_dinas):
            self.ditolak(AccessError, user, masalah, 'action_alihkan', self.polres.id, TENGGAT, 'Uji')
        self.ditolak(UserError, self.posko, masalah, 'action_alihkan', self.polres.id, TENGGAT, '')
        self.ditolak(UserError, self.posko, masalah, 'action_alihkan', self.dinas.id, TENGGAT, 'Uji')
        self.ditolak(UserError, self.posko, masalah, 'action_alihkan', self.polres.id, None, 'Uji')
        self.assertEqual(self.tugas(masalah, self.dinas).state, 'dikerjakan')
        # Instansi tujuan sebelumnya pendukung
        self.jalankan(self.posko, masalah, 'action_alihkan', self.polres.id, TENGGAT,
                      'Uji salah alamat')
        self.assertEqual((masalah.state, masalah.instansi_utama_id), ('didisposisi', self.polres))
        aktif = masalah.penugasan_ids.filtered(lambda t: t.state != 'dibatalkan')
        self.assertEqual((aktif.instansi_id, aktif.peran), (self.polres, 'utama'))
        self.cek_terlihat(masalah, ya=(self.operator, self.babinsa),
                          tidak=(self.operator_dinas, self.staf_dinas))
        self.ditolak(AccessError, self.operator_dinas, masalah, 'action_mulai_tangani')
        self.jalankan(self.operator, masalah, 'action_mulai_tangani')

    def test_catatan_perkembangan(self):
        masalah = self.sampai('didisposisi')
        for user in (self.babinsa, self.staf_dinas, self.operator_dinas, self.operator_koramil,
                     self.posko, self.admin):
            self.jalankan(user, masalah, 'action_catat_perkembangan', 'Uji dari %s' % user.login,
                          BUKTI)
        catatan = masalah.perkembangan_ids.filtered(lambda p: p.jenis == 'catatan')
        self.assertEqual(len(catatan), 6)
        self.assertEqual(len(catatan.foto_ids), 6)
        self.assertEqual(masalah.state, 'didisposisi')
        for user in (self.pimpinan_dinas, self.operator_koramil_lain, self.petugas2):
            self.ditolak(AccessError, user, masalah, 'action_catat_perkembangan', 'Uji')
        self.ditolak(UserError, self.babinsa, masalah, 'action_catat_perkembangan', '  ')
