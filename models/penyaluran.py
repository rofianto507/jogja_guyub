"""Penyaluran pencari kerja ke kebutuhan tenaga kerja.

Status penyaluran hanya berubah lewat metode di berkas ini. Status Terpenuhi pada
kebutuhan diisi otomatis dari jumlah yang diterima.
"""
from dateutil.relativedelta import relativedelta

from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError

from .pelatihan import GRUP_PESERTA

STATUS_PENYALURAN = [('diusulkan', 'Diusulkan'), ('diterima', 'Diterima'),
                     ('tidak_diterima', 'Tidak Diterima'), ('dibatalkan', 'Dibatalkan')]


def _teks(nilai):
    return nilai.strip() if isinstance(nilai, str) else ''


class Penyaluran(models.Model):
    _name = 'guyub.penyaluran'
    _description = 'Penyaluran Tenaga Kerja'
    _inherit = ['guyub.poliran.dasar']
    _order = 'id desc'
    _rec_name = 'pencari_id'

    kebutuhan_id = fields.Many2one('guyub.kebutuhan.kerja', string='Kebutuhan', required=True,
                                   index=True, ondelete='restrict')
    pencari_id = fields.Many2one('guyub.pencari.kerja', string='Pencari Kerja', required=True,
                                 index=True, ondelete='restrict')
    state = fields.Selection(STATUS_PENYALURAN, string='Status', required=True, default='diusulkan',
                             index=True)
    pengusul_id = fields.Many2one('res.users', string='Diusulkan Oleh', ondelete='restrict')
    tanggal_usul = fields.Datetime('Waktu Usulan')
    pemutus_id = fields.Many2one('res.users', string='Diputuskan Oleh', ondelete='restrict')
    tanggal_putus = fields.Datetime('Waktu Keputusan')
    alasan = fields.Text('Keterangan')

    _usulan_sekali = models.UniqueIndex(
        "(kebutuhan_id, pencari_id) WHERE state IN ('diusulkan', 'diterima')",
        'Pencari kerja ini sudah diusulkan pada kebutuhan tersebut.')
    _satu_diterima = models.UniqueIndex(
        "(pencari_id) WHERE state = 'diterima'",
        'Satu orang hanya boleh punya satu status Diterima yang aktif.')

    def _guyub_putuskan(self, state, alasan=False):
        self.sudo().write({'state': state, 'alasan': alasan or False,
                           'pemutus_id': self.env.uid, 'tanggal_putus': fields.Datetime.now()})

    def _guyub_mulai_aksi(self, status):
        self.ensure_one()
        self.check_access('read')
        self._guyub_cek_pengelola()
        if self.state not in status:
            raise UserError('Tindakan ini tidak berlaku pada status sekarang.')
        self._guyub_kunci(self.kebutuhan_id)

    def action_terima(self):
        self._guyub_mulai_aksi(('diusulkan',))
        butuh, pencari = self.kebutuhan_id.sudo(), self.sudo().pencari_id
        self._guyub_kunci(pencari)
        butuh._guyub_cek_menerima()
        self._guyub_cek_layak(pencari)
        if pencari.penyaluran_ids.filtered(lambda p: p.state == 'diterima'):
            raise UserError('%s sudah berstatus Diterima di tempat lain.' % pencari.name)
        if butuh._guyub_diterima() >= butuh.jumlah:
            raise UserError('Kuota kebutuhan ini sudah penuh.')
        self._guyub_putuskan('diterima')
        pencari.penyaluran_ids.filtered(lambda p: p.state == 'diusulkan')._guyub_putuskan(
            'dibatalkan', 'Otomatis: sudah diterima di kebutuhan lain.')
        butuh._guyub_selaraskan()
        return True

    def action_tidak_diterima(self, alasan=None):
        self._guyub_mulai_aksi(('diusulkan',))
        self._guyub_putuskan('tidak_diterima', _teks(alasan))
        return True

    def action_batalkan(self, alasan=None):
        """Salah catat atau berhenti bekerja; kuota terbuka kembali."""
        self._guyub_mulai_aksi(('diusulkan', 'diterima'))
        alasan = _teks(alasan)
        if not alasan:
            raise UserError('Alasan pembatalan wajib diisi.')
        self._guyub_putuskan('dibatalkan', alasan)
        self.kebutuhan_id.sudo()._guyub_selaraskan()
        return True


