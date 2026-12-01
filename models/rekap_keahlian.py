"""Rekap kekurangan keahlian per wilayah.

Dihitung dengan sudo agar angkanya sama bagi semua yang berhak, termasuk petugas yang
tidak boleh melihat data warga milik orang lain. Karena itu klien hanya bisa memilih
wilayah (bukan menulis domain), dan yang dikembalikan hanya angka.
"""
from collections import Counter

from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError

TINGKAT_REKAP = [('diy', 'Seluruh DIY'), ('kabupaten', 'Kabupaten/Kota'),
                 ('kecamatan', 'Kapanewon/Kemantren'), ('desa', 'Kalurahan/Kelurahan')]
JALUR_DESA = {'kabupaten': 'desa_id.kabupaten_id', 'kecamatan': 'desa_id.kecamatan_id',
              'desa': 'desa_id'}


class RekapKeahlian(models.TransientModel):
    _name = 'guyub.rekap.keahlian'
    _description = 'Rekap Kekurangan Keahlian'

    tingkat = fields.Selection(TINGKAT_REKAP, string='Tingkat Wilayah', required=True,
                               default='diy')
    kabupaten_id = fields.Many2one('guyub.kabupaten', string='Kabupaten/Kota')
    kecamatan_id = fields.Many2one('guyub.kecamatan', string='Kapanewon/Kemantren')
    desa_id = fields.Many2one('guyub.desa', string='Kalurahan/Kelurahan')
    baris_ids = fields.One2many('guyub.rekap.keahlian.baris', 'rekap_id', string='Keahlian',
                                readonly=True)
    jumlah_peserta = fields.Integer('Peserta Pelatihan', readonly=True)
    jumlah_terserap = fields.Integer('Terserap Kerja', readonly=True)
    sudah_dihitung = fields.Boolean(readonly=True)

    @api.depends('tingkat')
    def _compute_display_name(self):
        self.display_name = 'Kekurangan Keahlian'

    @api.onchange('tingkat', 'kabupaten_id', 'kecamatan_id', 'desa_id')
    def _onchange_wilayah(self):
        # Hasil lama tidak boleh tertinggal di bawah pilihan wilayah yang baru
        self.sudah_dihitung = False
        self.baris_ids = False

    def write(self, vals):
        # Field hasil bersifat readonly sehingga perubahan dari onchange tidak ikut tersimpan
        if {'tingkat', 'kabupaten_id', 'kecamatan_id', 'desa_id'} & vals.keys():
            self.baris_ids.unlink()
            vals = dict(vals, sudah_dihitung=False, jumlah_peserta=0, jumlah_terserap=0)
        return super().write(vals)

    def _guyub_cek_berhak(self):
        user = self.env.user
        if user.has_group('jogja_guyub.group_admin') or user.has_group('jogja_guyub.group_posko') \
                or user.guyub_instansi_id.pilar == 'POLRI':
            return
        raise AccessError('Rekap keahlian hanya untuk Polri, Posko, dan Administrator.')

    def _guyub_syarat_wilayah(self):
        if self.tingkat == 'diy':
            return []
        wilayah = self['%s_id' % self.tingkat]
        if not wilayah:
            raise UserError('Pilih wilayahnya lebih dulu.')
        return [(JALUR_DESA[self.tingkat], '=', wilayah.id)]

    def _guyub_hitung(self, syarat):
        """Mengembalikan (angka per keahlian, jumlah peserta, jumlah terserap)."""
        hari_ini = fields.Date.context_today(self)
        env = self.sudo().env
        butuh, tersedia, dilatih = Counter(), Counter(), Counter()

        for kebutuhan in env['guyub.kebutuhan.kerja'].search(
                syarat + [('state', '=', 'dibuka'), ('usaha_id.active', '=', True),
                          '|', ('batas_waktu', '=', False), ('batas_waktu', '>=', hari_ini)]):
            sisa = kebutuhan.jumlah - kebutuhan._guyub_diterima()
            if sisa > 0:
                for keahlian in kebutuhan.keahlian_ids:
                    butuh[keahlian.id] += sisa

        warga = env['guyub.pencari.kerja'].search(syarat)
        diterima = warga.filtered(lambda p: p.penyaluran_ids.filtered(
            lambda s: s.state == 'diterima'))
        bebas = warga - diterima
        for satu in bebas.filtered(lambda p: p.state == 'terverifikasi'):
            tersedia.update(satu.keahlian_ids.ids)
        for satu in bebas:
            belajar = satu.peserta_ids.filtered(
                lambda p: p.state == 'terdaftar' and p.kelas_id.active
                and p.kelas_id.state in ('dibuka', 'berlangsung')).kelas_id.keahlian_id
            # Orang dihitung sekali per keahlian walaupun ikut dua kelas yang sama
            dilatih.update((belajar - satu.keahlian_ids).ids)

        angka = {k: (butuh[k], tersedia[k], dilatih[k],
                     max(0, butuh[k] - tersedia[k] - dilatih[k]))
                 for k in set(butuh) | set(tersedia) | set(dilatih)}
        peserta = len(warga.filtered(lambda p: p.peserta_ids.filtered(lambda s: s.state != 'batal')))
        return angka, peserta, len(diterima)

    def action_tampilkan(self):
        self.ensure_one()
        self._guyub_cek_berhak()
        angka, peserta, terserap = self._guyub_hitung(self._guyub_syarat_wilayah())
        nama = {k.id: k.name for k in self.env['guyub.keahlian'].sudo().browse(angka)}
        urut = sorted(angka, key=lambda k: (-angka[k][3], -angka[k][0], nama[k]))
        self.baris_ids.unlink()
        self.write({
            'jumlah_peserta': peserta, 'jumlah_terserap': terserap, 'sudah_dihitung': True,
            'baris_ids': [(0, 0, {
                'urutan': nomor, 'keahlian_id': k, 'dibutuhkan': angka[k][0],
                'tersedia': angka[k][1], 'dilatih': angka[k][2], 'kekurangan': angka[k][3],
            }) for nomor, k in enumerate(urut, 1)]})
        return {
            'type': 'ir.actions.act_window', 'name': 'Kekurangan Keahlian',
            'res_model': self._name, 'res_id': self.id, 'view_mode': 'form',
            'views': [(False, 'form')], 'target': 'current',
        }


class RekapKeahlianBaris(models.TransientModel):
    _name = 'guyub.rekap.keahlian.baris'
    _description = 'Baris Rekap Keahlian'
    _order = 'urutan, id'

    rekap_id = fields.Many2one('guyub.rekap.keahlian', required=True, ondelete='cascade')
    urutan = fields.Integer()
    keahlian_id = fields.Many2one('guyub.keahlian', string='Keahlian', required=True,
                                  ondelete='cascade')
    dibutuhkan = fields.Integer('Dibutuhkan')
    tersedia = fields.Integer('Tersedia')
    dilatih = fields.Integer('Sedang Dilatih')
    kekurangan = fields.Integer('Kekurangan')
