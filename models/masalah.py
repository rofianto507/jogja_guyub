"""Pengaduan dan permasalahan beserta penugasan dan catatan perkembangannya.

Status, instansi utama, penugasan, dan perkembangan tidak bisa ditulis langsung oleh
peran apa pun. Perubahannya hanya lewat metode server yang memeriksa kewenangan.
Identitas warga pelapor sengaja tidak disimpan.
"""
from odoo import api, fields, models
from odoo.exceptions import AccessError, ValidationError

from .sambang import KLASIFIKASI

STATUS = [
    ('baru', 'Baru'),
    ('terverifikasi', 'Terverifikasi'),
    ('ditolak', 'Ditolak'),
    ('didisposisi', 'Didisposisi'),
    ('ditangani', 'Ditangani'),
    ('evaluasi', 'Menunggu Evaluasi'),
    ('selesai', 'Selesai'),
]
STATUS_TUGAS = [
    ('ditugaskan', 'Ditugaskan'),
    ('dikerjakan', 'Dikerjakan'),
    ('selesai', 'Selesai'),
    ('dibatalkan', 'Dibatalkan'),
]
# Hanya diisi lewat metode alur
DIISI_ALUR = ('state', 'instansi_utama_id')


class KategoriMasalah(models.Model):
    _name = 'guyub.kategori.masalah'
    _description = 'Kategori Masalah'
    _order = 'sequence, name'

    name = fields.Char('Kategori', required=True)
    sequence = fields.Integer('Urutan', default=10)
    active = fields.Boolean('Aktif', default=True)

    _name_unik = models.Constraint('unique(name)', 'Kategori sudah ada.')


