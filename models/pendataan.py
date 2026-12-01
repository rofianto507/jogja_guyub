from odoo import api, fields, models
from odoo.exceptions import AccessError, ValidationError


class Pendataan(models.AbstractModel):
    """Dasar semua data hasil pendataan.

    Pendata dan instansinya menentukan cakupan akses, jadi diisi server dan
    hanya Administrator yang boleh mengubahnya. Siapa yang boleh membaca atau
    mengubah baris diatur record rule di security/rules.xml.
    """
    _name = 'guyub.pendataan'
    _description = 'Dasar Data Pendataan'

    petugas_id = fields.Many2one('res.users', string='Didata Oleh', required=True, index=True,
                                 ondelete='restrict', copy=False,
                                 default=lambda self: self.env.user)
    instansi_id = fields.Many2one('guyub.instansi', string='Instansi Pendata', index=True,
                                  ondelete='restrict', copy=False,
                                  default=lambda self: self.env.user.guyub_instansi_id)
    # Data tercatat tidak dihapus, hanya diarsipkan
    active = fields.Boolean('Aktif', default=True)
    # Hanya untuk tampilan; penolakan sebenarnya ada pada record rule dan create/write
    guyub_bisa_ubah = fields.Boolean(compute='_compute_guyub_bisa_ubah')
    guyub_admin = fields.Boolean(compute='_compute_guyub_admin')

    @api.depends('petugas_id', 'instansi_id')
    @api.depends_context('uid')
    def _compute_guyub_bisa_ubah(self):
        for rec in self:
            tersimpan = rec._origin
            rec.guyub_bisa_ubah = not tersimpan or tersimpan.has_access('write')

    @api.depends_context('uid')
    def _compute_guyub_admin(self):
        self.guyub_admin = self._guyub_admin()

    def _guyub_admin(self):
        return self.env.su or self.env.user.has_group('jogja_guyub.group_admin')

    def _guyub_boleh_arsip(self):
        return self._guyub_admin()

    @api.model_create_multi
    def create(self, vals_list):
        if not self._guyub_admin():
            milik = {'petugas_id': self.env.uid,
                     'instansi_id': self.env.user.guyub_instansi_id.id}
            vals_list = [dict(vals) for vals in vals_list]
            for vals in vals_list:
                if any(vals.get(kolom, nilai) != nilai for kolom, nilai in milik.items()):
                    raise AccessError('Pendata dan instansinya diisi otomatis dan tidak boleh diganti.')
                if not vals.get('active', True):
                    raise AccessError('Data baru tidak boleh langsung diarsipkan.')
                # Diisi eksplisit agar nilai default_* dari context tidak dipakai
                vals.update(milik, active=True)
        records = super().create(vals_list)
        # Diperiksa pada record karena sambang bisa datang dari default_sambang_id di context
        records._guyub_cek_sambang()
        return records

    def write(self, vals):
        if not self._guyub_admin():
            for kolom in ('petugas_id', 'instansi_id'):
                if kolom in vals and any(rec[kolom].id != vals[kolom] for rec in self):
                    raise AccessError('Pendata dan instansinya tidak boleh diganti.')
        if 'active' in vals and not self._guyub_boleh_arsip():
            raise AccessError('Anda tidak berwenang mengarsipkan data ini.')
        sambang_lama = {rec.id: rec.sambang_id.id for rec in self.sudo()} \
            if 'sambang_id' in self._fields and 'sambang_id' in vals else None
        hasil = super().write(vals)
        # Odoo memeriksa record rule sebelum write; periksa lagi sesudahnya
        self.check_access('write')
        if sambang_lama is not None:
            self.sudo(False).filtered(
                lambda rec: rec.sudo().sambang_id.id != sambang_lama[rec.id])._guyub_cek_sambang()
        return hasil

    def _guyub_cek_sambang(self):
        """Data hanya boleh ditautkan ke sambang yang dibuat pengguna itu sendiri."""
        if 'sambang_id' not in self._fields or self._guyub_admin():
            return
        for sambang in self.sudo().mapped('sambang_id'):
            if sambang.petugas_id.id != self.env.uid:
                raise AccessError('Data hanya bisa ditautkan ke sambang buatan Anda sendiri.')


class Koordinat(models.AbstractModel):
    _name = 'guyub.koordinat'
    _description = 'Titik Koordinat'

    # Opsional; 0 berarti belum diisi
    latitude = fields.Float('Lintang', digits=(10, 7))
    longitude = fields.Float('Bujur', digits=(10, 7))

    @api.constrains('latitude', 'longitude')
    def _check_koordinat(self):
        for rec in self:
            if not (-90 <= rec.latitude <= 90 and -180 <= rec.longitude <= 180):
                raise ValidationError('Koordinat di luar rentang yang sah.')
