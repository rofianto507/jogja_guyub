"""Bantuan tampilan permasalahan: penentu tombol, filter, dan tautan dari giat.

Semua penentu di sini hanya mengatur apa yang tampil. Kewenangan sebenarnya
diperiksa lagi oleh metode alur di masalah_alur.py.
"""
from odoo import api, fields, models

from .masalah_alur import BERJALAN

TERTUTUP = ('ditolak', 'selesai')
TUGAS_AKTIF = ('ditugaskan', 'dikerjakan')
TOMBOL = ('verifikasi', 'disposisi', 'mulai', 'lapor', 'evaluasi', 'pendukung', 'alihkan', 'catat')


class Masalah(models.Model):
    _inherit = 'guyub.masalah'

    foto_laporan_ids = fields.One2many(
        'guyub.masalah.foto', 'masalah_id', string='Foto Laporan',
        domain=[('penugasan_id', '=', False), ('perkembangan_id', '=', False)])
    tenggat_utama = fields.Date('Tenggat', compute='_compute_tenggat')
    lewat_tenggat = fields.Boolean('Lewat Tenggat', compute='_compute_tenggat',
                                   search='_search_lewat_tenggat')
    guyub_tugas_saya = fields.Boolean(compute='_compute_guyub_tugas_saya',
                                      search='_search_guyub_tugas_saya')
    guyub_boleh_verifikasi = fields.Boolean(compute='_compute_guyub_tombol')
    guyub_boleh_disposisi = fields.Boolean(compute='_compute_guyub_tombol')
    guyub_boleh_mulai = fields.Boolean(compute='_compute_guyub_tombol')
    guyub_boleh_lapor = fields.Boolean(compute='_compute_guyub_tombol')
    guyub_boleh_evaluasi = fields.Boolean(compute='_compute_guyub_tombol')
    guyub_boleh_pendukung = fields.Boolean(compute='_compute_guyub_tombol')
    guyub_boleh_alihkan = fields.Boolean(compute='_compute_guyub_tombol')
    guyub_boleh_catat = fields.Boolean(compute='_compute_guyub_tombol')

    @api.onchange('asal')
    def _onchange_asal(self):
        if self.asal != 'giat':
            self.sambang_id = False

    @api.onchange('sambang_id')
    def _onchange_sambang(self):
        if self.sambang_id and not self.desa_id:
            self.desa_id = self.sambang_id.desa_id

    def _guyub_tugas_terlambat(self):
        hari_ini = fields.Date.context_today(self)
        return [('state', 'in', TUGAS_AKTIF), ('tenggat', '<', hari_ini)]

    @api.depends('state', 'penugasan_ids.state', 'penugasan_ids.tenggat', 'penugasan_ids.peran')
    def _compute_tenggat(self):
        hari_ini = fields.Date.context_today(self)
        for rec in self:
            tugas = rec.penugasan_ids.filtered(lambda t: t.state != 'dibatalkan')
            rec.tenggat_utama = tugas.filtered(lambda t: t.peran == 'utama')[:1].tenggat
            rec.lewat_tenggat = rec.state in BERJALAN and any(
                t.state in TUGAS_AKTIF and t.tenggat and t.tenggat < hari_ini for t in tugas)

    def _search_lewat_tenggat(self, operator, value):
        if operator != 'in':
            return NotImplemented
        syarat = ['&', ('state', 'in', BERJALAN),
                  ('penugasan_ids', 'any', self._guyub_tugas_terlambat())]
        return syarat if True in value else ['!'] + syarat

    def _guyub_domain_tugas(self):
        """Penugasan aktif milik pengguna: akunnya, atau instansinya sesuai perannya."""
        user = self.env.user
        instansi = user.guyub_instansi_id.id
        if not instansi:
            return [('id', '=', 0)]
        operator = user.has_group('jogja_guyub.group_operator')
        return ['&', ('state', 'in', TUGAS_AKTIF),
                '|', ('petugas_id', '=', user.id),
                ('instansi_id', 'child_of' if operator else '=', instansi)]

    @api.depends_context('uid')
    def _compute_guyub_tugas_saya(self):
        milik = set(self._origin.filtered_domain(
            self._search_guyub_tugas_saya('in', {True})).ids)
        for rec in self:
            rec.guyub_tugas_saya = rec._origin.id in milik

    def _search_guyub_tugas_saya(self, operator, value):
        if operator != 'in':
            return NotImplemented
        syarat = ['&', ('state', 'in', BERJALAN + ('evaluasi',)),
                  ('penugasan_ids', 'any', self._guyub_domain_tugas())]
        return syarat if True in value else ['!'] + syarat

    @api.depends('state', 'instansi_id', 'instansi_utama_id', 'penugasan_ids.state',
                 'penugasan_ids.petugas_id')
    @api.depends_context('uid')
    def _compute_guyub_tombol(self):
        user = self.env.user
        pelaku = self._guyub_posko() or user.has_group('jogja_guyub.group_petugas') \
            or user.has_group('jogja_guyub.group_operator')
        for rec in self:
            nilai = dict.fromkeys(TOMBOL, False)
            asli = rec._origin
            if asli and asli.sudo().active:
                state = asli.state
                if state in ('baru', 'terverifikasi') + BERJALAN:
                    verif = asli._guyub_boleh_verifikasi()
                    nilai['verifikasi'] = verif and state == 'baru'
                    nilai['disposisi'] = verif and state == 'terverifikasi'
                    nilai['pendukung'] = verif and state in BERJALAN
                if state in BERJALAN:
                    laksana = asli._guyub_boleh_laksanakan()
                    nilai['mulai'] = laksana and state == 'didisposisi'
                    nilai['lapor'] = laksana and state == 'ditangani'
                    nilai['alihkan'] = asli._guyub_posko()
                if state == 'evaluasi':
                    nilai['evaluasi'] = asli._guyub_boleh_evaluasi()
                nilai['catat'] = pelaku and state not in TERTUTUP
            for nama, isi in nilai.items():
                rec['guyub_boleh_%s' % nama] = isi

    def action_guyub_dialog(self):
        """Buka dialog isian untuk satu tindakan alur."""
        self.ensure_one()
        return self.env['guyub.masalah.aksi']._guyub_buka(
            self.env.context.get('guyub_aksi'), self)


