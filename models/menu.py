from odoo import models


class IrUiMenu(models.Model):
    _inherit = 'ir.ui.menu'

    def _load_menus_blacklist(self):
        """Sembunyikan POLIRAN dari akun di luar Polri.

        Hanya perapian tampilan; data tetap dijaga record rule. Hasil load_menus
        di-cache per pengguna dan dikosongkan saat instansi berubah.
        """
        hasil = super()._load_menus_blacklist()
        user = self.env.user
        if not user.has_group('jogja_guyub.group_user') \
                or user.sudo().guyub_instansi_id.pilar == 'POLRI' \
                or user.has_group('jogja_guyub.group_posko') \
                or user.has_group('jogja_guyub.group_admin'):
            return hasil
        menu = self.env.ref('jogja_guyub.menu_guyub_poliran', raise_if_not_found=False)
        return list(hasil) + menu.ids if menu else hasil
