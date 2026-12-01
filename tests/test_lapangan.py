"""Tes jalur data aplikasi lapangan lewat permintaan HTTP sungguhan (tanpa browser)."""
import base64
import io
import json
import uuid

from PIL import Image

from odoo import Command
from odoo.tests import HttpCase, new_test_user, tagged

API = '/guyub/api/'


def gambar(fmt='JPEG', ukuran=(40, 30)):
    wadah = io.BytesIO()
    Image.new('RGB', ukuran, (20, 90, 120)).save(wadah, fmt)
    return wadah.getvalue()


@tagged('post_install', '-at_install', 'jogja_guyub')
class TestLapangan(HttpCase):

    def setUp(self):
        super().setUp()
        env = self.env

        def instansi(name, pilar, tingkat, parent=None):
            return env['guyub.instansi'].create({
                'name': name, 'pilar': pilar, 'tingkat': tingkat,
                'parent_id': parent.id if parent else False})

        self.polres = instansi('Uji L Polres', 'POLRI', 'KABUPATEN')
        self.polsek = instansi('Uji L Polsek', 'POLRI', 'KECAMATAN', self.polres)
        self.koramil = instansi('Uji L Koramil', 'TNI', 'KECAMATAN')
        self.dinas = instansi('Uji L Dinas', 'PEMDA', 'KABUPATEN')
        self.desa = env['guyub.desa'].search([], limit=1)
        self.kategori = env.ref('jogja_guyub.kategori_sosial')

        def user(login, groups, unit=None, **nilai):
            return new_test_user(
                env, login='uji.lap.%s' % login,
                groups=','.join(['base.group_user'] + ['jogja_guyub.%s' % g for g in groups]),
                guyub_instansi_id=unit.id if unit else False, **nilai)

        self.bhabin = user('bhabin', ['group_petugas'], self.polsek,
                           guyub_desa_binaan_ids=[Command.set(self.desa.ids)])
        self.bhabin2 = user('bhabin2', ['group_petugas'], self.polsek)
        self.operator = user('operator', ['group_operator'], self.polres)
        self.babinsa = user('babinsa', ['group_petugas'], self.koramil)
        self.staf = user('staf', ['group_petugas'], self.dinas)
        self.operator_dinas = user('operator.dinas', ['group_operator'], self.dinas)
        self.pimpinan = user('pimpinan', ['group_pimpinan'], self.polres)
        self.posko = user('posko', ['group_posko'])
        self.tanpa = new_test_user(env, login='uji.lap.tanpa', groups='base.group_user')
        self.token = None

    # ── Bantuan ──

    def masuk(self, user):
        self.authenticate(user.login, user.login)
        self.token = None

    def ambil(self, jalur, status=200):
        r = self.url_open(API + jalur, allow_redirects=False)
        self.assertEqual(r.status_code, status, '%s: %s' % (jalur, r.text[:300]))
        return r.json() if 'json' in r.headers.get('Content-Type', '') else r

    def csrf(self):
        if not self.token:
            self.token = self.ambil('awal')['data']['csrf']
        return self.token

    def kirim(self, jalur, isi=None, foto=(), status=200, kunci=None, token=None, mentah=None):
        data = {'data': mentah if mentah is not None else json.dumps(isi or {}),
                'kunci': kunci or str(uuid.uuid4())}
        if token is not False:
            data['csrf_token'] = token or self.csrf()
        berkas = [('foto', ('f%d.jpg' % n, isi_foto, 'image/jpeg'))
                  for n, isi_foto in enumerate(foto)]
        r = self.url_open(API + jalur, data=data, files=berkas or None, allow_redirects=False)
        self.assertEqual(r.status_code, status, '%s: %s' % (jalur, r.text[:300]))
        self.env.invalidate_all()
        return r.json() if 'json' in r.headers.get('Content-Type', '') else r

    def jumlah(self, model):
        self.env.invalidate_all()
        return self.env[model].sudo().with_context(active_test=False).search_count([])

    def isi_giat(self, **nilai):
        return dict({'desa_id': self.desa.id, 'uraian': 'Uji giat lapangan'}, **nilai)

    def isi_masalah(self, **nilai):
        return dict({'judul': 'Uji pengaduan', 'kategori_id': self.kategori.id,
                     'asal': 'pengaduan', 'desa_id': self.desa.id, 'uraian': 'Uji'}, **nilai)

    def isi_pencari(self, **nilai):
        return dict({'name': 'Uji Warga Lapangan', 'usia': 24, 'jenis_kelamin': 'P',
                     'desa_id': self.desa.id, 'pendidikan': '3_sma', 'persetujuan': True}, **nilai)

    # ── Siapa yang boleh ──

    def test_hanya_petugas_dan_operator(self):
        for user in (self.pimpinan, self.posko, self.tanpa):
            self.masuk(user)
            for jalur in ('awal', 'tugas', 'giat', 'masalah', 'pencari', 'cari/desa?q=ca'):
                self.assertFalse(self.ambil(jalur, 403)['ok'], '%s %s' % (user.login, jalur))
        for user in (self.bhabin, self.operator, self.babinsa, self.staf):
            self.masuk(user)
            data = self.ambil('awal')['data']
            self.assertEqual(data['poliran'], user in (self.bhabin, self.operator), user.login)
            self.assertEqual('keahlian' in data, data['poliran'], user.login)

    def test_belum_masuk_ditolak(self):
        self.authenticate(None, None)
        jumlah = self.jumlah('guyub.sambang')
        r = self.url_open(API + 'awal', allow_redirects=False)
        self.assertIn(r.status_code, (302, 303))
        self.assertIn('/web/login', r.headers['Location'])
        r = self.url_open(API + 'giat/baru', data={'data': json.dumps(self.isi_giat()),
                                                   'kunci': str(uuid.uuid4())},
                          allow_redirects=False)
        self.assertNotEqual(r.status_code, 200)
        self.assertEqual(self.jumlah('guyub.sambang'), jumlah)

    def test_tanpa_token_csrf_ditolak(self):
        self.masuk(self.bhabin)
        jumlah = self.jumlah('guyub.sambang')
        for token in (False, 'palsu0123456789'):
            with self.assertLogs('odoo.http', 'WARNING'):
                self.kirim('giat/baru', self.isi_giat(), status=400, token=token)
        self.assertEqual(self.jumlah('guyub.sambang'), jumlah)

    def test_get_tidak_bisa_mengirim(self):
        self.masuk(self.bhabin)
        r = self.url_open(API + 'giat/baru', allow_redirects=False)
        self.assertEqual(r.status_code, 405)

    # ── Isian ──

    def test_giat_dengan_foto_dan_titik(self):
        self.masuk(self.bhabin)
        hasil = self.kirim('giat/baru', self.isi_giat(
            latitude=-7.77, longitude=110.39, aspirasi='Uji aspirasi',
            peserta_instansi_ids=[self.koramil.id]),
            foto=[gambar(), gambar('PNG')])
        giat = self.env['guyub.sambang'].browse(hasil['data']['id'])
        self.assertEqual((giat.petugas_id, giat.instansi_id, giat.jenis),
                         (self.bhabin, self.polsek, 'sambang'))
        self.assertEqual((len(giat.foto_ids), giat.peserta_instansi_ids), (2, self.koramil))
        self.assertAlmostEqual(giat.latitude, -7.77)
        self.assertEqual([g['id'] for g in self.ambil('giat')['data']], giat.ids)
        self.masuk(self.babinsa)
        hasil = self.kirim('giat/baru', self.isi_giat())
        self.assertEqual(self.env['guyub.sambang'].browse(hasil['data']['id']).jenis, 'komsos')

    def test_field_terlindung_dan_asing_ditolak(self):
        self.masuk(self.bhabin)
        sebelum = {m: self.jumlah(m) for m in (
            'guyub.sambang', 'guyub.masalah', 'guyub.pencari.kerja')}
        for jalur, isi in (
                ('giat/baru', self.isi_giat(petugas_id=self.bhabin2.id)),
                ('giat/baru', self.isi_giat(instansi_id=self.polres.id)),
                ('giat/baru', self.isi_giat(name='GIAT/PALSU')),
                ('giat/baru', self.isi_giat(foto_ids=[[0, 0, {}]])),
                ('masalah/baru', self.isi_masalah(state='selesai')),
                ('masalah/baru', self.isi_masalah(instansi_utama_id=self.dinas.id)),
                ('masalah/baru', self.isi_masalah(penugasan_ids=[[0, 0, {}]])),
                ('pencari/baru', self.isi_pencari(state='terverifikasi'))):
            self.assertFalse(self.kirim(jalur, isi, status=400)['ok'], str(isi))
        self.assertEqual({m: self.jumlah(m) for m in sebelum}, sebelum)

    def test_nilai_tidak_sah_ditolak(self):
        self.masuk(self.bhabin)
        jumlah = self.jumlah('guyub.sambang'), self.jumlah('guyub.pencari.kerja')
        for isi in (self.isi_giat(desa_id='1'), self.isi_giat(desa_id=999999999),
                    self.isi_giat(latitude=120), self.isi_giat(latitude='x'),
                    self.isi_giat(tanggal='2026-13-45'), self.isi_giat(uraian='  '),
                    self.isi_giat(uraian='x' * 6000), self.isi_giat(desa_id=True),
                    self.isi_giat(peserta_instansi_ids=[[6, 0, [1]]])):
            self.kirim('giat/baru', isi, status=400)
        for isi in (self.isi_pencari(usia=10), self.isi_pencari(persetujuan=False),
                    self.isi_pencari(persetujuan='true'), self.isi_pencari(persetujuan=1),
                    self.isi_pencari(jenis_kelamin='X')):
            self.kirim('pencari/baru', isi, status=400)
        tanpa_persetujuan = self.isi_pencari()
        del tanpa_persetujuan['persetujuan']
        self.kirim('pencari/baru', tanpa_persetujuan, status=400)
        for mentah in ('bukan json', '[1,2]', '"teks"'):
            self.kirim('giat/baru', status=400, mentah=mentah)
        self.kirim('giat/baru', self.isi_giat(), status=400, kunci='pendek')
        self.assertEqual((self.jumlah('guyub.sambang'), self.jumlah('guyub.pencari.kerja')),
                         jumlah)

    def test_berkas_bukan_gambar_ditolak_tanpa_sisa(self):
        self.masuk(self.bhabin)
        jumlah = self.jumlah('guyub.sambang'), self.jumlah('guyub.sambang.foto')
        svg = b'<svg xmlns="http://www.w3.org/2000/svg" onload="alert(1)"/>'
        kasus = (
            [b'<html><script>alert(1)</script></html>'], [svg], [b'%PDF-1.4 palsu'],
            [b'\xff\xd8\xff bukan jpeg'], [b'RIFF0000AVI palsu'], [gambar('GIF')],
            [gambar()] * 6, [gambar() + b'0' * (5 * 1024 * 1024)],
            # Satu foto buruk di antara yang baik membatalkan seluruhnya
            [gambar(), b'bukan gambar'],
        )
        for foto in kasus:
            self.assertFalse(self.kirim('giat/baru', self.isi_giat(), foto=foto, status=400)['ok'])
        self.assertEqual((self.jumlah('guyub.sambang'), self.jumlah('guyub.sambang.foto')), jumlah)

    def test_kirim_ulang_tidak_menggandakan(self):
        self.masuk(self.bhabin)
        jumlah = self.jumlah('guyub.masalah')
        kunci = str(uuid.uuid4())
        satu = self.kirim('masalah/baru', self.isi_masalah(), kunci=kunci)
        dua = self.kirim('masalah/baru', self.isi_masalah(), kunci=kunci)
        self.assertEqual(satu['data']['id'], dua['data']['id'])
        self.assertEqual(self.jumlah('guyub.masalah'), jumlah + 1)
        # Kunci yang sama tidak bisa dipakai untuk jenis kiriman lain
        self.kirim('giat/baru', self.isi_giat(), status=400, kunci=kunci)
        # Kiriman gagal tidak mengunci kuncinya, sehingga bisa diperbaiki lalu dikirim ulang
        kunci = str(uuid.uuid4())
        sebelum = self.jumlah('guyub.masalah')
        self.kirim('masalah/baru', self.isi_masalah(judul=''), status=400, kunci=kunci)
        diperbaiki = self.kirim('masalah/baru', self.isi_masalah(), kunci=kunci)
        # Jawaban sukses saja tidak cukup: datanya harus benar-benar tersimpan
        self.assertTrue(diperbaiki['data']['id'])
        self.assertEqual(self.jumlah('guyub.masalah'), sebelum + 1)
        # Kunci milik pengguna lain tidak mengambil hasil pengguna pertama
        self.masuk(self.bhabin2)
        lain = self.kirim('masalah/baru', self.isi_masalah(), kunci=kunci)
        self.assertNotEqual(lain['data']['id'], satu['data']['id'])

    # ── Hak akses mengikuti record rule ──

    def test_data_orang_lain_tidak_terlihat(self):
        self.masuk(self.bhabin)
        masalah = self.kirim('masalah/baru', self.isi_masalah(), foto=[gambar()])['data']['id']
        giat = self.kirim('giat/baru', self.isi_giat())['data']['id']
        self.kirim('pencari/baru', self.isi_pencari())
        self.assertEqual(len(self.ambil('pencari')['data']), 1)
        rincian = self.ambil('masalah/%d' % masalah)['data']
        self.assertEqual(len(rincian['foto']), 1)
        self.assertEqual(self.url_open(rincian['foto'][0]).headers['Content-Type'], 'image/jpeg')
        for user in (self.bhabin2, self.babinsa, self.staf):
            self.masuk(user)
            self.ambil('masalah/%d' % masalah, 404)
            self.assertFalse(self.ambil('masalah')['data'], user.login)
            self.assertFalse(self.ambil('giat')['data'], user.login)
            # Berkas fotonya juga tidak terbaca
            r = self.url_open(rincian['foto'][0], allow_redirects=False)
            asli = self.env['guyub.masalah.foto'].search([('masalah_id', '=', masalah)]).foto
            self.assertNotEqual(r.content, base64.b64decode(asli), user.login)
            # Tidak bisa menautkan atau bertindak atas data yang tidak terlihat
            self.kirim('masalah/%d/catat' % masalah, {'teks': 'Uji'}, status=404)
            self.kirim('masalah/baru', self.isi_masalah(asal='giat', sambang_id=giat),
                       status=404)
        self.masuk(self.bhabin2)
        self.assertFalse(self.ambil('pencari')['data'])
        # Operator atasan melihat laporan bawahan, tetapi daftar "milik saya" tetap miliknya
        self.masuk(self.operator)
        self.ambil('masalah/%d' % masalah)
        self.assertFalse(self.ambil('masalah')['data'])
        self.assertFalse(self.ambil('pencari')['data'])

    def test_poliran_hanya_polri(self):
        self.masuk(self.bhabin)
        usaha = self.kirim('usaha/baru', {'name': 'Uji Usaha', 'jenis': 'umkm',
                                          'desa_id': self.desa.id})['data']['id']
        butuh = {'usaha_id': usaha, 'posisi': 'Uji Posisi', 'jumlah': 2}
        self.kirim('kebutuhan/baru', butuh)
        self.assertEqual(self.ambil('usaha')['data'][0]['kebutuhan'], 1)
        jumlah = [self.jumlah(m) for m in (
            'guyub.pencari.kerja', 'guyub.usaha', 'guyub.kebutuhan.kerja')]
        for user in (self.babinsa, self.staf, self.operator_dinas):
            self.masuk(user)
            for jalur in ('pencari', 'usaha', 'cari/usaha?q=Uji'):
                self.ambil(jalur, 403)
            for jalur, isi in (('pencari/baru', self.isi_pencari()),
                               ('usaha/baru', {'name': 'Uji X', 'jenis': 'umkm',
                                               'desa_id': self.desa.id}),
                               ('kebutuhan/baru', butuh)):
                self.kirim(jalur, isi, status=403)
        self.assertEqual([self.jumlah(m) for m in (
            'guyub.pencari.kerja', 'guyub.usaha', 'guyub.kebutuhan.kerja')], jumlah)

    # ── Tugas ──

    def test_alur_tugas_dari_lapangan(self):
        self.masuk(self.bhabin)
        masalah = self.env['guyub.masalah'].browse(
            self.kirim('masalah/baru', self.isi_masalah())['data']['id'])
        masalah.with_user(self.operator).action_verifikasi()
        masalah.with_user(self.operator).action_disposisi(
            instansi_id=self.dinas.id, tenggat='2030-01-01', pendukung_ids=[self.koramil.id])
        utama = masalah.penugasan_ids.filtered(lambda t: t.peran == 'utama')
        bantu = masalah.penugasan_ids - utama

        # Petugas instansi pendukung yang belum ditunjuk bukan pelaksana
        self.masuk(self.babinsa)
        self.kirim('tugas/%d/mulai' % bantu.id, status=403)
        self.assertEqual(bantu.state, 'ditugaskan')
        bantu.with_user(self.posko).action_tunjuk_petugas(self.babinsa.id)

        # Pendukung dari lapangan
        self.assertEqual([m['id'] for m in self.ambil('tugas')['data']], masalah.ids)
        self.assertEqual(self.ambil('awal')['data']['jumlah_tugas'], 1)
        self.kirim('tugas/%d/mulai' % bantu.id)
        self.kirim('tugas/%d/selesai' % bantu.id, {'teks': ''}, status=400)
        self.kirim('tugas/%d/selesai' % bantu.id, {'teks': 'Uji bantuan'}, foto=[gambar()])
        self.assertEqual((bantu.state, len(bantu.foto_ids)), ('selesai', 1))
        # Pendukung bukan pelaksana instansi utama
        self.kirim('masalah/%d/mulai' % masalah.id, status=403)

        self.masuk(self.operator_dinas)
        boleh = self.ambil('masalah/%d' % masalah.id)['data']['boleh']
        self.assertEqual(boleh, {'mulai': True, 'lapor': False, 'catat': True})
        self.kirim('masalah/%d/mulai' % masalah.id)
        self.kirim('masalah/%d/catat' % masalah.id, {'teks': 'Uji catatan'}, foto=[gambar()])
        # Laporan hasil wajib berfoto, dan gagal tidak meninggalkan perubahan
        self.kirim('masalah/%d/lapor' % masalah.id, {'teks': 'Uji hasil'}, status=400)
        self.assertEqual(masalah.state, 'ditangani')
        self.kirim('masalah/%d/lapor' % masalah.id, {'teks': 'Uji hasil'}, foto=[gambar()])
        self.assertEqual(masalah.state, 'evaluasi')
        riwayat = self.ambil('masalah/%d' % masalah.id)['data']['riwayat']
        self.assertEqual(riwayat[0]['catatan'], 'Uji hasil')

    def test_tindakan_backend_tidak_tersedia(self):
        self.masuk(self.bhabin)
        masalah = self.env['guyub.masalah'].browse(
            self.kirim('masalah/baru', self.isi_masalah())['data']['id'])
        self.masuk(self.operator)
        for aksi in ('verifikasi', 'tolak', 'disposisi', 'selesaikan', 'alihkan', 'unlink'):
            self.kirim('masalah/%d/%s' % (masalah.id, aksi), status=404)
        self.assertEqual(masalah.state, 'baru')

    def test_cari_dibatasi(self):
        self.masuk(self.babinsa)
        self.assertEqual(self.ambil('cari/desa?q=a')['data'], [])
        hasil = self.ambil('cari/desa?q=an')['data']
        self.assertTrue(0 < len(hasil) <= 20)
        self.assertEqual(len(hasil[0]), 2)
        self.ambil('cari/res.users?q=ad', 404)

    def test_pengguna_baru_tanpa_instansi_ditolak(self):
        self.env.flush_all()
        self.cr.execute('UPDATE res_users SET guyub_instansi_id = NULL WHERE id = %s',
                        [self.bhabin2.id])
        self.env.invalidate_all()
        self.env.registry.clear_cache()
        self.masuk(self.bhabin2)
        self.ambil('awal', 403)

    # ── Halaman aplikasi ──

    def test_halaman_perlu_masuk_dan_kembali_ke_aplikasi(self):
        self.authenticate(None, None)
        r = self.url_open('/guyub', allow_redirects=False)
        self.assertIn(r.status_code, (302, 303))
        self.assertIn('/web/login', r.headers['Location'])
        self.assertIn('redirect=%2Fguyub', r.headers['Location'])

    def test_halaman_kosong_dengan_kebijakan_ketat(self):
        self.masuk(self.bhabin)
        r = self.url_open('/guyub', allow_redirects=False)
        self.assertEqual(r.status_code, 200)
        self.assertTrue(r.text.lstrip().startswith('<!DOCTYPE html>'), r.text[:80])
        kebijakan = r.headers['Content-Security-Policy']
        for bagian in ("default-src 'self'", "script-src 'self'", "frame-ancestors 'none'"):
            self.assertIn(bagian, kebijakan)
        self.assertNotIn('unsafe-inline', kebijakan)
        self.assertEqual(r.headers['X-Frame-Options'], 'DENY')
        # Tanpa bundel backend, tanpa skrip sebaris, dan tanpa data pengguna di halaman
        self.assertNotIn('web.assets', r.text)
        self.assertNotIn(self.bhabin.name, r.text)
        self.assertNotIn(self.polsek.name, r.text)
        for tag in r.text.split('<script')[1:]:
            self.assertIn('src="/jogja_guyub/static/lapangan/app.js', tag.split('>')[0])
        for jalur in ('app.js', 'app.css'):
            self.assertEqual(self.url_open('/jogja_guyub/static/lapangan/%s' % jalur).status_code,
                             200, jalur)

    def test_manifest_dan_ikon_untuk_pemasangan(self):
        # Browser mengambil manifest tanpa sesi, jadi harus terbuka tanpa masuk
        self.authenticate(None, None)
        r = self.url_open('/jogja_guyub/static/lapangan/manifest.json')
        self.assertEqual(r.status_code, 200)
        isi = r.json()
        self.assertEqual((isi['start_url'], isi['scope'], isi['display']),
                         ('/guyub', '/guyub', 'standalone'))
        for satu in isi['icons']:
            r = self.url_open(satu['src'])
            self.assertEqual(r.status_code, 200, satu['src'])
            with Image.open(io.BytesIO(r.content)) as ikon:
                self.assertEqual('%dx%d' % ikon.size, satu['sizes'])
        self.masuk(self.bhabin)
        self.assertIn('rel="manifest" href="/jogja_guyub/static/lapangan/manifest.json"',
                      self.url_open('/guyub').text)

    def test_pekerja_layanan_terbatas(self):
        self.masuk(self.bhabin)
        r = self.url_open('/guyub/sw.js', allow_redirects=False)
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.headers['Service-Worker-Allowed'], '/guyub')
        self.assertTrue(r.headers['Content-Type'].startswith('application/javascript'))
        self.assertNotIn(self.bhabin.name, r.text)
        # Hanya simpanan berawalan guyub- yang dihapus, agar aplikasi lain tidak terganggu
        self.assertIn('satu.indexOf("guyub-") === 0', r.text)
        # Yang disimpan hanya berkas halaman pengganti; tidak ada halaman aplikasi atau data
        self.assertNotIn('/guyub/api', r.text)
        self.assertNotIn('.put(', r.text)
        berkas = r.text.split('var BERKAS = [')[1].split('];')[0]
        self.assertNotIn('"/guyub', berkas)
        for jalur in ('luring.html', 'luring.css', 'ikon-192.png'):
            self.assertEqual(self.url_open('/jogja_guyub/static/lapangan/%s' % jalur).status_code,
                             200, jalur)

    def test_data_untuk_formulir(self):
        self.masuk(self.bhabin)
        awal = self.ambil('awal')['data']
        self.assertEqual([a[0] for a in awal['asal']], ['giat', 'pengaduan', 'temuan'])
        self.assertEqual(awal['pengguna']['peran'], 'Petugas Lapangan')
        nomor = self.kirim('giat/baru', self.isi_giat())['data']['id']
        baris = [g for g in self.ambil('giat')['data'] if g['id'] == nomor][0]
        self.assertEqual(baris['desa_id'], self.desa.id)
        self.masuk(self.operator)
        self.assertEqual(self.ambil('awal')['data']['pengguna']['peran'], 'Operator')

    def test_aset_lapangan_tidak_masuk_bundel_backend(self):
        bundel = self.env['ir.qweb']._get_asset_bundle('web.assets_backend')
        berkas = [aset.url for aset in bundel.javascripts + bundel.stylesheets if aset.url]
        self.assertFalse([b for b in berkas if 'jogja_guyub/static/lapangan' in b])
