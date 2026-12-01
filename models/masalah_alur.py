"""Alur permasalahan: verifikasi, disposisi, pelaksanaan, dan evaluasi.

Semua metode publik di sini bisa dipanggil lewat RPC, jadi masing-masing memeriksa
sendiri: pengguna boleh melihat datanya, berwenang, dan status asalnya sesuai. Baru
sesudah itu data ditulis dengan sudo. Isi dari klien dianggap tidak tepercaya.
Nilai default_* dari context klien sudah dibuang Odoo saat berpindah ke sudo.
"""
from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError

# Status permasalahan selama pekerjaan masih berjalan
BERJALAN = ('didisposisi', 'ditangani')


class Masalah(models.Model):
    _inherit = 'guyub.masalah'

    # ── Kewenangan ──

    def _guyub_membawahi(self, instansi):
        """Pengguna adalah Operator pada instansi itu atau atasannya."""
        user = self.env.user
        if not (instansi and user.has_group('jogja_guyub.group_operator')
                and user.guyub_instansi_id):
            return False
        return bool(self.env['guyub.instansi'].sudo().with_context(active_test=False).search_count(
            [('id', '=', instansi.sudo().id), ('id', 'child_of', user.guyub_instansi_id.id)]))

    def _guyub_di_bawah(self, instansi):
        """Instansi pengguna adalah instansi itu sendiri atau bawahannya."""
        milik = self.env.user.guyub_instansi_id
        if not (instansi and milik):
            return False
        return bool(self.env['guyub.instansi'].sudo().with_context(active_test=False).search_count(
            [('id', '=', milik.id), ('id', 'child_of', instansi.sudo().id)]))

    def _guyub_posko(self):
        """Posko Bersama; Administrator berwenang sama."""
        user = self.env.user
        return user.has_group('jogja_guyub.group_posko') or user.has_group('jogja_guyub.group_admin')

    def _guyub_boleh_verifikasi(self):
        self.ensure_one()
        return self._guyub_posko() or self._guyub_membawahi(self.instansi_id)

    def _guyub_tugas_utama(self):
        self.ensure_one()
        return self.sudo().penugasan_ids.filtered(
            lambda t: t.peran == 'utama' and t.state != 'dibatalkan')

    def _guyub_boleh_laksanakan(self):
        tugas = self._guyub_tugas_utama()
        return bool(tugas) and tugas._guyub_pelaksana()

    def _guyub_pelapor_hasil(self):
        """Akun yang terakhir melaporkan hasil untuk dievaluasi."""
        riwayat = self.sudo().perkembangan_ids.filtered(lambda p: p.state_baru == 'evaluasi')
        return riwayat.sorted('id')[-1:].user_id

    def _guyub_boleh_evaluasi(self):
        self.ensure_one()
        # Pelaksana tidak menilai hasilnya sendiri
        if self.env.user == self._guyub_pelapor_hasil():
            return False
        if self._guyub_posko():
            return True
        return self._guyub_membawahi(self.instansi_id) \
            and not self._guyub_di_bawah(self.instansi_utama_id)

    # ── Bantuan ──

    def _guyub_mulai(self, status, boleh, pesan):
        """Pemeriksaan awal semua tindakan; mengunci baris agar tidak diproses dua kali."""
        self.ensure_one()
        self.check_access('read')
        if not boleh:
            raise AccessError(pesan)
        if not self.sudo().active:
            raise UserError('Permasalahan yang diarsipkan tidak bisa diproses.')
        if self.state not in status:
            raise UserError('Tindakan ini tidak berlaku pada status sekarang.')
        self.lock_for_update(allow_referencing=True)

    @api.model
    def _guyub_teks(self, nilai, nama):
        teks = (nilai or '').strip() if isinstance(nilai, str) else ''
        if not teks:
            raise UserError('%s wajib diisi.' % nama)
        return teks

    def _guyub_catat(self, jenis, catatan=False, lama=False, baru=False, tugas=None, foto=()):
        riwayat = self.env['guyub.perkembangan'].sudo().create({
            'masalah_id': self.id, 'penugasan_id': tugas.id if tugas else False,
            'waktu': fields.Datetime.now(), 'user_id': self.env.uid, 'jenis': jenis,
            'catatan': catatan, 'state_lama': lama, 'state_baru': baru})
        if foto:
            # Hanya isi dan keterangan yang diambil dari klien
            self.env['guyub.masalah.foto'].sudo().create([{
                'masalah_id': self.id, 'penugasan_id': tugas.id if tugas else False,
                'perkembangan_id': riwayat.id, 'foto': satu['foto'],
                'name': satu.get('name') or False,
            } for satu in foto])
        return riwayat

    def _guyub_foto(self, foto, wajib=False):
        daftar = list(foto or [])
        if any(not isinstance(satu, dict) or not satu.get('foto') for satu in daftar):
            raise UserError('Setiap foto harus berisi berkas gambar.')
        if wajib and not daftar:
            raise UserError('Foto bukti wajib dilampirkan.')
        return daftar

    def _guyub_pindah(self, baru, catatan=False, tugas=None, foto=(), **nilai):
        lama = self.state
        self.sudo().write(dict(nilai, state=baru))
        self._guyub_catat('status', catatan, lama, baru, tugas, foto)

    def _guyub_instansi(self, instansi_id):
        instansi = self.env['guyub.instansi'].sudo().browse(int(instansi_id or 0)).exists()
        if not instansi or not instansi.active:
            raise UserError('Instansi tujuan tidak ditemukan atau sudah diarsipkan.')
        return instansi

    def _guyub_petugas(self, petugas_id, instansi):
        """Petugas hanya dipilih Posko, atau Operator instansi yang ditugasi/atasannya."""
        if not petugas_id:
            return self.env['res.users']
        if not (self._guyub_posko() or self._guyub_membawahi(instansi)):
            raise AccessError('Petugas dipilih oleh Posko atau Operator instansi yang ditugasi.')
        petugas = self.env['res.users'].sudo().browse(int(petugas_id)).exists()
        if not petugas:
            raise UserError('Petugas tidak ditemukan.')
        return petugas

    def _guyub_buat_tugas(self, instansi, peran, instruksi=False, tenggat=False, petugas_id=False):
        petugas = self._guyub_petugas(petugas_id, instansi)
        if peran == 'utama' and not tenggat:
            raise UserError('Tenggat wajib diisi untuk instansi utama.')
        if self.sudo().penugasan_ids.filtered(
                lambda t: t.instansi_id == instansi and t.state != 'dibatalkan'):
            raise UserError('%s sudah ditugasi pada permasalahan ini.' % instansi.name)
        return self.env['guyub.penugasan'].sudo().create({
            'masalah_id': self.id, 'instansi_id': instansi.id, 'peran': peran,
            'instruksi': instruksi or False, 'tenggat': fields.Date.to_date(tenggat) or False,
            'petugas_id': petugas.id, 'state': 'ditugaskan', 'hasil': False})

    # ── Verifikasi ──

    def action_verifikasi(self):
        self._guyub_mulai(('baru',), self._guyub_boleh_verifikasi(),
                          'Verifikasi oleh Operator instansi pembuat/atasannya atau Posko.')
        self._guyub_pindah('terverifikasi')
        return True

    def action_tolak(self, alasan=None):
        self._guyub_mulai(('baru',), self._guyub_boleh_verifikasi(),
                          'Penolakan oleh Operator instansi pembuat/atasannya atau Posko.')
        self._guyub_pindah('ditolak', self._guyub_teks(alasan, 'Alasan penolakan'))
        return True

    # ── Disposisi dan penugasan ──

    def action_disposisi(self, instansi_id=None, tenggat=None, instruksi=None, petugas_id=None,
                         pendukung_ids=None):
        self._guyub_mulai(('terverifikasi',), self._guyub_boleh_verifikasi(),
                          'Disposisi oleh verifikator atau Posko.')
        utama = self._guyub_instansi(instansi_id)
        pendukung = [self._guyub_instansi(i) for i in (pendukung_ids or [])]
        tugas = self._guyub_buat_tugas(utama, 'utama', instruksi, tenggat, petugas_id)
        for instansi in pendukung:
            self._guyub_buat_tugas(instansi, 'pendukung', instruksi)
        catatan = 'Instansi utama: %s.' % utama.name
        if pendukung:
            catatan += ' Pendukung: %s.' % ', '.join(i.name for i in pendukung)
        self._guyub_pindah('didisposisi', catatan, tugas=tugas, instansi_utama_id=utama.id)
        return True

    def action_tambah_pendukung(self, instansi_id=None, instruksi=None, tenggat=None,
                                petugas_id=None):
        self._guyub_mulai(BERJALAN, self._guyub_boleh_verifikasi(),
                          'Pendukung ditambahkan oleh verifikator atau Posko.')
        instansi = self._guyub_instansi(instansi_id)
        tugas = self._guyub_buat_tugas(instansi, 'pendukung', instruksi, tenggat, petugas_id)
        self._guyub_catat('penugasan', 'Pendukung ditambahkan: %s.' % instansi.name, tugas=tugas)
        return True

    def action_alihkan(self, instansi_id=None, tenggat=None, alasan=None, instruksi=None,
                       petugas_id=None):
        self._guyub_mulai(BERJALAN, self._guyub_posko(),
                          'Pengalihan hanya oleh Posko Bersama.')
        alasan = self._guyub_teks(alasan, 'Alasan pengalihan')
        baru = self._guyub_instansi(instansi_id)
        lama = self._guyub_tugas_utama()
        if baru == lama.instansi_id:
            raise UserError('Instansi tujuan sama dengan instansi utama sekarang.')
        # Tugas pendukung milik instansi tujuan digantikan tugas utama yang baru
        diganti = lama | self.sudo().penugasan_ids.filtered(
            lambda t: t.instansi_id == baru and t.state != 'dibatalkan')
        diganti.sudo().write({'state': 'dibatalkan'})
        self.env.flush_all()
        tugas = self._guyub_buat_tugas(baru, 'utama', instruksi, tenggat, petugas_id)
        self._guyub_pindah('didisposisi', 'Dialihkan dari %s ke %s. Alasan: %s'
                           % (lama.instansi_id.name, baru.name, alasan),
                           tugas=tugas, instansi_utama_id=baru.id)
        return True

    # ── Pelaksanaan oleh instansi utama ──

    def action_mulai_tangani(self):
        self._guyub_mulai(('didisposisi',), self._guyub_boleh_laksanakan(),
                          'Penanganan dimulai oleh pelaksana instansi utama.')
        tugas = self._guyub_tugas_utama()
        tugas.sudo().write({'state': 'dikerjakan'})
        self._guyub_pindah('ditangani', tugas=tugas)
        return True

    def action_lapor_hasil(self, hasil=None, foto=None):
        self._guyub_mulai(('ditangani',), self._guyub_boleh_laksanakan(),
                          'Hasil dilaporkan oleh pelaksana instansi utama.')
        hasil = self._guyub_teks(hasil, 'Hasil penanganan')
        foto = self._guyub_foto(foto, wajib=True)
        tugas = self._guyub_tugas_utama()
        tugas.sudo().write({'state': 'selesai', 'hasil': hasil})
        # Hasil ikut dicatat di riwayat agar laporan lama tetap ada bila dikembalikan
        self._guyub_pindah('evaluasi', hasil, tugas=tugas, foto=foto)
        return True

    # ── Evaluasi ──

    def action_selesaikan(self, catatan=None):
        self._guyub_mulai(('evaluasi',), self._guyub_boleh_evaluasi(),
                          'Evaluasi oleh Posko atau Operator pembuat/atasannya di luar pelaksana.')
        self._guyub_pindah('selesai', (catatan or '').strip() or False)
        return True

    def action_kembalikan(self, alasan=None):
        self._guyub_mulai(('evaluasi',), self._guyub_boleh_evaluasi(),
                          'Evaluasi oleh Posko atau Operator pembuat/atasannya di luar pelaksana.')
        alasan = self._guyub_teks(alasan, 'Alasan pengembalian')
        tugas = self._guyub_tugas_utama()
        tugas.sudo().write({'state': 'dikerjakan'})
        self._guyub_pindah('ditangani', alasan, tugas=tugas)
        return True

    # ── Catatan perkembangan ──

    def action_catat_perkembangan(self, catatan=None, foto=None):
        self.ensure_one()
        self.check_access('read')
        user = self.env.user
        if not (self._guyub_posko() or user.has_group('jogja_guyub.group_petugas')
                or user.has_group('jogja_guyub.group_operator')):
            raise AccessError('Pimpinan hanya bisa membaca.')
        if not self.sudo().active or self.state in ('ditolak', 'selesai'):
            raise UserError('Permasalahan yang sudah ditutup tidak bisa ditambah catatan.')
        self._guyub_catat('catatan', self._guyub_teks(catatan, 'Catatan'),
                          foto=self._guyub_foto(foto))
        return True


