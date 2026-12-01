"""Jalur data aplikasi lapangan (/guyub/api).

- Semua data kerja dibaca dan ditulis dengan hak pengguna sendiri, sehingga record rule
  yang sama dengan backend berlaku. sudo hanya untuk catatan kiriman.
- Rute kirim memakai type='http' agar token CSRF diperiksa Odoo. Rute JSON Odoo tidak
  memeriksa token.
- Kegagalan di tengah penyimpanan dibatalkan seluruhnya lewat savepoint.
"""
import pytz
from psycopg2 import IntegrityError

from odoo import fields, http
from odoo.exceptions import AccessError, MissingError, UserError
from odoo.http import request
from odoo.tools import mute_logger

from ..models.dashboard import ZONA
from ..models.pencari_kerja import PENDIDIKAN
from .isian import (IsianSalah, baca_foto, baca_isian, baca_kunci, bulat, daftar_nomor,
                    koordinat, nomor, pilihan, tanggal, teks, ya)

BATAS_DAFTAR = 30
JENIS_USAHA = ('umkm', 'pabrik', 'perusahaan', 'lainnya')
ASAL = ('giat', 'pengaduan', 'temuan')
PRIORITAS = ('1_rendah', '2_sedang', '3_tinggi')

TITIK = {'latitude': (koordinat(90), 'Lintang'), 'longitude': (koordinat(180), 'Bujur')}
SKEMA_GIAT = dict(TITIK, **{
    'tanggal': (tanggal, 'Tanggal'), 'desa_id': (nomor, 'Kalurahan'),
    'uraian': (teks(5000), 'Uraian'), 'aspirasi': (teks(5000), 'Aspirasi'),
    'peserta_instansi_ids': (daftar_nomor, 'Instansi peserta')})
SKEMA_MASALAH = dict(TITIK, **{
    'judul': (teks(200), 'Judul'), 'kategori_id': (nomor, 'Kategori'),
    'asal': (pilihan(*ASAL), 'Asal'), 'sambang_id': (nomor, 'Giat'),
    'desa_id': (nomor, 'Kalurahan'), 'uraian': (teks(5000), 'Uraian'),
    'prioritas': (pilihan(*PRIORITAS), 'Prioritas')})
SKEMA_PENCARI = {
    'name': (teks(100), 'Nama'), 'usia': (bulat(15, 99), 'Usia'),
    'jenis_kelamin': (pilihan('L', 'P'), 'Jenis kelamin'), 'desa_id': (nomor, 'Kalurahan'),
    'pendidikan': (pilihan(*dict(PENDIDIKAN)), 'Pendidikan'), 'kontak': (teks(50), 'Kontak'),
    'keahlian_ids': (daftar_nomor, 'Keahlian'), 'minat_ids': (daftar_nomor, 'Minat'),
    'persetujuan': (ya, 'Persetujuan warga'), 'sambang_id': (nomor, 'Giat')}
SKEMA_USAHA = dict(TITIK, **{
    'name': (teks(150), 'Nama usaha'), 'jenis': (pilihan(*JENIS_USAHA), 'Jenis'),
    'bidang': (teks(100), 'Bidang'), 'desa_id': (nomor, 'Kalurahan'),
    'alamat': (teks(200), 'Alamat'), 'narahubung': (teks(100), 'Narahubung'),
    'kontak': (teks(50), 'Kontak'), 'sambang_id': (nomor, 'Giat')})
SKEMA_KEBUTUHAN = {
    'usaha_id': (nomor, 'Usaha'), 'posisi': (teks(100), 'Posisi'),
    'jumlah': (bulat(1, 10000), 'Jumlah'), 'keahlian_ids': (daftar_nomor, 'Keahlian'),
    'pendidikan_min': (pilihan(*dict(PENDIDIKAN)), 'Pendidikan minimal'),
    'usia_min': (bulat(0, 99), 'Usia minimal'), 'usia_max': (bulat(0, 99), 'Usia maksimal'),
    'batas_waktu': (tanggal, 'Batas waktu')}
