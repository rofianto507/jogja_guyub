from odoo import fields, models


class Kiriman(models.Model):
    """Catatan kiriman aplikasi lapangan.

    Saat sinyal buruk, jawaban server bisa hilang padahal data sudah tersimpan. Kunci unik
    dari ponsel membuat kirim ulang mengembalikan hasil lama, bukan membuat data kedua.
    Hanya diakses server dengan sudo.
    """
    _name = 'guyub.kiriman'
    _description = 'Kiriman Aplikasi Lapangan'

    user_id = fields.Many2one('res.users', required=True, index=True, ondelete='cascade')
    kunci = fields.Char(required=True)
    rute = fields.Char(required=True)
    hasil_id = fields.Integer()

    _kunci_unik = models.Constraint('unique(user_id, kunci)', 'Kiriman ini sedang diproses.')