class KebutuhanKerja(models.Model):
    _name = 'guyub.kebutuhan.kerja'
    _inherit = ['guyub.kebutuhan.kerja', 'guyub.poliran.dasar']

    penyaluran_ids = fields.One2many('guyub.penyaluran', 'kebutuhan_id', string='Penyaluran',
                                     groups=GRUP_PESERTA)

    def _guyub_diterima(self):
        return self.env['guyub.penyaluran'].sudo().search_count(
            [('kebutuhan_id', '=', self.id), ('state', '=', 'diterima')])

    def _guyub_selaraskan(self):
        """Samakan status dengan jumlah diterima, lalu batalkan usulan yang tidak bisa lanjut."""
        for rec in self.sudo():
            diterima = rec._guyub_diterima()
            if diterima > rec.jumlah:
                raise ValidationError('Jumlah dibutuhkan tidak boleh di bawah yang sudah diterima.')
            if rec.state != 'ditutup':
                tujuan = 'terpenuhi' if diterima >= rec.jumlah else 'dibuka'
                if rec.state != tujuan:
                    rec.state = tujuan
            if rec.state in ('terpenuhi', 'ditutup'):
                rec.penyaluran_ids.filtered(lambda p: p.state == 'diusulkan')._guyub_putuskan(
                    'dibatalkan', 'Otomatis: kuota kebutuhan sudah terpenuhi.'
                    if rec.state == 'terpenuhi' else 'Otomatis: kebutuhan ditutup.')

    @api.model_create_multi
    def create(self, vals_list):
        if not self.env.su and any(v.get('state') == 'terpenuhi' for v in vals_list):
            raise AccessError('Status Terpenuhi diisi otomatis.')
        records = super().create(vals_list)
        # Menangkap nilai default_state dari context
        if not self.env.su and any(rec.state == 'terpenuhi' for rec in records):
            raise AccessError('Status Terpenuhi diisi otomatis.')
        return records

    def write(self, vals):
        if not self.env.su and 'state' in vals:
            for rec in self:
                if vals['state'] == 'terpenuhi' and rec.state != 'terpenuhi':
                    raise AccessError('Status Terpenuhi diisi otomatis.')
                if vals['state'] == 'dibuka' and rec._guyub_diterima() >= vals.get('jumlah',
                                                                                  rec.jumlah):
                    raise UserError('Kuota masih penuh. Tambah jumlah dibutuhkan lebih dulu.')
        if 'usaha_id' in vals and any(
                rec.usaha_id.id != vals['usaha_id'] and rec.sudo().penyaluran_ids for rec in self):
            raise UserError('Usaha tidak bisa diganti karena sudah ada riwayat penyaluran.')
        hasil = super().write(vals)
        if {'jumlah', 'state'} & vals.keys():
            self._guyub_selaraskan()
        return hasil

    # ── Pengusulan kandidat ──

    def _guyub_cek_menerima(self):
        self.ensure_one()
        hari_ini = fields.Date.context_today(self)
        if self.state != 'dibuka' or not self.active or not self.usaha_id.active \
                or (self.batas_waktu and self.batas_waktu < hari_ini):
            raise UserError('Kebutuhan ini sedang tidak menerima kandidat.')

    def _guyub_ketidakcocokan(self, pencari):
        """Alasan seorang pencari kerja tidak memenuhi syarat; daftar kosong berarti cocok."""
        self.ensure_one()
        alasan = []
        kurang = self.keahlian_ids - pencari.keahlian_ids
        if kurang:
            alasan.append('belum punya keahlian %s' % ', '.join(kurang.mapped('name')))
        # Kunci pendidikan berawalan angka, jadi urutan teksnya sama dengan urutan jenjang
        if self.pendidikan_min and (pencari.pendidikan or '') < self.pendidikan_min:
            alasan.append('pendidikan di bawah syarat')
        if (self.usia_min and pencari.usia < self.usia_min) \
                or (self.usia_max and pencari.usia > self.usia_max):
            alasan.append('usia di luar rentang')
        return alasan

    def action_usulkan(self, pencari_ids=None):
        self.ensure_one()
        self.check_access('read')
        self._guyub_cek_pengelola()
        self._guyub_kunci(self)
        butuh = self.sudo()
        butuh._guyub_cek_menerima()
        pencari = self._guyub_pencari(pencari_ids)
        for satu in pencari:
            alasan = butuh._guyub_ketidakcocokan(satu)
            if alasan:
                raise UserError('%s: %s.' % (satu.name, '; '.join(alasan)))
            if satu.penyaluran_ids.filtered(lambda p: p.state == 'diterima'):
                raise UserError('%s sudah berstatus Diterima.' % satu.name)
            if satu.penyaluran_ids.filtered(
                    lambda p: p.kebutuhan_id == butuh and p.state == 'diusulkan'):
                raise UserError('%s sudah diusulkan pada kebutuhan ini.' % satu.name)
        self.env['guyub.penyaluran'].sudo().create([{
            'kebutuhan_id': self.id, 'pencari_id': satu.id, 'state': 'diusulkan',
            'pengusul_id': self.env.uid, 'tanggal_usul': fields.Datetime.now(),
            'pemutus_id': False, 'tanggal_putus': False, 'alasan': False,
        } for satu in pencari])
        return True


class PencariKerja(models.Model):
    _inherit = 'guyub.pencari.kerja'

    peserta_ids = fields.One2many('guyub.peserta', 'pencari_id', string='Pelatihan',
                                  groups=GRUP_PESERTA)
    penyaluran_ids = fields.One2many('guyub.penyaluran', 'pencari_id', string='Penyaluran',
                                     groups=GRUP_PESERTA)
