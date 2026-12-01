"""Lembaga, kelas pelatihan, dan pesertanya.

Status kelas dan peserta hanya berubah lewat metode di berkas ini.
"""
from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError

STATUS_KELAS = [('dibuka', 'Dibuka'), ('berlangsung', 'Berlangsung'), ('selesai', 'Selesai'),
                ('dibatalkan', 'Dibatalkan')]
KELAS_JALAN = ('dibuka', 'berlangsung')
STATUS_PESERTA = [('terdaftar', 'Terdaftar'), ('lulus', 'Lulus'), ('tidak_lulus', 'Tidak Lulus'),
                  ('batal', 'Batal')]
# Data pribadi hanya untuk peran ini; barisnya masih disaring record rule
GRUP_PESERTA = ('jogja_guyub.group_petugas,jogja_guyub.group_operator,'
                'jogja_guyub.group_poliran,jogja_guyub.group_admin')


class LembagaPelatihan(models.Model):
    _name = 'guyub.lembaga.pelatihan'
    _description = 'Lembaga Pelatihan'
    _order = 'name'

    name = fields.Char('Nama Lembaga', required=True)
    jenis = fields.Selection([('blk', 'Balai Latihan Kerja'), ('lpk', 'Lembaga Pelatihan Kerja'),
                              ('instansi', 'Instansi'), ('lainnya', 'Lainnya')],
                             string='Jenis', required=True, default='blk')
    desa_id = fields.Many2one('guyub.desa', string='Kalurahan/Kelurahan', ondelete='restrict')
    kontak = fields.Char('Kontak')
    instansi_terkait_id = fields.Many2one('guyub.instansi', string='Instansi Terkait',
                                          ondelete='restrict')
    active = fields.Boolean('Aktif', default=True)

    _name_unik = models.Constraint('unique(name)', 'Nama lembaga sudah dipakai.')


class KelasPelatihan(models.Model):
    _name = 'guyub.kelas.pelatihan'
    _description = 'Kelas Pelatihan'
    _inherit = ['guyub.poliran.dasar']
    _order = 'tanggal_mulai desc, id desc'

    name = fields.Char('Nama Kelas', required=True)
    lembaga_id = fields.Many2one('guyub.lembaga.pelatihan', string='Lembaga', required=True,
                                 index=True, ondelete='restrict')
    # Satu kelas satu keahlian, agar kelulusan jelas menambah keahlian apa
    keahlian_id = fields.Many2one('guyub.keahlian', string='Keahlian', required=True, index=True,
                                  ondelete='restrict')
    tanggal_mulai = fields.Date('Tanggal Mulai', required=True)
    tanggal_selesai = fields.Date('Tanggal Selesai', required=True)
    lokasi = fields.Char('Lokasi')
    kuota = fields.Integer('Kuota', required=True, default=10)
    state = fields.Selection(STATUS_KELAS, string='Status', required=True, default='dibuka',
                             readonly=True, copy=False, index=True)
    alasan_batal = fields.Text('Alasan Pembatalan', readonly=True, copy=False)
    active = fields.Boolean('Aktif', default=True)
    peserta_ids = fields.One2many('guyub.peserta', 'kelas_id', string='Peserta',
                                  groups=GRUP_PESERTA)
    jumlah_peserta = fields.Integer('Kursi Terisi', compute='_compute_jumlah_peserta',
                                    compute_sudo=True,
                                    groups='jogja_guyub.group_poliran,jogja_guyub.group_admin')

    _kuota_positif = models.Constraint('CHECK(kuota > 0)', 'Kuota minimal 1.')
    _urutan_tanggal = models.Constraint('CHECK(tanggal_selesai >= tanggal_mulai)',
                                        'Tanggal selesai tidak boleh sebelum tanggal mulai.')

    @api.depends('peserta_ids.state')
    def _compute_jumlah_peserta(self):
        for rec in self:
            rec.jumlah_peserta = len(rec.peserta_ids.filtered(lambda p: p.state != 'batal'))

    def _guyub_terisi(self):
        return self.env['guyub.peserta'].sudo().search_count(
            [('kelas_id', '=', self.id), ('state', '!=', 'batal')])

    @api.constrains('kuota')
    def _check_kuota(self):
        for rec in self:
            if rec._guyub_terisi() > rec.kuota:
                raise ValidationError('Kuota tidak boleh di bawah jumlah peserta yang terdaftar.')

    @api.model_create_multi
    def create(self, vals_list):
        if not self.env.su:
            vals_list = [dict(vals) for vals in vals_list]
            for vals in vals_list:
                if vals.get('state', 'dibuka') != 'dibuka' or vals.get('alasan_batal'):
                    raise AccessError('Status kelas hanya berubah lewat tombolnya.')
                # Diisi eksplisit agar nilai default_* dari context tidak dipakai
                vals.update(state='dibuka', alasan_batal=False)
        return super().create(vals_list)

    def write(self, vals):
        if not self.env.su:
            for kolom in ('state', 'alasan_batal'):
                if kolom in vals and any((rec[kolom] or False) != (vals[kolom] or False)
                                         for rec in self):
                    raise AccessError('Status kelas hanya berubah lewat tombolnya.')
            isi = set(vals) - {'active', 'state', 'alasan_batal'}
            if isi and any(rec.state not in KELAS_JALAN for rec in self):
                raise UserError('Kelas yang sudah selesai atau dibatalkan tidak bisa diubah.')
        if 'keahlian_id' in vals and any(
                rec.keahlian_id.id != vals['keahlian_id'] and rec._guyub_terisi() for rec in self):
            raise UserError('Keahlian tidak bisa diganti karena kelas sudah punya peserta.')
        return super().write(vals)

    # ── Alur ──

    def _guyub_mulai_aksi(self, status):
        self.ensure_one()
        self.check_access('read')
        self._guyub_cek_pengelola()
        if not self.active or self.state not in status:
            raise UserError('Tindakan ini tidak berlaku pada status kelas sekarang.')
        self._guyub_kunci(self)

    def action_daftarkan(self, pencari_ids=None):
        self._guyub_mulai_aksi(KELAS_JALAN)
        pencari = self._guyub_pencari(pencari_ids)
        sudah = self.sudo().peserta_ids.filtered(lambda p: p.state != 'batal').pencari_id
        if sudah & pencari:
            raise UserError('Sudah terdaftar di kelas ini: %s.'
                            % ', '.join((sudah & pencari).mapped('name')))
        if self._guyub_terisi() + len(pencari) > self.kuota:
            raise UserError('Kuota kelas tidak mencukupi.')
        self.env['guyub.peserta'].sudo().create([{
            'kelas_id': self.id, 'pencari_id': satu.id, 'state': 'terdaftar', 'alasan': False,
            'dicatat_oleh_id': self.env.uid, 'waktu_catat': fields.Datetime.now(),
        } for satu in pencari])
        return True

    def action_mulai(self):
        self._guyub_mulai_aksi(('dibuka',))
        self.sudo().state = 'berlangsung'
        return True

    def action_selesai(self):
        self._guyub_mulai_aksi(('berlangsung',))
        if self.sudo().peserta_ids.filtered(lambda p: p.state == 'terdaftar'):
            raise UserError('Isi dulu kelulusan semua peserta yang masih Terdaftar.')
        self.sudo().state = 'selesai'
        return True

    def action_batalkan(self, alasan=None):
        self._guyub_mulai_aksi(KELAS_JALAN)
        alasan = (alasan or '').strip() if isinstance(alasan, str) else ''
        if not alasan:
            raise UserError('Alasan pembatalan wajib diisi.')
        peserta = self.sudo().peserta_ids
        if peserta.filtered(lambda p: p.state in ('lulus', 'tidak_lulus')):
            raise UserError('Kelas yang hasil kelulusannya sudah diisi tidak bisa dibatalkan.')
        peserta.filtered(lambda p: p.state == 'terdaftar')._guyub_putuskan(
            'batal', 'Kelas dibatalkan: %s' % alasan)
        self.sudo().write({'state': 'dibatalkan', 'alasan_batal': alasan})
        return True


