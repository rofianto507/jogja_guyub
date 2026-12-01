from odoo import fields, models


class Keahlian(models.Model):
    """Satu daftar baku agar pencari kerja, kebutuhan usaha, dan pelatihan bisa dicocokkan."""
    _name = 'guyub.keahlian'
    _description = 'Keahlian'
    _order = 'name'

    name = fields.Char('Keahlian', required=True)
    active = fields.Boolean('Aktif', default=True)

    _name_unik = models.Constraint('unique(name)', 'Keahlian sudah ada.')
