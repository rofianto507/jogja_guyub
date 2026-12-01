"""Giat lapangan: Sambang (Polri) dan Komsos (Babinsa).

Nama teknis tetap guyub.sambang; yang berubah hanya istilah di layar.
"""
from odoo import api, fields, models
from odoo.exceptions import AccessError, ValidationError

# Pilar yang mencatat giat, beserta sebutan kegiatannya
JENIS_PILAR = {'POLRI': 'sambang', 'TNI': 'komsos'}
KLASIFIKASI = [('biasa', 'Biasa'), ('rahasia', 'Rahasia')]


class Sambang(models.Model):
    _name = 'guyub.sambang'
    _description = 'Giat Lapangan'
    _inherit = ['guyub.pendataan', 'guyub.koordinat']
    _order = 'tanggal desc, id desc'

    # Nomor netral: nama ini tampil di relasi, jadi tidak boleh memuat isi sambang
    name = fields.Char('Nomor', required=True, readonly=True, copy=False, default='Baru')
    instansi_id = fields.Many2one(required=True)
    # Ditentukan pilar pembuat, jadi tidak bisa salah pilih
    jenis = fields.Selection([('sambang', 'Sambang'), ('komsos', 'Komsos')], string='Jenis Kegiatan',
                             compute='_compute_jenis', store=True, index=True)
    tanggal = fields.Date('Tanggal', required=True, default=fields.Date.context_today, index=True)
    desa_id = fields.Many2one('guyub.desa', string='Kalurahan/Kelurahan', required=True,
                              index=True, ondelete='restrict',
                              default=lambda self: self._guyub_desa_awal())
    peserta_instansi_ids = fields.Many2many(
        'guyub.instansi', 'guyub_sambang_instansi_rel', 'sambang_id', 'instansi_id',
        string='Instansi Peserta')
    peserta_user_ids = fields.Many2many(
        'res.users', 'guyub_sambang_user_rel', 'sambang_id', 'user_id', string='Akun Peserta')
    uraian = fields.Text('Uraian Kegiatan', required=True)
    aspirasi = fields.Text('Aspirasi Warga')
    klasifikasi = fields.Selection(KLASIFIKASI, string='Klasifikasi', required=True,
                                   default='biasa', index=True)
    foto_ids = fields.One2many('guyub.sambang.foto', 'sambang_id', string='Foto')
    usaha_ids = fields.One2many('guyub.usaha', 'sambang_id', string='Usaha Didata')
    # Data pribadi: daftar mengikuti record rule, peran lain hanya melihat jumlahnya
    pencari_kerja_ids = fields.One2many(
        'guyub.pencari.kerja', 'sambang_id', string='Pencari Kerja Didata',
        groups='jogja_guyub.group_petugas,jogja_guyub.group_operator,'
               'jogja_guyub.group_poliran,jogja_guyub.group_admin')
    jumlah_pencari_kerja = fields.Integer('Jumlah Pencari Kerja Didata',
                                          compute='_compute_jumlah_pencari_kerja', compute_sudo=True)

    guyub_bisa_klasifikasi = fields.Boolean(compute='_compute_guyub_bisa_klasifikasi')

    @api.depends('petugas_id', 'instansi_id')
    @api.depends_context('uid')
    def _compute_guyub_bisa_ubah(self):
        super()._compute_guyub_bisa_ubah()
        for rec in self:
            # Operator dan Posko punya hak tulis, tetapi hanya untuk klasifikasi
            if rec._origin and not rec._guyub_admin():
                rec.guyub_bisa_ubah = rec.guyub_bisa_ubah \
                    and rec._origin.petugas_id.id == self.env.uid

    @api.depends('instansi_id')
    @api.depends_context('uid')
    def _compute_guyub_bisa_klasifikasi(self):
        for rec in self:
            tersimpan = rec._origin
            rec.guyub_bisa_klasifikasi = not tersimpan or (
                tersimpan.has_access('write')
                and (rec._guyub_admin() or tersimpan._guyub_boleh_ubah_klasifikasi()))

    @api.depends('pencari_kerja_ids')
    def _compute_jumlah_pencari_kerja(self):
        for rec in self:
            rec.jumlah_pencari_kerja = len(rec.pencari_kerja_ids)

    def _guyub_desa_awal(self):
        # Terisi hanya bila pilihannya pasti
        binaan = self.env.user.guyub_desa_binaan_ids
        return binaan if len(binaan) == 1 else False

    @api.depends('instansi_id.pilar')
    def _compute_jenis(self):
        for rec in self:
            rec.jenis = JENIS_PILAR.get(rec.instansi_id.pilar, False)

    @api.constrains('instansi_id')
    def _check_instansi_pencatat(self):
        for rec in self:
            if rec.instansi_id.pilar not in JENIS_PILAR:
                raise ValidationError('Giat lapangan hanya dicatat oleh instansi Polri atau TNI.')

    @api.model_create_multi
    def create(self, vals_list):
        vals_list = [dict(vals, name=self.env['ir.sequence'].sudo().next_by_code('guyub.sambang'))
                     for vals in vals_list]
        return super().create(vals_list)

    def write(self, vals):
        if 'name' in vals and any(rec.name != vals['name'] for rec in self) and not self.env.su:
            raise AccessError('Nomor giat tidak boleh diubah.')
        if not self._guyub_admin():
            if any(rec.petugas_id.id != self.env.uid for rec in self) and set(vals) - {'klasifikasi'}:
                raise AccessError('Isi giat hanya bisa diubah oleh pembuatnya.')
            if 'klasifikasi' in vals:
                self._guyub_cek_ubah_klasifikasi(vals['klasifikasi'])
        return super().write(vals)

    def _guyub_cek_ubah_klasifikasi(self, baru):
        """Sesudah tersimpan: hanya Posko, atau operator instansi pembuat dan atasannya."""
        berubah = self.filtered(lambda rec: rec.klasifikasi != baru)
        if berubah and not berubah._guyub_boleh_ubah_klasifikasi():
            raise AccessError('Klasifikasi hanya bisa diubah oleh Posko atau operator instansi '
                              'pembuat dan atasannya.')

    def _guyub_boleh_ubah_klasifikasi(self):
        user = self.env.user
        if user.has_group('jogja_guyub.group_posko'):
            return True
        if not (user.has_group('jogja_guyub.group_operator') and user.guyub_instansi_id):
            return False
        cakupan = self.env['guyub.instansi'].sudo().with_context(active_test=False).search(
            [('id', 'child_of', user.guyub_instansi_id.id)])
        return not (self.sudo().instansi_id - cakupan)


class SambangFoto(models.Model):
    """Foto disimpan sebagai field pada model sendiri agar aksesnya selalu mengikuti sambang."""
    _name = 'guyub.sambang.foto'
    _description = 'Foto Giat Lapangan'
    _order = 'id'

    sambang_id = fields.Many2one('guyub.sambang', string='Giat', required=True, index=True,
                                 ondelete='restrict')
    foto = fields.Image('Foto', required=True, max_width=1920, max_height=1920)
    name = fields.Char('Keterangan')

    def write(self, vals):
        hasil = super().write(vals)
        # Foto tidak boleh dipindahkan ke sambang di luar cakupan
        self.check_access('write')
        return hasil
