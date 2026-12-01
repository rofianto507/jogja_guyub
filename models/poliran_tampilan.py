"""Dialog alur POLIRAN, pencarian kandidat, dan bantuan tombol.

Dialog hanya mengumpulkan isian lalu memanggil metode alur, yang memeriksa sendiri
kewenangan, status, dan syaratnya.
"""
from odoo import api, fields, models
from odoo.exceptions import UserError

KEDEKATAN = [('1_desa', 'Satu Kalurahan'), ('2_kecamatan', 'Satu Kapanewon'),
             ('3_kabupaten', 'Satu Kabupaten/Kota'), ('4_lain', 'Wilayah Lain')]

# aksi: (judul dialog, label isian, wajib diisi)
AKSI = {
    'batal_kelas': ('Batalkan Kelas', 'Alasan Pembatalan', True),
    'tidak_lulus': ('Tidak Lulus', 'Keterangan', False),
    'batal_peserta': ('Batalkan Peserta', 'Keterangan', False),
    'tidak_diterima': ('Tidak Diterima', 'Keterangan', False),
    'batal_salur': ('Batalkan Penyaluran', 'Alasan Pembatalan', True),
}


def kedekatan(desa, acuan):
    if not acuan:
        return '4_lain'
    if desa == acuan:
        return '1_desa'
    if desa.kecamatan_id == acuan.kecamatan_id:
        return '2_kecamatan'
    if desa.kabupaten_id == acuan.kabupaten_id:
        return '3_kabupaten'
    return '4_lain'


class PoliranAksi(models.TransientModel):
    _name = 'guyub.poliran.aksi'
    _description = 'Tindakan POLIRAN'

    aksi = fields.Selection([(k, v[0]) for k, v in AKSI.items()], string='Tindakan', required=True,
                            readonly=True)
    kelas_id = fields.Many2one('guyub.kelas.pelatihan', string='Kelas', readonly=True,
                               ondelete='cascade')
    peserta_id = fields.Many2one('guyub.peserta', string='Peserta', readonly=True,
                                 ondelete='cascade')
    penyaluran_id = fields.Many2one('guyub.penyaluran', string='Penyaluran', readonly=True,
                                    ondelete='cascade')
    teks = fields.Text('Isian')
    label_teks = fields.Char(compute='_compute_label')
    teks_wajib = fields.Boolean(compute='_compute_label')

    @api.depends('aksi')
    def _compute_label(self):
        for rec in self:
            _judul, rec.label_teks, rec.teks_wajib = AKSI.get(rec.aksi, ('', 'Isian', False))

    @api.model
    def _guyub_buka(self, aksi, record):
        if aksi not in AKSI:
            raise UserError('Tindakan tidak dikenal.')
        kolom = {'guyub.kelas.pelatihan': 'kelas_id', 'guyub.peserta': 'peserta_id',
                 'guyub.penyaluran': 'penyaluran_id'}[record._name]
        return {
            'type': 'ir.actions.act_window', 'name': AKSI[aksi][0], 'res_model': self._name,
            'view_mode': 'form', 'views': [(False, 'form')], 'target': 'new',
            'context': {'default_aksi': aksi, 'default_%s' % kolom: record.id},
        }

    def action_jalankan(self):
        self.ensure_one()
        tujuan = {'batal_kelas': (self.kelas_id, 'action_batalkan'),
                  'tidak_lulus': (self.peserta_id, 'action_tidak_lulus'),
                  'batal_peserta': (self.peserta_id, 'action_batal'),
                  'tidak_diterima': (self.penyaluran_id, 'action_tidak_diterima'),
                  'batal_salur': (self.penyaluran_id, 'action_batalkan')}
        record, metode = tujuan[self.aksi]
        if not record:
            raise UserError('Data tujuan belum dipilih.')
        getattr(record, metode)(self.teks)
        return {'type': 'ir.actions.act_window_close'}


class Kandidat(models.TransientModel):
    """Daftar kandidat untuk kebutuhan kerja, atau calon peserta untuk kelas."""
    _name = 'guyub.kandidat'
    _description = 'Pencarian Kandidat'

    kebutuhan_id = fields.Many2one('guyub.kebutuhan.kerja', string='Kebutuhan', readonly=True,
                                   ondelete='cascade')
    kelas_id = fields.Many2one('guyub.kelas.pelatihan', string='Kelas', readonly=True,
                               ondelete='cascade')
    baris_ids = fields.One2many('guyub.kandidat.baris', 'kandidat_id', string='Kandidat')
    lain_ids = fields.Many2many(
        'guyub.pencari.kerja', string='Peserta Lain',
        domain=[('state', '=', 'terverifikasi')])

    @api.model
    def _guyub_buka(self, judul, pencari, acuan, **isian):
        baris = sorted(((kedekatan(p.desa_id, acuan), p.name or '', p.id) for p in pencari))
        kandidat = self.create(dict(isian, baris_ids=[
            (0, 0, {'urutan': nomor, 'pencari_id': pid, 'kedekatan': jarak})
            for nomor, (jarak, _nama, pid) in enumerate(baris, 1)]))
        return {
            'type': 'ir.actions.act_window', 'name': judul, 'res_model': self._name,
            'res_id': kandidat.id, 'view_mode': 'form', 'views': [(False, 'form')],
            'target': 'new',
        }

    def action_pilih(self):
        self.ensure_one()
        if bool(self.kebutuhan_id) == bool(self.kelas_id):
            raise UserError('Pencarian ini tidak punya tujuan yang jelas.')
        terpilih = self.baris_ids.filtered('pilih').pencari_id
        if self.kelas_id:
            self.kelas_id.action_daftarkan((terpilih | self.lain_ids).ids)
        else:
            self.kebutuhan_id.action_usulkan(terpilih.ids)
        return {'type': 'ir.actions.act_window_close'}