# Hanya tindakan lapangan. Verifikasi, disposisi, pengalihan, dan evaluasi tetap di backend.
AKSI_MASALAH = ('mulai', 'lapor', 'catat')
AKSI_TUGAS = ('mulai', 'selesai')


class TidakAda(Exception):
    pass


def jawab(data=None, status=200, galat=None):
    isi = {'ok': True, 'data': data} if galat is None else {'ok': False, 'galat': galat}
    return request.make_json_response(isi, status=status,
                                      headers=[('Cache-Control', 'no-store')])


def jalankan(fungsi):
    """Periksa pengguna, jalankan, dan terjemahkan kegagalan menjadi jawaban yang aman."""
    user = request.env.user
    peran = user.has_group('jogja_guyub.group_petugas') \
        or user.has_group('jogja_guyub.group_operator')
    if not peran or not user.guyub_instansi_id:
        return jawab(status=403, galat='Aplikasi lapangan hanya untuk Petugas dan Operator.')
    try:
        # Savepoint: bila satu bagian gagal, seluruh simpanan permintaan ini dibatalkan.
        # flush di dalamnya agar batasan database muncul di sini, bukan sesudah dijawab.
        with mute_logger('odoo.sql_db'), request.env.cr.savepoint():
            hasil = fungsi()
            request.env.flush_all()
        return jawab(hasil)
    except TidakAda:
        return jawab(status=404, galat='Data tidak ditemukan.')
    except AccessError:
        # Pesan bawaan Odoo bisa memuat rincian teknis, jadi tidak diteruskan
        return jawab(status=403, galat='Anda tidak berwenang untuk tindakan ini.')
    except MissingError:
        return jawab(status=404, galat='Data tidak ditemukan.')
    except IntegrityError:
        return jawab(status=400, galat='Data tidak memenuhi ketentuan atau sudah pernah dikirim.')
    except UserError as galat:
        return jawab(status=400, galat=str(galat))


def milik(model, record_id):
    """Record yang boleh dilihat pengguna. Yang tidak boleh dilihat dianggap tidak ada."""
    record = request.env[model].search([('id', '=', record_id)])
    if not record:
        raise TidakAda()
    return record


def hanya_polri():
    if request.env.user.guyub_instansi_id.pilar != 'POLRI':
        raise AccessError('Pendataan POLIRAN hanya untuk Polri.')


def sekali(rute, kunci, buat):
    """Jalankan buat() sekali untuk satu kunci kiriman; kirim ulang mendapat hasil yang sama."""
    Kiriman = request.env['guyub.kiriman'].sudo()
    kunci = baca_kunci(kunci)
    lama = Kiriman.search([('user_id', '=', request.env.uid), ('kunci', '=', kunci)])
    if lama:
        if lama.rute != rute:
            raise IsianSalah('Kunci kiriman sudah dipakai.')
        return lama.hasil_id
    catatan = Kiriman.create({'user_id': request.env.uid, 'kunci': kunci, 'rute': rute})
    catatan.flush_recordset()
    hasil_id = buat()
    catatan.hasil_id = hasil_id
    return hasil_id


def label(record, kolom):
    pilihan_kolom = dict(record._fields[kolom]._description_selection(record.env))
    return pilihan_kolom.get(record[kolom], '')


def waktu_wib(nilai):
    return pytz.utc.localize(nilai).astimezone(ZONA).strftime('%d/%m/%Y %H:%M') if nilai else ''


def ringkas_masalah(m):
    return {'id': m.id, 'nomor': m.name, 'judul': m.judul, 'state': m.state,
            'status': label(m, 'state'), 'kategori': m.kategori_id.name,
            'desa': m.desa_id.display_name,
            'tenggat': fields.Date.to_string(m.tenggat_utama) or '',
            'lewat_tenggat': m.lewat_tenggat}


def foto_url(model, record):
    # /web/image memeriksa hak baca record yang bersangkutan
    return '/web/image/%s/%d/foto' % (model, record.id)


