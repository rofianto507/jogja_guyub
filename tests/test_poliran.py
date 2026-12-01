"""Tes pelatihan dan penyaluran (tidak bergantung pada data demo)."""
from odoo import Command
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.service.model import get_public_method
from odoo.tests import tagged

from .test_pendataan import KasusPendataan


class KasusPoliran(KasusPendataan):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        env = cls.env
        cls.jahit = env.ref('jogja_guyub.keahlian_menjahit')
        cls.las = env.ref('jogja_guyub.keahlian_las')
        cls.lembaga = env['guyub.lembaga.pelatihan'].create({'name': 'Uji BLK'})

    def warga(self, nama='Uji Warga', pembuat=None, verifikasi=True, **nilai):
        rec = self.baru(pembuat or self.petugas, 'guyub.pencari.kerja',
                        self.nilai_pencari(name=nama, **nilai))
        if verifikasi:
            rec.state = 'terverifikasi'
        return rec

    def nilai_kelas(self, **nilai):
        return dict({'name': 'Uji Kelas', 'lembaga_id': self.lembaga.id,
                     'keahlian_id': self.jahit.id, 'tanggal_mulai': '2030-01-01',
                     'tanggal_selesai': '2030-01-10', 'kuota': 3}, **nilai)

    def kelas(self, **nilai):
        return self.baru(self.poliran, 'guyub.kelas.pelatihan', self.nilai_kelas(**nilai))

    def butuh(self, pembuat=None, keahlian=None, **nilai):
        pembuat = pembuat or self.petugas
        usaha = self.baru(pembuat, 'guyub.usaha', self.nilai_usaha())
        return self.baru(pembuat, 'guyub.kebutuhan.kerja', dict(
            {'usaha_id': usaha.id, 'posisi': 'Uji Penjahit', 'jumlah': 2,
             'keahlian_ids': [Command.set((self.jahit if keahlian is None else keahlian).ids)]},
            **nilai))

    def jalankan(self, user, record, metode, *args):
        self.env.invalidate_all()
        return getattr(record.with_user(user), metode)(*args)

    def ditolak(self, galat, user, record, metode, *args):
        with self.assertRaises(galat, msg='%s %s' % (user.login, metode)), self.cr.savepoint():
            self.jalankan(user, record, metode, *args)

    def daftar(self, kelas, warga):
        self.jalankan(self.poliran, kelas, 'action_daftarkan', warga.ids)
        return kelas.peserta_ids.filtered(lambda p: p.pencari_id in warga and p.state != 'batal')

    def usulkan(self, butuh, warga):
        self.jalankan(self.poliran, butuh, 'action_usulkan', warga.ids)
        return butuh.penyaluran_ids.filtered(
            lambda p: p.pencari_id in warga and p.state == 'diusulkan').sorted('pencari_id')

    def segar(self):
        self.env.flush_all()
        self.env.invalidate_all()