class KandidatBaris(models.TransientModel):
    _name = 'guyub.kandidat.baris'
    _description = 'Baris Kandidat'
    _order = 'urutan, id'

    kandidat_id = fields.Many2one('guyub.kandidat', required=True, ondelete='cascade')
    urutan = fields.Integer()
    pilih = fields.Boolean('Pilih')
    pencari_id = fields.Many2one('guyub.pencari.kerja', string='Pencari Kerja', required=True,
                                 ondelete='cascade')
    kedekatan = fields.Selection(KEDEKATAN, string='Kedekatan')
    desa_id = fields.Many2one(related='pencari_id.desa_id')
    usia = fields.Integer(related='pencari_id.usia')
    pendidikan = fields.Selection(related='pencari_id.pendidikan')
    keahlian_ids = fields.Many2many(related='pencari_id.keahlian_ids')


class KelasPelatihan(models.Model):
    _inherit = 'guyub.kelas.pelatihan'

    def action_guyub_dialog(self):
        self.ensure_one()
        return self.env['guyub.poliran.aksi']._guyub_buka(
            self.env.context.get('guyub_aksi'), self)

    def action_guyub_cari_peserta(self):
        """Saran: berminat pada keahlian kelas dan belum memilikinya."""
        self.ensure_one()
        self.check_access('read')
        self._guyub_cek_pengelola()
        terdaftar = self.sudo().peserta_ids.filtered(lambda p: p.state != 'batal').pencari_id
        calon = self.env['guyub.pencari.kerja'].search([
            ('state', '=', 'terverifikasi'), ('minat_ids', 'in', self.keahlian_id.ids),
            ('keahlian_ids', 'not in', self.keahlian_id.ids), ('id', 'not in', terdaftar.ids)])
        return self.env['guyub.kandidat']._guyub_buka(
            'Daftarkan Peserta', calon, self.lembaga_id.desa_id, kelas_id=self.id)


class KebutuhanKerja(models.Model):
    _inherit = 'guyub.kebutuhan.kerja'

    def action_guyub_cari_kandidat(self):
        self.ensure_one()
        self.check_access('read')
        self._guyub_cek_pengelola()
        butuh = self.sudo()
        butuh._guyub_cek_menerima()
        sudah = butuh.penyaluran_ids.filtered(
            lambda p: p.state in ('diusulkan', 'diterima')).pencari_id
        syarat = [('state', '=', 'terverifikasi'), ('id', 'not in', sudah.ids)]
        syarat += [('keahlian_ids', 'in', k.ids) for k in butuh.keahlian_ids]
        calon = self.env['guyub.pencari.kerja'].search(syarat).filtered(
            lambda p: not butuh._guyub_ketidakcocokan(p)
            and not p.sudo().penyaluran_ids.filtered(lambda s: s.state == 'diterima'))
        return self.env['guyub.kandidat']._guyub_buka(
            'Cari Kandidat', calon, butuh.usaha_id.desa_id, kebutuhan_id=self.id)

    # Memakai write biasa, jadi hak ubahnya mengikuti record rule pendata
    def action_guyub_tutup(self):
        self.write({'state': 'ditutup'})
        return True

    def action_guyub_buka_kembali(self):
        self.write({'state': 'dibuka'})
        return True


class Peserta(models.Model):
    _inherit = 'guyub.peserta'

    status_kelas = fields.Selection(related='kelas_id.state', string='Status Kelas')
    keahlian_id = fields.Many2one(related='kelas_id.keahlian_id', string='Keahlian')

    def action_guyub_dialog(self):
        self.ensure_one()
        return self.env['guyub.poliran.aksi']._guyub_buka(
            self.env.context.get('guyub_aksi'), self)


class Penyaluran(models.Model):
    _inherit = 'guyub.penyaluran'

    usaha_id = fields.Many2one(related='kebutuhan_id.usaha_id', string='Usaha')

    def action_guyub_dialog(self):
        self.ensure_one()
        return self.env['guyub.poliran.aksi']._guyub_buka(
            self.env.context.get('guyub_aksi'), self)