def rincian_masalah(m):
    tombol = {nama: m['guyub_boleh_%s' % nama] for nama in ('mulai', 'lapor', 'catat')}
    return dict(
        ringkas_masalah(m), uraian=m.uraian, prioritas=label(m, 'prioritas'),
        pembuat=m.petugas_id.display_name, instansi=m.instansi_id.display_name,
        instansi_utama=m.instansi_utama_id.display_name or '',
        boleh=tombol,
        foto=[foto_url('guyub.masalah.foto', f) for f in m.foto_laporan_ids],
        tugas=[{
            'id': t.id, 'instansi': t.instansi_id.display_name, 'peran': label(t, 'peran'),
            'status': label(t, 'state'), 'state': t.state,
            'tenggat': fields.Date.to_string(t.tenggat) or '',
            'instruksi': t.instruksi or '', 'hasil': t.hasil or '',
            'petugas': t.petugas_id.display_name or '',
            'boleh': {'mulai': t.guyub_boleh_mulai, 'selesai': t.guyub_boleh_selesai},
        } for t in m.penugasan_ids if t.state != 'dibatalkan'],
        riwayat=[{
            'waktu': waktu_wib(p.waktu), 'oleh': p.user_id.display_name,
            'status': label(p, 'state_baru') if p.state_baru else '',
            'catatan': p.catatan or '',
            'foto': [foto_url('guyub.masalah.foto', f) for f in p.foto_ids],
        } for p in m.perkembangan_ids.sorted('id', reverse=True)])


