"""Bantuan bersama alur POLIRAN (pelatihan dan penyaluran).

Metode berawalan _ tidak bisa dipanggil lewat RPC.
"""
from odoo import api, models
from odoo.exceptions import AccessError, UserError
from odoo.tools import SQL


class PoliranDasar(models.AbstractModel):
    _name = 'guyub.poliran.dasar'
    _description = 'Dasar Alur POLIRAN'

    def _guyub_cek_pengelola(self):
        user = self.env.user
        if self.env.su or user.has_group('jogja_guyub.group_admin') or (
                user.has_group('jogja_guyub.group_poliran')
                and user.guyub_instansi_id.pilar == 'POLRI'):
            return
        raise AccessError('Tindakan ini hanya untuk Pengelola POLIRAN.')

    def _guyub_kunci(self, record):
        """Buat versi baru baris agar dua proses tidak menghitung kuota yang sama.

        Mengunci saja tidak cukup pada isolasi repeatable read; dengan memperbarui baris,
        proses yang berjalan bersamaan gagal serialisasi lalu diulang oleh Odoo.
        """
        record.flush_recordset()
        self.env.cr.execute(SQL('UPDATE %s SET write_date = write_date WHERE id = %s',
                                SQL.identifier(record._table), record.id))

    @api.model
    def _guyub_pencari(self, pencari_ids):
        """Pencari kerja dari ID kiriman klien; hanya yang terverifikasi dan aktif."""
        ids = [int(i) for i in (pencari_ids or [])]
        if not ids:
            raise UserError('Pilih pencari kerja lebih dulu.')
        if len(set(ids)) != len(ids):
            raise UserError('Ada pencari kerja yang dipilih dua kali.')
        pencari = self.env['guyub.pencari.kerja'].sudo().browse(ids).exists()
        if len(pencari) != len(ids):
            raise UserError('Pencari kerja tidak ditemukan.')
        for satu in pencari:
            self._guyub_cek_layak(satu)
        return pencari

    @api.model
    def _guyub_cek_layak(self, pencari):
        if pencari.state != 'terverifikasi' or not pencari.active:
            raise UserError('%s: hanya pencari kerja terverifikasi dan aktif yang bisa diikutkan.'
                            % pencari.name)
