"""Pemberi kerja dan kebutuhan tenaga kerjanya."""
from odoo import fields, models

from .pencari_kerja import PENDIDIKAN


class Usaha(models.Model):
    _name = 'guyub.usaha'
    _description = 'Usaha/Pemberi Kerja'
    _inherit = ['guyub.pendataan', 'guyub.koordinat']
    _order = 'name'

    name = fields.Char('Nama Usaha', required=True)
    jenis = fields.Selection(
        [('umkm', 'UMKM'), ('pabrik', 'Pabrik'), ('perusahaan', 'Perusahaan'), ('lainnya', 'Lainnya')],
        string='Jenis', required=True, index=True)
    bidang = fields.Char('Bidang Usaha')
    desa_id = fields.Many2one('guyub.desa', string='Kalurahan/Kelurahan', required=True,
                              index=True, ondelete='restrict')
    alamat = fields.Char('Alamat')
    narahubung = fields.Char('Narahubung')
    kontak = fields.Char('Kontak')
    sambang_id = fields.Many2one('guyub.sambang', string='Sambang', index=True, ondelete='restrict',
                                 copy=False)
    kebutuhan_ids = fields.One2many('guyub.kebutuhan.kerja', 'usaha_id',
                                    string='Kebutuhan Tenaga Kerja')

    def action_guyub_tambah_kebutuhan(self):
        """Kebutuhan bisa ditambahkan pada usaha yang didata orang lain."""
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': 'Tambah Kebutuhan Tenaga Kerja',
            'res_model': 'guyub.kebutuhan.kerja',
            'view_mode': 'form',
            'views': [(False, 'form')],
            'target': 'new',
            'context': {'default_usaha_id': self.id},
        }

    def _guyub_boleh_arsip(self):
        return super()._guyub_boleh_arsip() or self.env.user.has_group('jogja_guyub.group_poliran')


class KebutuhanKerja(models.Model):
    _name = 'guyub.kebutuhan.kerja'
    _description = 'Kebutuhan Tenaga Kerja'
    _inherit = ['guyub.pendataan']
    _rec_name = 'posisi'
    _order = 'id desc'

    usaha_id = fields.Many2one('guyub.usaha', string='Usaha', required=True, index=True,
                               ondelete='restrict')
    desa_id = fields.Many2one(related='usaha_id.desa_id', string='Kalurahan/Kelurahan',
                              store=True, index=True)
    posisi = fields.Char('Posisi', required=True)
    jumlah = fields.Integer('Jumlah Dibutuhkan', required=True, default=1)
    keahlian_ids = fields.Many2many(
        'guyub.keahlian', 'guyub_kebutuhan_keahlian_rel', 'kebutuhan_id', 'keahlian_id',
        string='Keahlian Dibutuhkan')
    pendidikan_min = fields.Selection(PENDIDIKAN, string='Pendidikan Minimal')
    # 0 berarti tidak dibatasi
    usia_min = fields.Integer('Usia Minimal')
    usia_max = fields.Integer('Usia Maksimal')
    batas_waktu = fields.Date('Batas Waktu')
    state = fields.Selection(
        [('dibuka', 'Dibuka'), ('terpenuhi', 'Terpenuhi'), ('ditutup', 'Ditutup')],
        string='Status', required=True, default='dibuka', index=True)

    _jumlah_positif = models.Constraint('CHECK(jumlah > 0)', 'Jumlah dibutuhkan minimal 1.')
    _rentang_usia = models.Constraint(
        'CHECK(usia_min >= 0 AND usia_max >= 0 AND (usia_max = 0 OR usia_max >= usia_min))',
        'Rentang usia tidak sah.')

    def _guyub_boleh_arsip(self):
        return super()._guyub_boleh_arsip() or self.env.user.has_group('jogja_guyub.group_poliran')