class Masalah(models.Model):
    _name = 'guyub.masalah'
    _description = 'Permasalahan'
    _inherit = ['guyub.pendataan', 'guyub.koordinat']
    _order = 'id desc'

    # Nomor netral: nama ini tampil di relasi, jadi tidak boleh memuat isi laporan
    name = fields.Char('Nomor', required=True, readonly=True, copy=False, default='Baru')
    instansi_id = fields.Many2one(required=True)
    judul = fields.Char('Judul', required=True)
    kategori_id = fields.Many2one('guyub.kategori.masalah', string='Kategori', required=True,
                                  index=True, ondelete='restrict')
    asal = fields.Selection(
        [('giat', 'Giat Lapangan'), ('pengaduan', 'Pengaduan Warga'), ('temuan', 'Temuan Petugas')],
        string='Asal', required=True, default='pengaduan')
    sambang_id = fields.Many2one('guyub.sambang', string='Giat', index=True, ondelete='restrict',
                                 copy=False)
    desa_id = fields.Many2one('guyub.desa', string='Kalurahan/Kelurahan', required=True,
                              index=True, ondelete='restrict')
    uraian = fields.Text('Uraian', required=True)
    prioritas = fields.Selection([('1_rendah', 'Rendah'), ('2_sedang', 'Sedang'), ('3_tinggi', 'Tinggi')],
                                 string='Prioritas', required=True, default='2_sedang')
    klasifikasi = fields.Selection(KLASIFIKASI, string='Klasifikasi', required=True,
                                   default='biasa', index=True)
    state = fields.Selection(STATUS, string='Status', required=True, default='baru', readonly=True,
                             copy=False, index=True)
    instansi_utama_id = fields.Many2one('guyub.instansi', string='Instansi Utama', readonly=True,
                                        copy=False, index=True, ondelete='restrict')
    penugasan_ids = fields.One2many('guyub.penugasan', 'masalah_id', string='Penugasan')
    perkembangan_ids = fields.One2many('guyub.perkembangan', 'masalah_id', string='Perkembangan')
    foto_ids = fields.One2many('guyub.masalah.foto', 'masalah_id', string='Foto')
    guyub_bisa_klasifikasi = fields.Boolean(compute='_compute_guyub_bisa_klasifikasi')

    _asal_giat = models.Constraint(
        "CHECK((asal = 'giat') = (sambang_id IS NOT NULL))",
        'Giat terkait diisi hanya jika asalnya Giat Lapangan.')

    @api.depends('petugas_id', 'instansi_id', 'state')
    @api.depends_context('uid')
    def _compute_guyub_bisa_ubah(self):
        for rec in self:
            tersimpan = rec._origin
            # Isi hanya diubah pembuatnya selama masih Baru, termasuk bagi Administrator
            rec.guyub_bisa_ubah = not tersimpan or (
                tersimpan.petugas_id.id == self.env.uid and tersimpan.state == 'baru'
                and tersimpan.has_access('write'))

    @api.depends('instansi_id')
    @api.depends_context('uid')
    def _compute_guyub_bisa_klasifikasi(self):
        for rec in self:
            tersimpan = rec._origin
            rec.guyub_bisa_klasifikasi = not tersimpan or (
                tersimpan.has_access('write') and tersimpan._guyub_boleh_ubah_klasifikasi())

    def _guyub_verifikator(self):
        """Operator instansi pembuat atau atasannya, untuk semua baris."""
        user = self.env.user
        if not (user.has_group('jogja_guyub.group_operator') and user.guyub_instansi_id):
            return False
        cakupan = self.env['guyub.instansi'].sudo().with_context(active_test=False).search(
            [('id', 'child_of', user.guyub_instansi_id.id)])
        return not (self.sudo().instansi_id - cakupan)

    def _guyub_boleh_ubah_klasifikasi(self):
        user = self.env.user
        return user.has_group('jogja_guyub.group_posko') \
            or user.has_group('jogja_guyub.group_admin') or self._guyub_verifikator()

    @api.model_create_multi
    def create(self, vals_list):
        vals_list = [dict(vals) for vals in vals_list]
        for vals in vals_list:
            if not self.env.su:
                if vals.get('state', 'baru') != 'baru' or vals.get('instansi_utama_id'):
                    raise AccessError('Status dan instansi utama hanya berubah lewat alur.')
                # Diisi eksplisit agar nilai default_* dari context tidak dipakai
                vals.update(state='baru', instansi_utama_id=False)
            vals['name'] = self.env['ir.sequence'].sudo().next_by_code('guyub.masalah')
        records = super().create(vals_list)
        records._guyub_ikuti_klasifikasi_giat()
        return records

    def write(self, vals):
        if not self.env.su:
            self._guyub_cek_tulis(vals)
        sambang_lama = {rec.id: rec.sudo().sambang_id for rec in self} if 'sambang_id' in vals else None
        hasil = super().write(vals)
        if sambang_lama is not None:
            self.filtered(lambda rec: rec.sudo().sambang_id != sambang_lama[rec.id]) \
                ._guyub_ikuti_klasifikasi_giat()
        return hasil

    def _guyub_cek_tulis(self, vals):
        def berubah(kolom):
            nilai = vals[kolom] or False
            return any((rec[kolom].id if self._fields[kolom].relational else rec[kolom]) != nilai
                       for rec in self)

        for kolom in DIISI_ALUR + ('name',):
            if kolom in vals and berubah(kolom):
                raise AccessError('Nomor, status, dan instansi utama tidak bisa ditulis langsung.')
        if 'klasifikasi' in vals and berubah('klasifikasi') \
                and not self._guyub_boleh_ubah_klasifikasi():
            raise AccessError('Klasifikasi hanya bisa diubah oleh verifikator atau Posko.')
        isi = set(vals) - {'klasifikasi', 'active', 'state', 'instansi_utama_id', 'name'}
        if isi and any(rec.petugas_id.id != self.env.uid or rec.state != 'baru' for rec in self):
            raise AccessError('Isi permasalahan hanya bisa diubah pembuatnya selama berstatus Baru.')

    def _guyub_ikuti_klasifikasi_giat(self):
        """Permasalahan dari giat Rahasia otomatis Rahasia."""
        self.sudo().filtered(
            lambda rec: rec.sambang_id.klasifikasi == 'rahasia' and rec.klasifikasi != 'rahasia'
        ).klasifikasi = 'rahasia'


