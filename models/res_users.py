from odoo import api, fields, models
from odoo.exceptions import ValidationError

# Satu akun hanya boleh punya satu peran utama
PERAN_UTAMA = ('group_petugas', 'group_operator', 'group_pimpinan', 'group_posko', 'group_admin')
# Peran yang cakupan datanya ditentukan instansi
PERAN_BERINSTANSI = ('group_petugas', 'group_operator', 'group_pimpinan')


class ResUsers(models.Model):
    _inherit = 'res.users'

    # Awalan guyub_ mencegah tabrakan dengan modul lain di database yang sama
    guyub_instansi_id = fields.Many2one('guyub.instansi', string='Instansi (Guyub)', index=True,
                                        ondelete='restrict')
    guyub_desa_binaan_ids = fields.Many2many(
        'guyub.desa', 'guyub_user_desa_rel', 'user_id', 'desa_id',
        string='Kalurahan Binaan (Guyub)',
        help='Untuk petugas lapangan, misalnya Bhabinkamtibmas atau Babinsa.')

    # Keduanya menentukan cakupan data, jadi sengaja TIDAK masuk SELF_WRITEABLE_FIELDS:
    # pengguna tidak boleh mengubah cakupannya sendiri.
    @property
    def SELF_READABLE_FIELDS(self):
        return super().SELF_READABLE_FIELDS + ['guyub_instansi_id', 'guyub_desa_binaan_ids']

    def _get_invalidation_fields(self):
        # Record rule Guyub bergantung pada instansi dan hasilnya disimpan di cache per pengguna
        return super()._get_invalidation_fields() | {'guyub_instansi_id'}

    @api.constrains('group_ids', 'guyub_instansi_id')
    def _guyub_check_peran(self):
        self._guyub_cek_peran()

    def _guyub_cek_peran(self):
        def grup(nama):
            # Saat instalasi, sebagian grup bisa jadi belum dibuat
            return self.env.ref('jogja_guyub.%s' % nama, raise_if_not_found=False) \
                or self.env['res.groups']

        peran = {nama: grup(nama) for nama in PERAN_UTAMA}
        poliran = grup('group_poliran')
        for user in self.sudo():
            dimiliki = [nama for nama, g in peran.items() if g and g in user.all_group_ids]
            if len(dimiliki) > 1:
                raise ValidationError('%s: satu pengguna hanya boleh punya satu peran utama Guyub.'
                                      % user.name)
            if set(dimiliki) & set(PERAN_BERINSTANSI) and not user.guyub_instansi_id:
                raise ValidationError('%s: peran ini wajib punya instansi Guyub.' % user.name)
            if poliran and poliran in user.all_group_ids \
                    and user.guyub_instansi_id.pilar != 'POLRI':
                raise ValidationError('%s: Pengelola POLIRAN hanya untuk akun instansi Polri.'
                                      % user.name)
