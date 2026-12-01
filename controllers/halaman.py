"""Halaman aplikasi lapangan. Halamannya kosong; seluruh data diambil lewat /guyub/api."""
from odoo import http
from odoo.http import request
from odoo.tools import file_open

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

    @http.route('/guyub/sw.js', type='http', auth='public', methods=['GET'])
    def pekerja_layanan(self):
        """Disajikan lewat rute agar cakupannya bisa /guyub. Isinya berkas statis tanpa data."""
        with file_open('jogja_guyub/static/lapangan/sw.js', 'rb') as berkas:
            isi = berkas.read()
        return request.make_response(isi, headers=[
            ('Content-Type', 'application/javascript; charset=utf-8'),
            ('Service-Worker-Allowed', '/guyub'),
            ('Cache-Control', 'no-cache'),
        ])
