"""Satu dialog isian untuk semua tindakan alur.

Dialog hanya mengumpulkan isian lalu memanggil metode di masalah_alur.py, yang
memeriksa sendiri kewenangan dan statusnya.
"""
from odoo import api, fields, models
from odoo.exceptions import UserError

# aksi: (judul dialog, label isian teks, teks wajib)
AKSI = {
    'tolak': ('Tolak Laporan', 'Alasan Penolakan', True),
    'disposisi': ('Disposisi', 'Instruksi', False),
    'pendukung': ('Tambah Instansi Pendukung', 'Instruksi', False),
    'alihkan': ('Alihkan Instansi Utama', 'Alasan Pengalihan', True),
    'lapor': ('Laporkan Hasil', 'Hasil Penanganan', True),
    'selesaikan': ('Nyatakan Selesai', 'Catatan Evaluasi', False),
    'kembalikan': ('Kembalikan untuk Ditangani', 'Alasan Pengembalian', True),
    'catat': ('Catat Perkembangan', 'Catatan', True),
    'selesai_tugas': ('Selesaikan Tugas', 'Hasil Tugas', True),
    'batal_tugas': ('Batalkan Tugas Pendukung', 'Alasan Pembatalan', True),
    'tunjuk': ('Tunjuk Petugas', 'Catatan', False),
}
PILIH_INSTANSI = ('disposisi', 'pendukung', 'alihkan')


class MasalahAksi(models.TransientModel):
    _name = 'guyub.masalah.aksi'
    _description = 'Tindakan Permasalahan'

    aksi = fields.Selection([(k, v[0]) for k, v in AKSI.items()], string='Tindakan', required=True,
                            readonly=True)
    masalah_id = fields.Many2one('guyub.masalah', string='Permasalahan', required=True,
                                 readonly=True, ondelete='cascade')
    penugasan_id = fields.Many2one('guyub.penugasan', string='Penugasan', readonly=True,
                                   ondelete='cascade')
    instansi_id = fields.Many2one('guyub.instansi', string='Instansi Tujuan')
    pendukung_ids = fields.Many2many('guyub.instansi', string='Instansi Pendukung')
    tenggat = fields.Date('Tenggat')
    petugas_id = fields.Many2one('res.users', string='Petugas')
    teks = fields.Text('Isian')
    instruksi = fields.Text('Instruksi Tugas')
    label_teks = fields.Char(compute='_compute_label')
    teks_wajib = fields.Boolean(compute='_compute_label')
    boleh_pilih_petugas = fields.Boolean(compute='_compute_petugas')
    calon_petugas_ids = fields.Many2many('res.users', compute='_compute_petugas')
    foto_ids = fields.One2many('guyub.masalah.aksi.foto', 'aksi_id', string='Foto')

    @api.depends('aksi')
    def _compute_label(self):
        for rec in self:
            _judul, rec.label_teks, rec.teks_wajib = AKSI.get(rec.aksi, ('', 'Isian', False))

    @api.depends('aksi', 'instansi_id', 'penugasan_id')
    @api.depends_context('uid')
    def _compute_petugas(self):
        Masalah = self.env['guyub.masalah']
        peran = self.env.ref('jogja_guyub.group_petugas') | self.env.ref('jogja_guyub.group_operator')
        for rec in self:
            instansi = rec.penugasan_id.instansi_id if rec.aksi == 'tunjuk' else rec.instansi_id
            boleh = bool(instansi) and (Masalah._guyub_posko()
                                        or Masalah._guyub_membawahi(instansi))
            rec.boleh_pilih_petugas = boleh
            rec.calon_petugas_ids = self.env['res.users'].sudo().search(
                [('guyub_instansi_id', 'child_of', instansi.id),
                 ('all_group_ids', 'in', peran.ids)]) if boleh else False

    @api.onchange('instansi_id')
    def _onchange_instansi(self):
        self.petugas_id = False

    @api.model
    def _guyub_buka(self, aksi, masalah, penugasan=None):
        if aksi not in AKSI:
            raise UserError('Tindakan tidak dikenal.')
        return {
            'type': 'ir.actions.act_window',
            'name': AKSI[aksi][0],
            'res_model': self._name,
            'view_mode': 'form',
            'views': [(False, 'form')],
            'target': 'new',
            'context': {'default_aksi': aksi, 'default_masalah_id': masalah.id,
                        'default_penugasan_id': penugasan.id if penugasan else False},
        }

    def action_jalankan(self):
        self.ensure_one()
        if self.penugasan_id and self.penugasan_id.masalah_id != self.masalah_id:
            raise UserError('Penugasan tidak termasuk permasalahan ini.')
        masalah, tugas, teks = self.masalah_id, self.penugasan_id, self.teks
        foto = [{'foto': f.foto, 'name': f.name} for f in self.foto_ids]
        tujuan = {'instansi_id': self.instansi_id.id, 'petugas_id': self.petugas_id.id}
        if self.aksi in ('selesai_tugas', 'batal_tugas', 'tunjuk') and not tugas:
            raise UserError('Penugasan belum dipilih.')
        jalan = {
            'tolak': lambda: masalah.action_tolak(teks),
            'disposisi': lambda: masalah.action_disposisi(
                tenggat=self.tenggat, instruksi=teks, pendukung_ids=self.pendukung_ids.ids,
                **tujuan),
            'pendukung': lambda: masalah.action_tambah_pendukung(
                instruksi=teks, tenggat=self.tenggat, **tujuan),
            'alihkan': lambda: masalah.action_alihkan(
                tenggat=self.tenggat, alasan=teks, instruksi=self.instruksi, **tujuan),
            'lapor': lambda: masalah.action_lapor_hasil(teks, foto),
            'selesaikan': lambda: masalah.action_selesaikan(teks),
            'kembalikan': lambda: masalah.action_kembalikan(teks),
            'catat': lambda: masalah.action_catat_perkembangan(teks, foto),
            'selesai_tugas': lambda: tugas.action_selesai_tugas(teks, foto),
            'batal_tugas': lambda: tugas.action_batalkan_tugas(teks),
            'tunjuk': lambda: tugas.action_tunjuk_petugas(self.petugas_id.id),
        }
        jalan[self.aksi]()
        return {'type': 'ir.actions.act_window_close'}


class MasalahAksiFoto(models.TransientModel):
    _name = 'guyub.masalah.aksi.foto'
    _description = 'Foto pada Tindakan'

    aksi_id = fields.Many2one('guyub.masalah.aksi', required=True, ondelete='cascade')
    foto = fields.Image('Foto', required=True, max_width=1920, max_height=1920)
    name = fields.Char('Keterangan')
