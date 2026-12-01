"""Data pribadi pencari kerja. NIK sengaja tidak disimpan."""
import re

from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError

# Penanda data serupa hanya untuk Pengelola; petugas tidak boleh tahu data milik orang lain
GRUP_PENGELOLA = 'jogja_guyub.group_poliran,jogja_guyub.group_admin'

PENDIDIKAN = [
    ('0_tidak_sekolah', 'Tidak Sekolah'),
    ('1_sd', 'SD/sederajat'),
    ('2_smp', 'SMP/sederajat'),
    ('3_sma', 'SMA/SMK/sederajat'),
    ('4_diploma', 'Diploma'),
    ('5_sarjana', 'Sarjana'),
    ('6_pascasarjana', 'Pascasarjana'),
]


class PencariKerja(models.Model):
    _name = 'guyub.pencari.kerja'
    _description = 'Pencari Kerja'
    _inherit = ['guyub.pendataan']
    _order = 'id desc'

    name = fields.Char('Nama', required=True)
    usia = fields.Integer('Usia', required=True)
    jenis_kelamin = fields.Selection([('L', 'Laki-laki'), ('P', 'Perempuan')], string='Jenis Kelamin',
                                     required=True)
    desa_id = fields.Many2one('guyub.desa', string='Kalurahan/Kelurahan', required=True,
                              index=True, ondelete='restrict')
    pendidikan = fields.Selection(PENDIDIKAN, string='Pendidikan Terakhir', required=True)
    keahlian_ids = fields.Many2many(
        'guyub.keahlian', 'guyub_pencari_keahlian_rel', 'pencari_id', 'keahlian_id',
        string='Keahlian Dimiliki')
    minat_ids = fields.Many2many(
        'guyub.keahlian', 'guyub_pencari_minat_rel', 'pencari_id', 'keahlian_id',
        string='Keahlian Diminati')
    kontak = fields.Char('Kontak')
    persetujuan = fields.Boolean(
        'Warga Setuju Didata dan Diteruskan ke Pemberi Kerja', copy=False,
        help='Warga setuju datanya didata dan diteruskan ke pemberi kerja saat penyaluran.')
    tanggal_persetujuan = fields.Datetime('Persetujuan Dicatat', readonly=True, copy=False,
                                          default=fields.Datetime.now)
    sambang_id = fields.Many2one('guyub.sambang', string='Sambang', index=True, ondelete='restrict',
                                 copy=False)
    state = fields.Selection([('baru', 'Baru'), ('terverifikasi', 'Diverifikasi')], string='Status',
                             required=True, default='baru', readonly=True, copy=False, index=True)
    verifikator_id = fields.Many2one('res.users', string='Diverifikasi Oleh', readonly=True,
                                     copy=False, ondelete='restrict')
    tanggal_verifikasi = fields.Datetime('Waktu Verifikasi', readonly=True, copy=False)

    # Tanpa NIK, kemiripan nama + kalurahan atau nomor kontak ditandai untuk diperiksa manusia
    nama_kunci = fields.Char(compute='_compute_kunci', store=True, index=True,
                             groups=GRUP_PENGELOLA)
    kontak_kunci = fields.Char(compute='_compute_kunci', store=True, index=True,
                               groups=GRUP_PENGELOLA)
    ganda_ids = fields.Many2many('guyub.pencari.kerja', string='Data Serupa',
                                 compute='_compute_ganda', compute_sudo=True, groups=GRUP_PENGELOLA)
    mungkin_ganda = fields.Boolean('Kemungkinan Ganda', compute='_compute_ganda',
                                   search='_search_mungkin_ganda', compute_sudo=True,
                                   groups=GRUP_PENGELOLA)

    @api.depends('name', 'kontak')
    def _compute_kunci(self):
        for rec in self:
            rec.nama_kunci = ' '.join(re.findall(r'\w+', (rec.name or '').lower())) or False
            angka = re.sub(r'\D', '', rec.kontak or '')
            if angka.startswith('62'):
                angka = '0' + angka[2:]
            # Nomor yang terlalu pendek bukan penanda yang berarti
            rec.kontak_kunci = angka if len(angka) >= 8 else False

    @api.depends('name', 'kontak', 'desa_id', 'active')
    def _compute_ganda(self):
        for rec in self:
            serupa = []
            if rec.nama_kunci:
                serupa.append([('nama_kunci', '=', rec.nama_kunci), ('desa_id', '=', rec.desa_id.id)])
            if rec.kontak_kunci:
                serupa.append([('kontak_kunci', '=', rec.kontak_kunci)])
            hasil = self.browse()
            for syarat in serupa:
                hasil |= self.search(syarat + [('id', '!=', rec._origin.id)])
            rec.ganda_ids = hasil
            rec.mungkin_ganda = bool(hasil)

    def _search_mungkin_ganda(self, operator, value):
        if operator != 'in':
            return NotImplemented
        # groups pada field hanya menjaga pembacaan; metode pencarian harus memeriksa sendiri,
        # kalau tidak petugas bisa memfilter datanya dan tahu ada data serupa milik orang lain
        user = self.env.user
        if not (self.env.su or user.has_group('jogja_guyub.group_poliran')
                or user.has_group('jogja_guyub.group_admin')):
            raise AccessError('Penanda data serupa hanya untuk Pengelola POLIRAN.')
        semua = self.sudo()
        ids = set()
        for kolom, kunci in ((['nama_kunci', 'desa_id'], 'nama_kunci'),
                             (['kontak_kunci'], 'kontak_kunci')):
            for baris in semua._read_group([(kunci, '!=', False)], kolom, ['id:array_agg'],
                                           having=[('__count', '>', 1)]):
                ids.update(baris[-1])
        return [('id', 'in', list(ids))] if True in value else [('id', 'not in', list(ids))]

    def action_verifikasi(self):
        user = self.env.user
        if not (self.env.su or user.has_group('jogja_guyub.group_poliran')
                or user.has_group('jogja_guyub.group_admin')):
            raise AccessError('Verifikasi hanya oleh Pengelola POLIRAN.')
        self.check_access('write')
        if any(rec.state != 'baru' for rec in self):
            raise UserError('Hanya data berstatus Baru yang bisa diverifikasi.')
        self.sudo().write({'state': 'terverifikasi', 'verifikator_id': self.env.uid,
                           'tanggal_verifikasi': fields.Datetime.now()})
        return True

    _persetujuan_wajib = models.Constraint(
        'CHECK(persetujuan IS TRUE)',
        'Data tidak bisa disimpan tanpa persetujuan warga.')
    _usia_wajar = models.Constraint('CHECK(usia BETWEEN 15 AND 99)', 'Usia harus 15 sampai 99 tahun.')

    @api.depends('petugas_id', 'instansi_id', 'state')
    @api.depends_context('uid')
    def _compute_guyub_bisa_ubah(self):
        super()._compute_guyub_bisa_ubah()

    def _guyub_boleh_arsip(self):
        return super()._guyub_boleh_arsip() or self.env.user.has_group('jogja_guyub.group_poliran')

    @api.model_create_multi
    def create(self, vals_list):
        if not self.env.su:
            vals_list = [dict(vals) for vals in vals_list]
            for vals in vals_list:
                if vals.get('state', 'baru') != 'baru':
                    raise AccessError('Status pencari kerja hanya berubah lewat verifikasi.')
                vals.update(state='baru', tanggal_persetujuan=fields.Datetime.now(),
                            verifikator_id=False, tanggal_verifikasi=False)
        return super().create(vals_list)

    def write(self, vals):
        if not self.env.su:
            if 'state' in vals and any(rec.state != vals['state'] for rec in self):
                raise AccessError('Status pencari kerja hanya berubah lewat verifikasi.')
            if {'tanggal_persetujuan', 'verifikator_id', 'tanggal_verifikasi'} & vals.keys():
                raise AccessError('Catatan persetujuan dan verifikasi diisi otomatis.')
        return super().write(vals)
