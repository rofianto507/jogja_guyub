from odoo import api, fields, models
from odoo.exceptions import ValidationError

PILAR = [
    ('POLRI', 'Polri'),
    ('TNI', 'TNI'),
    ('PEMDA', 'Pemerintah Daerah'),
]
# Urut dari yang tertinggi
TINGKAT = [
    ('DIY', 'Tingkat DIY'),
    ('KABUPATEN', 'Tingkat Kabupaten/Kota'),
    ('KECAMATAN', 'Tingkat Kapanewon/Kemantren'),
    ('KALURAHAN', 'Tingkat Kalurahan/Kelurahan'),
]
# Makin kecil angkanya, makin tinggi tingkatnya
URUTAN_TINGKAT = {kode: urutan for urutan, (kode, _label) in enumerate(TINGKAT)}
# Kolom wilayah binaan yang berlaku untuk tiap tingkat (tingkat DIY mencakup seluruh DIY)
KOLOM_WILAYAH = {
    'KABUPATEN': 'kabupaten_ids',
    'KECAMATAN': 'kecamatan_ids',
    'KALURAHAN': 'desa_ids',
}


class Instansi(models.Model):
    _name = 'guyub.instansi'
    _description = 'Instansi Tiga Pilar'
    _parent_name = 'parent_id'
    _parent_store = True
    _order = 'pilar, name'

    name = fields.Char('Nama Instansi', required=True)
    # Instansi yang sudah dipakai cukup diarsipkan
    active = fields.Boolean('Aktif', default=True)
    pilar = fields.Selection(PILAR, string='Pilar', required=True, index=True)
    tingkat = fields.Selection(TINGKAT, string='Tingkat', required=True)
    parent_id = fields.Many2one('guyub.instansi', string='Instansi Atasan', index=True,
                                ondelete='restrict')
    parent_path = fields.Char(index=True)
    child_ids = fields.One2many('guyub.instansi', 'parent_id', string='Instansi Bawahan')

    kabupaten_ids = fields.Many2many('guyub.kabupaten', 'guyub_instansi_kabupaten_rel',
                                     'instansi_id', 'kabupaten_id', string='Kabupaten/Kota Binaan')
    kecamatan_ids = fields.Many2many('guyub.kecamatan', 'guyub_instansi_kecamatan_rel',
                                     'instansi_id', 'kecamatan_id', string='Kapanewon/Kemantren Binaan')
    desa_ids = fields.Many2many('guyub.desa', 'guyub_instansi_desa_rel',
                                'instansi_id', 'desa_id', string='Kalurahan/Kelurahan Binaan')
    wilayah_ringkas = fields.Char('Wilayah Binaan', compute='_compute_wilayah_ringkas')

    _name_unik = models.Constraint('unique(name)', 'Nama instansi sudah dipakai.')

    @api.depends('tingkat', 'kabupaten_ids.name', 'kecamatan_ids.name', 'desa_ids.name')
    def _compute_wilayah_ringkas(self):
        for rec in self:
            if rec.tingkat == 'DIY':
                rec.wilayah_ringkas = 'Seluruh DIY'
                continue
            kolom = KOLOM_WILAYAH.get(rec.tingkat)
            rec.wilayah_ringkas = ', '.join(rec[kolom].mapped('name')) if kolom else ''

    @api.onchange('tingkat')
    def _onchange_tingkat(self):
        berlaku = KOLOM_WILAYAH.get(self.tingkat)
        for kolom in KOLOM_WILAYAH.values():
            if kolom != berlaku:
                self[kolom] = False

    # Record rule memakai pilar dan susunan instansi, sedangkan hasilnya disimpan di cache
    @api.model_create_multi
    def create(self, vals_list):
        records = super().create(vals_list)
        self.env.registry.clear_cache()
        return records

    def write(self, vals):
        hasil = super().write(vals)
        if {'pilar', 'parent_id'} & vals.keys():
            self.env.registry.clear_cache()
        return hasil

    @api.constrains('pilar')
    def _check_pilar_pengguna(self):
        self.env['res.users'].sudo().search(
            [('guyub_instansi_id', 'in', self.ids)])._guyub_cek_peran()

    @api.constrains('parent_id', 'pilar', 'tingkat')
    def _check_atasan(self):
        if self._has_cycle():
            raise ValidationError('Susunan instansi tidak boleh berputar.')
        # Bawahan ikut diperiksa karena pilar atau tingkat atasannya bisa berubah
        for rec in self | self.with_context(active_test=False).child_ids:
            atasan = rec.parent_id
            if not atasan:
                continue
            if atasan.pilar != rec.pilar:
                raise ValidationError('%s: instansi atasan harus berada pada pilar yang sama.' % rec.name)
            if URUTAN_TINGKAT[atasan.tingkat] > URUTAN_TINGKAT[rec.tingkat]:
                raise ValidationError('%s: tingkat instansi atasan tidak boleh lebih rendah.' % rec.name)

    @api.constrains('tingkat', 'kabupaten_ids', 'kecamatan_ids', 'desa_ids')
    def _check_wilayah_sesuai_tingkat(self):
        for rec in self:
            berlaku = KOLOM_WILAYAH.get(rec.tingkat)
            if any(rec[kolom] for kolom in KOLOM_WILAYAH.values() if kolom != berlaku):
                raise ValidationError('%s: wilayah binaan harus sesuai tingkat instansi.' % rec.name)
