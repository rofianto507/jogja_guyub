"""Halaman aplikasi lapangan. Halamannya kosong; seluruh data diambil lewat /guyub/api."""
from odoo import http
from odoo.http import request

# Tanpa skrip atau gaya sebaris, sehingga sisipan HTML tidak bisa menjalankan apa pun
KEBIJAKAN = ("default-src 'self'; script-src 'self'; style-src 'self'; "
             "img-src 'self' data: blob:; connect-src 'self'; object-src 'none'; "
             "base-uri 'none'; form-action 'self'; frame-ancestors 'none'")


class Halaman(http.Controller):

    @http.route('/guyub', type='http', auth='user', methods=['GET'])
    def halaman(self):
        versi = request.env['ir.module.module'].sudo()._get('jogja_guyub').latest_version
        respons = request.render('jogja_guyub.lapangan_halaman', {'versi': versi})
        respons.headers.update({
            'Content-Security-Policy': KEBIJAKAN,
            'X-Frame-Options': 'DENY',
            'Referrer-Policy': 'same-origin',
            'Cache-Control': 'no-store',
        })
        return respons