class Lapangan(http.Controller):

    # ── Baca ──

    @http.route('/guyub/api/awal', type='http', auth='user', methods=['GET'])
    def awal(self):
        def isi():
            env = request.env
            user = env.user
            instansi = user.guyub_instansi_id
            polri = instansi.pilar == 'POLRI'
            Masalah = env['guyub.masalah']
            tugas = Masalah.search([('guyub_tugas_saya', '=', True)])
            hasil = {
                'csrf': request.csrf_token(),
                'pengguna': {'nama': user.name, 'instansi': instansi.display_name,
                             'pilar': instansi.pilar, 'pilar_nama': label(instansi, 'pilar'),
                             'peran': 'Operator' if user.has_group('jogja_guyub.group_operator')
                             else 'Petugas Lapangan'},
                'poliran': polri,
                'giat': {'jenis': 'Sambang' if polri else 'Komsos',
                         'boleh': instansi.pilar in ('POLRI', 'TNI')},
                'jumlah_tugas': len(tugas),
                'jumlah_lewat': len(tugas.filtered('lewat_tenggat')),
                'kategori': [[k.id, k.name] for k in env['guyub.kategori.masalah'].search([])],
                'prioritas': [list(p) for p in Masalah._fields['prioritas'].selection],
                'asal': [list(p) for p in Masalah._fields['asal'].selection],
                'desa_binaan': [[d.id, d.display_name] for d in user.guyub_desa_binaan_ids],
                'hari_ini': fields.Date.to_string(env['guyub.dashboard']._guyub_hari_ini()),
            }
            if polri:
                hasil.update(
                    pendidikan=[list(p) for p in PENDIDIKAN],
                    jenis_usaha=[list(p) for p in env['guyub.usaha']._fields['jenis'].selection],
                    keahlian=[[k.id, k.name] for k in env['guyub.keahlian'].search([])])
            return hasil
        return jalankan(isi)

    @http.route('/guyub/api/cari/<string:apa>', type='http', auth='user', methods=['GET'])
    def cari(self, apa, q='', **_lain):
        def isi():
            sumber = {'desa': 'guyub.desa', 'instansi': 'guyub.instansi', 'usaha': 'guyub.usaha'}
            if apa not in sumber:
                raise TidakAda()
            if apa == 'usaha':
                hanya_polri()
            kata = (q or '').strip()[:60]
            if len(kata) < 2:
                return []
            return [[i, nama] for i, nama in request.env[sumber[apa]].name_search(kata, limit=20)]
        return jalankan(isi)

    @http.route('/guyub/api/tugas', type='http', auth='user', methods=['GET'])
    def tugas(self):
        def isi():
            masalah = request.env['guyub.masalah'].search([('guyub_tugas_saya', '=', True)])
            urut = masalah.sorted(lambda m: (not m.lewat_tenggat,
                                             m.tenggat_utama or fields.Date.to_date('9999-12-31'),
                                             m.id))
            return [ringkas_masalah(m) for m in urut[:BATAS_DAFTAR]]
        return jalankan(isi)

    @http.route('/guyub/api/masalah', type='http', auth='user', methods=['GET'])
    def daftar_masalah(self):
        def isi():
            masalah = request.env['guyub.masalah'].search(
                [('petugas_id', '=', request.env.uid)], limit=BATAS_DAFTAR)
            return [ringkas_masalah(m) for m in masalah]
        return jalankan(isi)

    @http.route('/guyub/api/masalah/<int:masalah_id>', type='http', auth='user', methods=['GET'])
    def satu_masalah(self, masalah_id):
        return jalankan(lambda: rincian_masalah(milik('guyub.masalah', masalah_id)))

    @http.route('/guyub/api/giat', type='http', auth='user', methods=['GET'])
    def daftar_giat(self):
        def isi():
            giat = request.env['guyub.sambang'].search(
                [('petugas_id', '=', request.env.uid)], limit=BATAS_DAFTAR)
            return [{'id': g.id, 'nomor': g.name, 'tanggal': fields.Date.to_string(g.tanggal),
                     'jenis': label(g, 'jenis'), 'desa': g.desa_id.display_name,
                     'desa_id': g.desa_id.id,
                     'uraian': g.uraian[:140], 'foto': len(g.foto_ids)} for g in giat]
        return jalankan(isi)

    @http.route('/guyub/api/pencari', type='http', auth='user', methods=['GET'])
    def daftar_pencari(self):
        def isi():
            hanya_polri()
            # Dibatasi pada data yang diinput sendiri walaupun perannya boleh melihat lebih
            warga = request.env['guyub.pencari.kerja'].search(
                [('petugas_id', '=', request.env.uid)], limit=BATAS_DAFTAR)
            return [{'id': w.id, 'nama': w.name, 'usia': w.usia, 'desa': w.desa_id.display_name,
                     'status': label(w, 'state')} for w in warga]
        return jalankan(isi)

    @http.route('/guyub/api/usaha', type='http', auth='user', methods=['GET'])
    def daftar_usaha(self):
        def isi():
            hanya_polri()
            usaha = request.env['guyub.usaha'].search(
                [('petugas_id', '=', request.env.uid)], limit=BATAS_DAFTAR, order='id desc')
            return [{'id': u.id, 'nama': u.name, 'jenis': label(u, 'jenis'),
                     'desa': u.desa_id.display_name,
                     'kebutuhan': len(u.kebutuhan_ids)} for u in usaha]
        return jalankan(isi)

    # ── Kirim (token CSRF diperiksa Odoo) ──

    def _kirim(self, rute, kunci, buat):
        return jalankan(lambda: {'id': sekali(rute, kunci, buat)})

    @http.route('/guyub/api/giat/baru', type='http', auth='user', methods=['POST'])
    def kirim_giat(self, data=None, kunci=None, **_lain):
        berkas = request.httprequest.files.getlist('foto')

        def buat():
            isi = baca_isian(data, SKEMA_GIAT, wajib=('desa_id', 'uraian'))
            foto = baca_foto(berkas)
            peserta = isi.pop('peserta_instansi_ids', [])
            isi = {k: v for k, v in isi.items() if k != 'tanggal' or v}
            giat = request.env['guyub.sambang'].create(
                dict(isi, peserta_instansi_ids=[(6, 0, peserta)]))
            if foto:
                request.env['guyub.sambang.foto'].create(
                    [{'sambang_id': giat.id, 'foto': satu} for satu in foto])
            return giat.id
        return self._kirim('giat', kunci, buat)

    @http.route('/guyub/api/masalah/baru', type='http', auth='user', methods=['POST'])
    def kirim_masalah(self, data=None, kunci=None, **_lain):
        berkas = request.httprequest.files.getlist('foto')

        def buat():
            isi = baca_isian(data, SKEMA_MASALAH,
                             wajib=('judul', 'kategori_id', 'asal', 'desa_id', 'uraian'))
            if not isi.get('prioritas'):
                isi.pop('prioritas', None)
            foto = baca_foto(berkas)
            if isi.get('sambang_id'):
                milik('guyub.sambang', isi['sambang_id'])
            masalah = request.env['guyub.masalah'].create(isi)
            if foto:
                request.env['guyub.masalah.foto'].create(
                    [{'masalah_id': masalah.id, 'foto': satu} for satu in foto])
            return masalah.id
        return self._kirim('masalah', kunci, buat)

    @http.route('/guyub/api/masalah/<int:masalah_id>/<string:aksi>', type='http', auth='user',
                methods=['POST'])
    def aksi_masalah(self, masalah_id, aksi, data=None, kunci=None, **_lain):
        berkas = request.httprequest.files.getlist('foto')

        def buat():
            if aksi not in AKSI_MASALAH:
                raise TidakAda()
            isi = baca_isian(data, {'teks': (teks(5000), 'Isian')})
            masalah = milik('guyub.masalah', masalah_id)
            foto = [{'foto': satu} for satu in baca_foto(berkas)]
            if aksi == 'mulai':
                masalah.action_mulai_tangani()
            elif aksi == 'lapor':
                masalah.action_lapor_hasil(isi.get('teks') or '', foto)
            else:
                masalah.action_catat_perkembangan(isi.get('teks') or '', foto)
            return masalah.id
        return self._kirim('masalah-%s-%d' % (aksi, masalah_id), kunci, buat)

    @http.route('/guyub/api/tugas/<int:tugas_id>/<string:aksi>', type='http', auth='user',
                methods=['POST'])
    def aksi_tugas(self, tugas_id, aksi, data=None, kunci=None, **_lain):
        berkas = request.httprequest.files.getlist('foto')

        def buat():
            if aksi not in AKSI_TUGAS:
                raise TidakAda()
            isi = baca_isian(data, {'teks': (teks(5000), 'Isian')})
            tugas = milik('guyub.penugasan', tugas_id)
            foto = [{'foto': satu} for satu in baca_foto(berkas)]
            if aksi == 'mulai':
                tugas.action_mulai_tugas()
            else:
                tugas.action_selesai_tugas(isi.get('teks') or '', foto)
            return tugas.masalah_id.id
        return self._kirim('tugas-%s-%d' % (aksi, tugas_id), kunci, buat)

    @http.route('/guyub/api/pencari/baru', type='http', auth='user', methods=['POST'])
    def kirim_pencari(self, data=None, kunci=None, **_lain):
        def buat():
            hanya_polri()
            isi = baca_isian(data, SKEMA_PENCARI, wajib=(
                'name', 'usia', 'jenis_kelamin', 'desa_id', 'pendidikan', 'persetujuan'))
            for kolom in ('keahlian_ids', 'minat_ids'):
                isi[kolom] = [(6, 0, isi.get(kolom, []))]
            if isi.get('sambang_id'):
                milik('guyub.sambang', isi['sambang_id'])
            return request.env['guyub.pencari.kerja'].create(isi).id
        return self._kirim('pencari', kunci, buat)

    @http.route('/guyub/api/usaha/baru', type='http', auth='user', methods=['POST'])
    def kirim_usaha(self, data=None, kunci=None, **_lain):
        def buat():
            hanya_polri()
            isi = baca_isian(data, SKEMA_USAHA, wajib=('name', 'jenis', 'desa_id'))
            if isi.get('sambang_id'):
                milik('guyub.sambang', isi['sambang_id'])
            return request.env['guyub.usaha'].create(isi).id
        return self._kirim('usaha', kunci, buat)

    @http.route('/guyub/api/kebutuhan/baru', type='http', auth='user', methods=['POST'])
    def kirim_kebutuhan(self, data=None, kunci=None, **_lain):
        def buat():
            hanya_polri()
            isi = baca_isian(data, SKEMA_KEBUTUHAN, wajib=('usaha_id', 'posisi', 'jumlah'))
            milik('guyub.usaha', isi['usaha_id'])
            isi['keahlian_ids'] = [(6, 0, isi.get('keahlian_ids', []))]
            return request.env['guyub.kebutuhan.kerja'].create(isi).id
        return self._kirim('kebutuhan', kunci, buat)