@tagged('post_install', '-at_install', 'jogja_guyub')
class TestPelatihan(KasusPoliran):

    def test_kelas_dikelola_pengelola_dan_admin(self):
        for user in (self.poliran, self.admin):
            self.baru(user, 'guyub.kelas.pelatihan', self.nilai_kelas())
            self.baru(user, 'guyub.lembaga.pelatihan', {'name': 'Uji LPK %s' % user.login})
        for user in (self.petugas, self.operator, self.pimpinan, self.posko, self.petugas_tni):
            with self.assertRaises(AccessError, msg=user.login):
                self.baru(user, 'guyub.kelas.pelatihan', self.nilai_kelas())
        kelas = self.kelas()
        for user in (self.petugas, self.operator, self.pimpinan, self.posko):
            self.assertTrue(self.terlihat(user, kelas), user.login)
            with self.assertRaises(AccessError, msg=user.login):
                self.ubah(user, kelas, {'lokasi': 'Uji'})
        for user in (self.petugas_tni, self.operator_tni, self.operator_pemda):
            self.assertFalse(self.terlihat(user, kelas), user.login)
            self.assertFalse(self.terlihat(user, self.lembaga), user.login)

    def test_status_tidak_ditulis_langsung(self):
        kelas = self.kelas()
        for user in (self.poliran, self.admin):
            with self.assertRaises(AccessError, msg=user.login):
                self.ubah(user, kelas, {'state': 'selesai'})
            with self.assertRaises(AccessError, msg=user.login):
                self.baru(user, 'guyub.kelas.pelatihan', self.nilai_kelas(state='selesai'))
        palsu = self.sebagai(self.poliran, 'guyub.kelas.pelatihan').with_context(
            default_state='selesai').create(self.nilai_kelas()).sudo()
        self.assertEqual(palsu.state, 'dibuka')

    def test_alur_kelas_dan_kelulusan(self):
        kelas = self.kelas()
        satu, dua = self.warga('Uji Satu'), self.warga('Uji Dua')
        peserta = self.daftar(kelas, satu | dua)
        p1, p2 = peserta.filtered(lambda p: p.pencari_id == satu), \
            peserta.filtered(lambda p: p.pencari_id == dua)
        # Kelulusan baru bisa diisi saat berlangsung
        self.ditolak(UserError, self.poliran, p1, 'action_lulus')
        self.ditolak(UserError, self.poliran, kelas, 'action_selesai')
        self.jalankan(self.poliran, kelas, 'action_mulai')
        self.ditolak(UserError, self.poliran, kelas, 'action_selesai')
        self.jalankan(self.poliran, p1, 'action_lulus')
        self.jalankan(self.poliran, p2, 'action_tidak_lulus', 'Uji tidak hadir')
        self.segar()
        self.assertIn(self.jahit, satu.keahlian_ids)
        self.assertNotIn(self.jahit, dua.keahlian_ids)
        self.ditolak(UserError, self.poliran, p1, 'action_batal')
        self.jalankan(self.poliran, kelas, 'action_selesai')
        self.assertEqual(kelas.state, 'selesai')
        with self.assertRaises(UserError):
            self.ubah(self.poliran, kelas, {'lokasi': 'Uji'})
        self.ditolak(UserError, self.poliran, kelas, 'action_daftarkan',
                     self.warga('Uji Tiga').ids)

    def test_syarat_peserta_dan_kuota(self):
        kelas = self.kelas(kuota=2)
        belum = self.warga('Uji Belum', verifikasi=False)
        arsip = self.warga('Uji Arsip')
        arsip.active = False
        for salah in (belum.ids, arsip.ids, [], [999999999]):
            self.ditolak(UserError, self.poliran, kelas, 'action_daftarkan', salah)
        a, b, c = self.warga('Uji A'), self.warga('Uji B'), self.warga('Uji C')
        self.ditolak(UserError, self.poliran, kelas, 'action_daftarkan', (a | b | c).ids)
        self.ditolak(UserError, self.poliran, kelas, 'action_daftarkan', [a.id, a.id])
        peserta = self.daftar(kelas, a | b)
        for salah in (a.ids, c.ids):
            self.ditolak(UserError, self.poliran, kelas, 'action_daftarkan', salah)
        with self.assertRaises(ValidationError), self.cr.savepoint():
            self.ubah(self.poliran, kelas, {'kuota': 1})
        with self.assertRaises(UserError), self.cr.savepoint():
            self.ubah(self.poliran, kelas, {'keahlian_id': self.las.id})
        # Yang batal tidak memakai kursi dan boleh didaftarkan lagi
        self.jalankan(self.poliran, peserta.filtered(lambda p: p.pencari_id == a), 'action_batal')
        self.daftar(kelas, c)
        self.segar()
        self.assertEqual(kelas.jumlah_peserta, 2)

    def test_pembatalan_kelas_berantai(self):
        kelas = self.kelas()
        peserta = self.daftar(kelas, self.warga('Uji A') | self.warga('Uji B'))
        self.ditolak(UserError, self.poliran, kelas, 'action_batalkan', '  ')
        self.jalankan(self.poliran, kelas, 'action_batalkan', 'Uji instruktur berhalangan')
        self.segar()
        self.assertEqual((kelas.state, set(peserta.mapped('state'))), ('dibatalkan', {'batal'}))
        # Kelas yang hasilnya sudah diisi tidak bisa dibatalkan
        lain = self.kelas()
        peserta = self.daftar(lain, self.warga('Uji C') | self.warga('Uji D'))
        self.jalankan(self.poliran, lain, 'action_mulai')
        self.jalankan(self.poliran, peserta[0], 'action_lulus')
        self.ditolak(UserError, self.poliran, lain, 'action_batalkan', 'Uji')

    def test_hanya_pengelola_menjalankan_alur(self):
        kelas = self.kelas()
        warga = self.warga()
        peserta = self.daftar(kelas, warga)
        for user in (self.petugas, self.operator, self.pimpinan, self.posko, self.petugas_tni):
            for record, metode, args in ((kelas, 'action_daftarkan', (warga.ids,)),
                                         (kelas, 'action_mulai', ()),
                                         (kelas, 'action_batalkan', ('Uji',)),
                                         (peserta, 'action_batal', ())):
                self.ditolak(AccessError, user, record, metode, *args)
        self.jalankan(self.admin, kelas, 'action_mulai')

    def test_peserta_hanya_untuk_yang_berhak(self):
        kelas = self.kelas()
        peserta = self.daftar(kelas, self.warga())
        for user in (self.petugas, self.poliran, self.admin):
            self.assertTrue(self.terlihat(user, peserta), user.login)
        for user in (self.petugas2, self.operator, self.petugas_tni):
            self.assertFalse(self.terlihat(user, peserta), user.login)
        for user in (self.pimpinan, self.posko):
            with self.assertRaises(AccessError, msg=user.login):
                self.terlihat(user, peserta)
        # Tidak bocor lewat kelas
        for user in (self.petugas2, self.operator):
            self.assertFalse(self.sebagai(user, 'guyub.kelas.pelatihan').browse(kelas.id)
                             .peserta_ids, user.login)
        for user in (self.pimpinan, self.posko):
            rec = self.sebagai(user, 'guyub.kelas.pelatihan').browse(kelas.id)
            for kolom in ('peserta_ids', 'jumlah_peserta'):
                with self.assertRaises(AccessError, msg='%s %s' % (user.login, kolom)):
                    rec.read([kolom])
            with self.assertRaises(AccessError, msg=user.login):
                self.sebagai(user, 'guyub.kelas.pelatihan').search(
                    [('peserta_ids.pencari_id.name', '=', 'Uji Warga')])
        for user in (self.petugas, self.poliran, self.admin):
            for nilai in ({'state': 'lulus'}, {'kelas_id': kelas.id}):
                with self.assertRaises(AccessError, msg=user.login):
                    self.ubah(user, peserta, nilai)
            with self.assertRaises(AccessError, msg=user.login):
                self.baru(user, 'guyub.peserta',
                          {'kelas_id': kelas.id, 'pencari_id': peserta.pencari_id.id})
            self.env.invalidate_all()
            with self.assertRaises(AccessError, msg=user.login):
                peserta.with_user(user).unlink()

    def test_pindah_instansi_mencabut_akses(self):
        peserta = self.daftar(self.kelas(), self.warga())
        self.assertTrue(self.terlihat(self.petugas, peserta))
        self.petugas.guyub_instansi_id = self.tni
        self.assertFalse(self.terlihat(self.petugas, peserta))