class Penugasan(models.Model):
    _name = 'guyub.penugasan'
    _description = 'Penugasan'
    _order = 'masalah_id desc, peran desc, id'
    _rec_name = 'instansi_id'

    masalah_id = fields.Many2one('guyub.masalah', string='Permasalahan', required=True, index=True,
                                 ondelete='restrict')
    instansi_id = fields.Many2one('guyub.instansi', string='Instansi', required=True, index=True,
                                  ondelete='restrict')
    petugas_id = fields.Many2one('res.users', string='Petugas', index=True, ondelete='restrict')
    peran = fields.Selection([('utama', 'Utama'), ('pendukung', 'Pendukung')], string='Peran',
                             required=True)
    instruksi = fields.Text('Instruksi')
    tenggat = fields.Date('Tenggat')
    state = fields.Selection(STATUS_TUGAS, string='Status', required=True, default='ditugaskan',
                             index=True)
    hasil = fields.Text('Hasil')
    foto_ids = fields.One2many('guyub.masalah.foto', 'penugasan_id', string='Foto Bukti')

    # Tugas yang dibatalkan tidak dihitung
    _satu_utama = models.UniqueIndex(
        "(masalah_id) WHERE peran = 'utama' AND state != 'dibatalkan'",
        'Satu permasalahan hanya boleh punya satu instansi utama.')
    _instansi_sekali = models.UniqueIndex(
        "(masalah_id, instansi_id) WHERE state != 'dibatalkan'",
        'Instansi ini sudah ditugasi pada permasalahan tersebut.')
    _tenggat_utama = models.Constraint(
        "CHECK(peran != 'utama' OR tenggat IS NOT NULL)", 'Tugas utama wajib punya tenggat.')

    @api.constrains('petugas_id', 'instansi_id')
    def _check_petugas(self):
        for rec in self.sudo():
            petugas = rec.petugas_id
            if not petugas:
                continue
            cakupan = self.env['guyub.instansi'].sudo().with_context(active_test=False).search(
                [('id', 'child_of', rec.instansi_id.id)])
            if petugas.guyub_instansi_id not in cakupan or not (
                    petugas.has_group('jogja_guyub.group_petugas')
                    or petugas.has_group('jogja_guyub.group_operator')):
                raise ValidationError('Petugas harus Petugas Lapangan atau Operator dari instansi '
                                      'yang ditugasi atau bawahannya.')


class Perkembangan(models.Model):
    """Riwayat permasalahan. Hanya bisa ditambah."""
    _name = 'guyub.perkembangan'
    _description = 'Perkembangan Permasalahan'
    _order = 'waktu, id'
    _rec_name = 'waktu'

    masalah_id = fields.Many2one('guyub.masalah', string='Permasalahan', required=True, index=True,
                                 ondelete='restrict')
    penugasan_id = fields.Many2one('guyub.penugasan', string='Penugasan', index=True,
                                   ondelete='restrict')
    waktu = fields.Datetime('Waktu', required=True, default=fields.Datetime.now)
    user_id = fields.Many2one('res.users', string='Oleh', required=True, ondelete='restrict',
                              default=lambda self: self.env.user)
    jenis = fields.Selection([('catatan', 'Catatan'), ('status', 'Perubahan Status')], string='Jenis',
                             required=True, default='catatan')
    catatan = fields.Text('Catatan')
    state_lama = fields.Selection(STATUS, string='Status Sebelumnya')
    state_baru = fields.Selection(STATUS, string='Status Sesudahnya')
    foto_ids = fields.One2many('guyub.masalah.foto', 'perkembangan_id', string='Foto')

    @api.constrains('masalah_id', 'penugasan_id')
    def _check_penugasan(self):
        for rec in self.sudo():
            if rec.penugasan_id and rec.penugasan_id.masalah_id != rec.masalah_id:
                raise ValidationError('Penugasan tidak termasuk permasalahan ini.')

    # Berlaku juga untuk sudo: riwayat tidak pernah diubah
    def write(self, vals):
        raise AccessError('Catatan perkembangan tidak bisa diubah.')

    def unlink(self):
        raise AccessError('Catatan perkembangan tidak bisa dihapus.')


class MasalahFoto(models.Model):
    """Foto laporan dan bukti. Terkunci setelah tercatat; aksesnya mengikuti permasalahan."""
    _name = 'guyub.masalah.foto'
    _description = 'Foto Permasalahan'
    _order = 'id'

    masalah_id = fields.Many2one('guyub.masalah', string='Permasalahan', required=True, index=True,
                                 ondelete='restrict')
    # Kosong keduanya berarti foto laporan
    penugasan_id = fields.Many2one('guyub.penugasan', string='Penugasan', index=True,
                                   ondelete='restrict')
    perkembangan_id = fields.Many2one('guyub.perkembangan', string='Perkembangan', index=True,
                                      ondelete='restrict')
    foto = fields.Image('Foto', required=True, max_width=1920, max_height=1920)
    name = fields.Char('Keterangan')

    @api.constrains('masalah_id', 'penugasan_id', 'perkembangan_id')
    def _check_induk(self):
        for rec in self.sudo():
            for induk in (rec.penugasan_id, rec.perkembangan_id):
                if induk and induk.masalah_id != rec.masalah_id:
                    raise ValidationError('Foto harus menempel pada permasalahan yang sama.')

    # Berlaku juga untuk sudo: bukti tidak pernah diubah
    def write(self, vals):
        raise AccessError('Foto yang sudah tercatat tidak bisa diubah.')

    def unlink(self):
        raise AccessError('Foto yang sudah tercatat tidak bisa dihapus.')
