"""Wilayah administratif D.I. Yogyakarta.

Wilayah sengaja netral: tidak menunjuk satuan Polri, TNI, atau Pemda mana pun.
Hubungan instansi dengan wilayah dicatat pada guyub.instansi (wilayah binaan).
"""
from odoo import api, fields, models


class Kabupaten(models.Model):
    _name = 'guyub.kabupaten'
    _description = 'Kabupaten/Kota'
    _order = 'code'

    code = fields.Char('Kode', required=True, size=4)
    name = fields.Char('Nama', required=True)
    type = fields.Selection([('KABUPATEN', 'Kabupaten'), ('KOTA', 'Kota')], string='Tipe', required=True)
    geometry = fields.Text('GeoJSON Batas Wilayah', prefetch=False)
    kecamatan_ids = fields.One2many('guyub.kecamatan', 'kabupaten_id', string='Kapanewon/Kemantren')

    _code_unik = models.Constraint('unique(code)', 'Kode kabupaten/kota sudah dipakai.')


class Kecamatan(models.Model):
    _name = 'guyub.kecamatan'
    _description = 'Kapanewon/Kemantren'
    _order = 'code'

    code = fields.Char('Kode', required=True, size=6)
    name = fields.Char('Nama', required=True)
    kabupaten_id = fields.Many2one('guyub.kabupaten', string='Kabupaten/Kota', required=True,
                                   ondelete='restrict', index=True)
    # Di DIY: Kota memakai Kemantren, Kabupaten memakai Kapanewon
    type = fields.Selection([('KAPANEWON', 'Kapanewon'), ('KEMANTREN', 'Kemantren')], string='Tipe',
                            compute='_compute_type', store=True)
    geometry = fields.Text('GeoJSON Batas Wilayah', prefetch=False)
    desa_ids = fields.One2many('guyub.desa', 'kecamatan_id', string='Kalurahan/Kelurahan')

    _code_unik = models.Constraint('unique(code)', 'Kode kapanewon/kemantren sudah dipakai.')

    @api.depends('kabupaten_id.type')
    def _compute_type(self):
        for rec in self:
            rec.type = 'KEMANTREN' if rec.kabupaten_id.type == 'KOTA' else 'KAPANEWON'


class Desa(models.Model):
    _name = 'guyub.desa'
    _description = 'Kalurahan/Kelurahan'
    _order = 'code'
    _rec_names_search = ['name', 'kecamatan_id.name']

    code = fields.Char('Kode', required=True, size=10)
    name = fields.Char('Nama', required=True)
    type = fields.Selection([('KALURAHAN', 'Kalurahan'), ('KELURAHAN', 'Kelurahan')], string='Tipe',
                            required=True)
    kecamatan_id = fields.Many2one('guyub.kecamatan', string='Kapanewon/Kemantren', required=True,
                                   ondelete='restrict', index=True)
    kabupaten_id = fields.Many2one(related='kecamatan_id.kabupaten_id', string='Kabupaten/Kota',
                                   store=True, index=True)
    geometry = fields.Text('GeoJSON Batas Wilayah', prefetch=False)

    _code_unik = models.Constraint('unique(code)', 'Kode kalurahan/kelurahan sudah dipakai.')

    @api.depends('name', 'kecamatan_id.name')
    def _compute_display_name(self):
        for rec in self:
            rec.display_name = '%s (%s)' % (rec.name, rec.kecamatan_id.name)