class Penugasan(models.Model):
    _inherit = 'guyub.penugasan'

    def _guyub_pelaksana(self):
        """Operator instansi yang ditugasi atau atasannya, atau petugas yang ditunjuk."""
        self.ensure_one()
        tugas = self.sudo()
        user = self.env.user
        Masalah = self.env['guyub.masalah']
        if Masalah._guyub_membawahi(tugas.instansi_id):
            return True
        # Petugas yang sudah pindah dari instansi tersebut tidak lagi berwenang
        return tugas.petugas_id == user and Masalah._guyub_di_bawah(tugas.instansi_id) and (
            user.has_group('jogja_guyub.group_petugas')
            or user.has_group('jogja_guyub.group_operator'))

    def _guyub_mulai_tugas(self, status_masalah, boleh, pesan):
        self.ensure_one()
        self.check_access('read')
        if not boleh:
            raise AccessError(pesan)
        masalah = self.masalah_id
        if not masalah.sudo().active or masalah.state not in status_masalah \
                or self.state == 'dibatalkan':
            raise UserError('Tindakan ini tidak berlaku pada status sekarang.')
        masalah.lock_for_update(allow_referencing=True)
        return masalah

    def _guyub_cek_pendukung(self, status):
        if self.peran != 'pendukung':
            raise UserError('Tugas utama mengikuti status permasalahan.')
        if self.state != status:
            raise UserError('Tindakan ini tidak berlaku pada status tugas sekarang.')

    def action_mulai_tugas(self):
        masalah = self._guyub_mulai_tugas(
            BERJALAN + ('evaluasi',), self._guyub_pelaksana(),
            'Status tugas diperbarui oleh pelaksana instansinya.')
        self._guyub_cek_pendukung('ditugaskan')
        self.sudo().write({'state': 'dikerjakan'})
        masalah._guyub_catat('penugasan', 'Tugas pendukung mulai dikerjakan.', tugas=self)
        return True

    def action_selesai_tugas(self, hasil=None, foto=None):
        masalah = self._guyub_mulai_tugas(
            BERJALAN + ('evaluasi',), self._guyub_pelaksana(),
            'Hasil tugas dilaporkan oleh pelaksana instansinya.')
        self._guyub_cek_pendukung('dikerjakan')
        hasil = masalah._guyub_teks(hasil, 'Hasil tugas')
        foto = masalah._guyub_foto(foto)
        self.sudo().write({'state': 'selesai', 'hasil': hasil})
        masalah._guyub_catat('penugasan', hasil, tugas=self, foto=foto)
        return True

    def action_batalkan_tugas(self, alasan=None):
        """Membatalkan tugas pendukung mencabut akses yang diberikan tugas itu."""
        self.ensure_one()
        masalah = self.masalah_id
        masalah.check_access('read')
        masalah = self._guyub_mulai_tugas(
            BERJALAN, masalah._guyub_boleh_verifikasi(),
            'Pendukung dibatalkan oleh verifikator atau Posko.')
        if self.peran != 'pendukung':
            raise UserError('Instansi utama diganti lewat Alihkan.')
        alasan = masalah._guyub_teks(alasan, 'Alasan pembatalan')
        self.sudo().write({'state': 'dibatalkan'})
        masalah._guyub_catat('penugasan', 'Tugas %s dibatalkan. Alasan: %s'
                             % (self.sudo().instansi_id.name, alasan), tugas=self)
        return True

    def action_tunjuk_petugas(self, petugas_id=None):
        self.ensure_one()
        masalah = self.masalah_id
        boleh = masalah._guyub_posko() or masalah._guyub_membawahi(self.sudo().instansi_id)
        masalah = self._guyub_mulai_tugas(
            BERJALAN + ('evaluasi',), boleh,
            'Petugas dipilih oleh Posko atau Operator instansi yang ditugasi.')
        if self.state == 'selesai':
            raise UserError('Tugas sudah selesai.')
        petugas = masalah._guyub_petugas(petugas_id, self.sudo().instansi_id)
        self.sudo().write({'petugas_id': petugas.id})
        masalah._guyub_catat('penugasan', 'Petugas: %s.' % (petugas.name or 'dikosongkan'),
                             tugas=self)
        return True