class Peserta(models.Model):
    _name = 'guyub.peserta'
    _description = 'Peserta Pelatihan'
    _inherit = ['guyub.poliran.dasar']
    _order = 'kelas_id desc, id'
    _rec_name = 'pencari_id'

    kelas_id = fields.Many2one('guyub.kelas.pelatihan', string='Kelas', required=True, index=True,
                               ondelete='restrict')
    pencari_id = fields.Many2one('guyub.pencari.kerja', string='Pencari Kerja', required=True,
                                 index=True, ondelete='restrict')
    state = fields.Selection(STATUS_PESERTA, string='Status', required=True, default='terdaftar',
                             index=True)
    alasan = fields.Text('Keterangan')
    dicatat_oleh_id = fields.Many2one('res.users', string='Dicatat Oleh', ondelete='restrict')
    waktu_catat = fields.Datetime('Waktu Pencatatan')

    _sekali_per_kelas = models.UniqueIndex(
        "(kelas_id, pencari_id) WHERE state != 'batal'",
        'Pencari kerja ini sudah terdaftar di kelas tersebut.')

    def _guyub_putuskan(self, state, alasan=False):
        self.sudo().write({'state': state, 'alasan': alasan or False,
                           'dicatat_oleh_id': self.env.uid, 'waktu_catat': fields.Datetime.now()})

    def _guyub_mulai_aksi(self, status_kelas):
        self.ensure_one()
        self.check_access('read')
        self._guyub_cek_pengelola()
        kelas = self.kelas_id
        if not kelas.active or kelas.state not in status_kelas or self.state != 'terdaftar':
            raise UserError('Tindakan ini tidak berlaku pada status sekarang.')
        self._guyub_kunci(kelas)

    def action_lulus(self):
        self._guyub_mulai_aksi(('berlangsung',))
        self._guyub_putuskan('lulus')
        # Lulus otomatis menambah keahlian yang diajarkan
        self.sudo().pencari_id.keahlian_ids = [(4, self.kelas_id.keahlian_id.id)]
        return True

    def action_tidak_lulus(self, alasan=None):
        self._guyub_mulai_aksi(('berlangsung',))
        self._guyub_putuskan('tidak_lulus', alasan)
        return True

    def action_batal(self, alasan=None):
        self._guyub_mulai_aksi(KELAS_JALAN)
        self._guyub_putuskan('batal', alasan)
        return True