class Penugasan(models.Model):
    _inherit = 'guyub.penugasan'

    judul_masalah = fields.Char(related='masalah_id.judul', string='Judul')
    status_masalah = fields.Selection(related='masalah_id.state', string='Status Permasalahan')
    guyub_boleh_mulai = fields.Boolean(compute='_compute_guyub_tombol')
    guyub_boleh_selesai = fields.Boolean(compute='_compute_guyub_tombol')
    guyub_boleh_batal = fields.Boolean(compute='_compute_guyub_tombol')
    guyub_boleh_tunjuk = fields.Boolean(compute='_compute_guyub_tombol')

    @api.depends('state', 'peran', 'petugas_id', 'masalah_id.state')
    @api.depends_context('uid')
    def _compute_guyub_tombol(self):
        for rec in self:
            tugas, nilai = rec._origin, dict.fromkeys(('mulai', 'selesai', 'batal', 'tunjuk'), False)
            masalah = tugas.masalah_id
            if tugas and masalah.sudo().active and tugas.state != 'dibatalkan' \
                    and masalah.state in BERJALAN + ('evaluasi',):
                pendukung = tugas.peran == 'pendukung'
                if pendukung and tugas.state in TUGAS_AKTIF and tugas._guyub_pelaksana():
                    nilai['mulai'] = tugas.state == 'ditugaskan'
                    nilai['selesai'] = tugas.state == 'dikerjakan'
                if pendukung and masalah.state in BERJALAN:
                    nilai['batal'] = masalah._guyub_boleh_verifikasi()
                if tugas.state != 'selesai':
                    nilai['tunjuk'] = masalah._guyub_posko() \
                        or masalah._guyub_membawahi(tugas.instansi_id)
            for nama, isi in nilai.items():
                rec['guyub_boleh_%s' % nama] = isi

    def action_guyub_dialog(self):
        self.ensure_one()
        return self.env['guyub.masalah.aksi']._guyub_buka(
            self.env.context.get('guyub_aksi'), self.masalah_id, self)


class Sambang(models.Model):
    _inherit = 'guyub.sambang'

    # Daftar mengikuti record rule permasalahan; akses giat tidak membuka masalahnya
    masalah_ids = fields.One2many(
        'guyub.masalah', 'sambang_id', string='Permasalahan',
        groups='jogja_guyub.group_petugas,jogja_guyub.group_operator,jogja_guyub.group_pimpinan,'
               'jogja_guyub.group_posko,jogja_guyub.group_admin')
    guyub_boleh_catat_masalah = fields.Boolean(compute='_compute_guyub_boleh_catat_masalah')

    @api.depends('petugas_id')
    @api.depends_context('uid')
    def _compute_guyub_boleh_catat_masalah(self):
        boleh = self.env['guyub.masalah'].has_access('create')
        for rec in self:
            rec.guyub_boleh_catat_masalah = bool(
                boleh and rec._origin and rec._origin.petugas_id.id == self.env.uid)

    def action_guyub_catat_masalah(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': 'Catat Permasalahan',
            'res_model': 'guyub.masalah',
            'view_mode': 'form',
            'views': [(False, 'form')],
            'context': {'default_sambang_id': self.id, 'default_asal': 'giat',
                        'default_desa_id': self.desa_id.id},
        }