@tagged('post_install', '-at_install', 'jogja_guyub')
class TestPenyaluran(KasusPoliran):

    def cocok(self, nama, **nilai):
        return self.warga(nama, keahlian_ids=[Command.set(self.jahit.ids)], **nilai)

    def status(self, butuh):
        self.segar()
        return butuh.state

    def test_syarat_kandidat(self):
        butuh = self.butuh(keahlian=self.jahit | self.las, pendidikan_min='3_sma',
                           usia_min=20, usia_max=30)
        dua = {'keahlian_ids': [Command.set((self.jahit | self.las).ids)]}
        gagal = (
            self.warga('Uji Satu Keahlian', keahlian_ids=[Command.set(self.jahit.ids)]),
            self.warga('Uji Pendidikan', pendidikan='2_smp', **dua),
            self.warga('Uji Muda', usia=19, **dua),
            self.warga('Uji Tua', usia=31, **dua),
            self.warga('Uji Belum Sah', verifikasi=False, **dua),
        )
        for satu in gagal:
            self.ditolak(UserError, self.poliran, butuh, 'action_usulkan', satu.ids)
        lolos = self.warga('Uji Lolos', usia=20, pendidikan='5_sarjana', **dua)
        self.assertEqual(self.usulkan(butuh, lolos).state, 'diusulkan')
        self.ditolak(UserError, self.poliran, butuh, 'action_usulkan', lolos.ids)

    def test_kebutuhan_yang_tidak_menerima(self):
        warga = self.cocok('Uji A')
        lewat = self.butuh(batas_waktu='2000-01-01')
        tutup = self.butuh()
        tutup.state = 'ditutup'
        usaha_arsip = self.butuh()
        usaha_arsip.usaha_id.active = False
        for butuh in (lewat, tutup, usaha_arsip):
            self.ditolak(UserError, self.poliran, butuh, 'action_usulkan', warga.ids)

    def test_penuh_menjadi_terpenuhi_dan_sisa_usulan_dibatalkan(self):
        butuh = self.butuh(jumlah=2)
        a, b, c = self.cocok('Uji A'), self.cocok('Uji B'), self.cocok('Uji C')
        usul = self.usulkan(butuh, a | b | c)
        self.jalankan(self.poliran, usul[0], 'action_terima')
        self.assertEqual(self.status(butuh), 'dibuka')
        self.jalankan(self.poliran, usul[1], 'action_terima')
        self.assertEqual(self.status(butuh), 'terpenuhi')
        self.assertEqual(usul.mapped('state'), ['diterima', 'diterima', 'dibatalkan'])
        self.assertIn('terpenuhi', usul[2].alasan)
        self.ditolak(UserError, self.poliran, usul[2], 'action_terima')
        self.ditolak(UserError, self.poliran, butuh, 'action_usulkan', c.ids)

    def test_satu_diterima_per_orang(self):
        satu, dua = self.butuh(), self.butuh()
        warga = self.cocok('Uji A')
        u1, u2 = self.usulkan(satu, warga), self.usulkan(dua, warga)
        self.jalankan(self.poliran, u1, 'action_terima')
        self.segar()
        self.assertEqual((u1.state, u2.state), ('diterima', 'dibatalkan'))
        self.ditolak(UserError, self.poliran, dua, 'action_usulkan', warga.ids)

    def test_pembatalan_membuka_kuota(self):
        butuh = self.butuh(jumlah=1)
        a, b = self.cocok('Uji A'), self.cocok('Uji B')
        usul = self.usulkan(butuh, a | b)
        self.jalankan(self.poliran, usul[0], 'action_terima')
        for kosong in (None, '', '  '):
            self.ditolak(UserError, self.poliran, usul[0], 'action_batalkan', kosong)
        self.jalankan(self.poliran, usul[0], 'action_batalkan', 'Uji berhenti bekerja')
        self.assertEqual(self.status(butuh), 'dibuka')
        # Usulan yang dibatalkan otomatis tidak hidup kembali, tetapi bisa diusulkan ulang
        self.assertEqual(usul.mapped('state'), ['dibatalkan', 'dibatalkan'])
        baru = self.usulkan(butuh, b)
        self.jalankan(self.poliran, baru, 'action_terima')
        self.assertEqual(self.status(butuh), 'terpenuhi')

    def test_tidak_diterima(self):
        butuh = self.butuh()
        usul = self.usulkan(butuh, self.cocok('Uji A'))
        self.jalankan(self.poliran, usul, 'action_tidak_diterima', 'Uji belum sesuai')
        self.segar()
        self.assertEqual((usul.state, usul.pemutus_id), ('tidak_diterima', self.poliran))
        for metode in ('action_terima', 'action_batalkan'):
            self.ditolak(UserError, self.poliran, usul, metode, *(
                ('Uji',) if metode == 'action_batalkan' else ()))

    def test_status_terpenuhi_hanya_otomatis(self):
        butuh = self.butuh(jumlah=1)
        for user in (self.petugas, self.operator, self.poliran, self.admin):
            with self.assertRaises(AccessError, msg=user.login):
                self.ubah(user, butuh, {'state': 'terpenuhi'})
        with self.assertRaises(AccessError):
            self.baru(self.petugas, 'guyub.kebutuhan.kerja',
                      {'usaha_id': butuh.usaha_id.id, 'posisi': 'Uji', 'state': 'terpenuhi'})
        with self.assertRaises(AccessError), self.cr.savepoint():
            self.sebagai(self.petugas, 'guyub.kebutuhan.kerja').with_context(
                default_state='terpenuhi').create(
                    {'usaha_id': butuh.usaha_id.id, 'posisi': 'Uji'})
        self.jalankan(self.poliran, self.usulkan(butuh, self.cocok('Uji A')), 'action_terima')
        with self.assertRaises(UserError), self.cr.savepoint():
            self.ubah(self.petugas, butuh, {'state': 'dibuka'})
        # Menambah jumlah membukanya kembali; menurunkannya ke yang terisi menutup lagi
        self.ubah(self.petugas, butuh, {'jumlah': 2})
        self.assertEqual(self.status(butuh), 'dibuka')
        self.ubah(self.petugas, butuh, {'jumlah': 1})
        self.assertEqual(self.status(butuh), 'terpenuhi')

    def test_jumlah_tidak_di_bawah_yang_diterima(self):
        butuh = self.butuh(jumlah=2)
        for satu in self.usulkan(butuh, self.cocok('Uji A') | self.cocok('Uji B')):
            self.jalankan(self.poliran, satu, 'action_terima')
        with self.assertRaises(ValidationError), self.cr.savepoint():
            self.ubah(self.petugas, butuh, {'jumlah': 1})
        lain = self.baru(self.petugas, 'guyub.usaha', self.nilai_usaha(name='Uji Lain'))
        with self.assertRaises(UserError), self.cr.savepoint():
            self.ubah(self.petugas, butuh, {'usaha_id': lain.id})

    def test_menutup_kebutuhan_membatalkan_usulan(self):
        butuh = self.butuh(jumlah=3)
        usul = self.usulkan(butuh, self.cocok('Uji A') | self.cocok('Uji B'))
        self.jalankan(self.poliran, usul[0], 'action_terima')
        # Dilakukan pendata, yang tidak bisa mengubah penyaluran secara langsung
        self.ubah(self.petugas, butuh, {'state': 'ditutup'})
        self.segar()
        self.assertEqual(usul.mapped('state'), ['diterima', 'dibatalkan'])
        self.assertIn('ditutup', usul[1].alasan)
        # Pembatalan penerimaan tidak membuka kebutuhan yang sudah ditutup
        self.jalankan(self.poliran, usul[0], 'action_batalkan', 'Uji')
        self.assertEqual(self.status(butuh), 'ditutup')
        self.ubah(self.petugas, butuh, {'state': 'dibuka'})
        self.assertEqual(self.status(butuh), 'dibuka')

    def test_hak_akses_penyaluran(self):
        butuh = self.butuh(pembuat=self.petugas2)
        warga = self.cocok('Uji A')
        usul = self.usulkan(butuh, warga)
        for user in (self.petugas, self.poliran, self.admin):
            self.assertTrue(self.terlihat(user, usul), user.login)
        # Pendata kebutuhan tidak otomatis melihat siapa yang diusulkan
        for user in (self.petugas2, self.operator, self.petugas_tni):
            self.assertFalse(self.terlihat(user, usul), user.login)
            self.assertFalse(self.sebagai(user, 'guyub.kebutuhan.kerja').search(
                [('penyaluran_ids.pencari_id.name', '=', 'Uji A')]), user.login)
        for user in (self.pimpinan, self.posko):
            with self.assertRaises(AccessError, msg=user.login):
                self.terlihat(user, usul)
        for user in (self.petugas, self.operator, self.pimpinan, self.posko, self.petugas_tni):
            for record, metode, args in ((butuh, 'action_usulkan', (warga.ids,)),
                                         (usul, 'action_terima', ()),
                                         (usul, 'action_tidak_diterima', ()),
                                         (usul, 'action_batalkan', ('Uji',))):
                self.ditolak(AccessError, user, record, metode, *args)
        for user in (self.petugas, self.poliran, self.admin):
            with self.assertRaises(AccessError, msg=user.login):
                self.ubah(user, usul, {'state': 'diterima'})
            with self.assertRaises(AccessError, msg=user.login):
                self.baru(user, 'guyub.penyaluran',
                          {'kebutuhan_id': butuh.id, 'pencari_id': warga.id})

    def test_metode_bantu_tidak_bisa_dipanggil_lewat_rpc(self):
        for model, nama in (('guyub.penyaluran', '_guyub_putuskan'),
                            ('guyub.peserta', '_guyub_putuskan'),
                            ('guyub.kebutuhan.kerja', '_guyub_selaraskan'),
                            ('guyub.kelas.pelatihan', '_guyub_kunci')):
            with self.assertRaises(AccessError, msg=nama):
                get_public_method(self.env[model], nama)
