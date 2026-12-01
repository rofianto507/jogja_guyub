"""Perhitungan dashboard pimpinan.

Model abstrak tidak punya hak akses bawaan, sehingga setiap metode publik di sini
memeriksa sendiri perannya. Angka dihitung dengan sudo agar sama bagi semua yang
berhak, karena itu:
- klien hanya memilih dari filter yang sudah ditentukan, tidak pernah mengirim domain;
- yang dikembalikan hanya angka, kecuali daftar lewat tenggat dan titik peta yang dibaca
  dengan hak pengguna itu sendiri;
- kinerja per satuan hanya untuk Pimpinan dan Operator (satuannya dan bawahannya) serta
  Posko dan Administrator (semua);
- angka POLIRAN tidak dikirim sama sekali kepada yang tidak berhak.
"""
from collections import Counter
from datetime import datetime, time, timedelta

import pytz
from dateutil.relativedelta import relativedelta

from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError

from .instansi import PILAR
from .masalah import STATUS

# Satu zona waktu untuk semua pengguna, agar angkanya sama
ZONA = pytz.timezone('Asia/Jakarta')
PERIODE = [('semua', 'Semua Waktu'), ('bulan_ini', 'Bulan Ini'), ('3_bulan', '3 Bulan Terakhir'),
           ('tahun_ini', 'Tahun Ini'), ('12_bulan', '12 Bulan Terakhir')]
TINGKAT_WILAYAH = {'diy': None, 'kabupaten': 'guyub.kabupaten', 'kecamatan': 'guyub.kecamatan',
                   'desa': 'guyub.desa'}
JALUR_DESA = {'kabupaten': 'desa_id.kabupaten_id', 'kecamatan': 'desa_id.kecamatan_id',
              'desa': 'desa_id'}
FILTER_SAH = ('periode', 'tingkat', 'wilayah_id', 'pilar', 'kategori_id')
LAPISAN_UMUM = [('masalah', 'Semua Permasalahan'), ('kamtibmas', 'Gangguan Kamtibmas'),
                ('sosek', 'Masalah Sosial-Ekonomi'), ('giat', 'Giat Lapangan'),
                ('capaian', 'Capaian Selesai (%)')]
LAPISAN_POLIRAN = [('pencari', 'Pencari Kerja'), ('kebutuhan', 'Kebutuhan Tenaga Kerja')]
BATAS_DAFTAR = 20
BATAS_TITIK = 500
# Satuan kewilayahan yang mencatat giat; satuan tingkat DIY tidak diperingkat
PILAR_SATUAN = ('POLRI', 'TNI')
TINGKAT_SATUAN = ('KABUPATEN', 'KECAMATAN')


def hari_wib(waktu):
    """Tanggal WIB dari datetime UTC yang disimpan Odoo."""
    return pytz.utc.localize(waktu).astimezone(ZONA).date()


def awal_hari_utc(tanggal):
    return ZONA.localize(datetime.combine(tanggal, time.min)).astimezone(pytz.utc) \
        .replace(tzinfo=None)


def persen(bagian, seluruh):
    # None berarti belum ada yang bisa dinilai, berbeda dari 0 persen
    return round(100.0 * bagian / seluruh, 1) if seluruh else None


class Dashboard(models.AbstractModel):
    _name = 'guyub.dashboard'
    _description = 'Dashboard Guyub'

    # ── Pemeriksaan ──

    def _guyub_cek_pengguna(self):
        if not (self.env.su or self.env.user.has_group('jogja_guyub.group_user')):
            raise AccessError('Dashboard hanya untuk pengguna Guyub.')

    def _guyub_boleh_poliran(self):
        user = self.env.user
        return bool(user.has_group('jogja_guyub.group_posko')
                    or user.has_group('jogja_guyub.group_admin')
                    or user.sudo().guyub_instansi_id.pilar == 'POLRI')

    def _guyub_filter(self, saring):
        """Ubah isian klien menjadi nilai yang sudah diperiksa."""
        saring = dict(saring or {})
        asing = set(saring) - set(FILTER_SAH)
        if asing:
            raise UserError('Filter tidak dikenal: %s.' % ', '.join(sorted(map(str, asing))))
        periode = saring.get('periode') or 'semua'
        tingkat = saring.get('tingkat') or 'diy'
        pilar = saring.get('pilar') or False
        if periode not in dict(PERIODE) or tingkat not in TINGKAT_WILAYAH \
                or (pilar and pilar not in dict(PILAR)):
            raise UserError('Nilai filter tidak sah.')

        def baris(model, nilai):
            if not isinstance(nilai, int) or isinstance(nilai, bool):
                raise UserError('Nilai filter tidak sah.')
            record = self.env[model].sudo().browse(nilai).exists()
            if not record:
                raise UserError('Nilai filter tidak ditemukan.')
            return record

        wilayah = baris(TINGKAT_WILAYAH[tingkat], saring.get('wilayah_id')) \
            if tingkat != 'diy' else None
        kategori = baris('guyub.kategori.masalah', saring['kategori_id']) \
            if saring.get('kategori_id') else None
        return {'periode': periode, 'tingkat': tingkat, 'wilayah': wilayah, 'pilar': pilar,
                'kategori': kategori, 'mulai': self._guyub_mulai(periode)}

    @api.model
    def _guyub_hari_ini(self):
        return hari_wib(fields.Datetime.now())

    @api.model
    def _guyub_mulai(self, periode):
        hari_ini = self._guyub_hari_ini()
        awal_bulan = hari_ini.replace(day=1)
        return {
            'semua': None,
            'bulan_ini': awal_bulan,
            '3_bulan': awal_bulan - relativedelta(months=2),
            'tahun_ini': hari_ini.replace(month=1, day=1),
            '12_bulan': awal_bulan - relativedelta(months=11),
        }[periode]

    def _guyub_syarat_wilayah(self, saring, awalan=''):
        if saring['tingkat'] == 'diy':
            return []
        return [(awalan + JALUR_DESA[saring['tingkat']], '=', saring['wilayah'].id)]

    def _guyub_anak_wilayah(self, tingkat, wilayah):
        """Wilayah yang diwarnai di peta: satu tingkat di bawah pilihan."""
        env = self.env
        if tingkat == 'diy':
            return env['guyub.kabupaten'].search([]), 'kabupaten'
        if tingkat == 'kabupaten':
            return wilayah.sudo(False).kecamatan_ids, 'kecamatan'
        if tingkat == 'kecamatan':
            return wilayah.sudo(False).desa_ids, 'desa'
        return wilayah.sudo(False), 'desa'

    @api.model
    def _guyub_kunci_anak(self, desa, tingkat_anak):
        if tingkat_anak == 'kabupaten':
            return desa.kabupaten_id.id
        return desa.kecamatan_id.id if tingkat_anak == 'kecamatan' else desa.id

    # ── Pengambilan data ──

    def _guyub_masalah(self, saring, pakai_kategori=True, pakai_periode=True):
        syarat = self._guyub_syarat_wilayah(saring)
        if saring['pilar']:
            syarat.append(('instansi_id.pilar', '=', saring['pilar']))
        if pakai_kategori and saring['kategori']:
            syarat.append(('kategori_id', '=', saring['kategori'].id))
        if pakai_periode and saring['mulai']:
            syarat.append(('create_date', '>=', awal_hari_utc(saring['mulai'])))
        return self.env['guyub.masalah'].sudo().search(syarat)

    def _guyub_giat(self, saring, pakai_periode=True):
        syarat = self._guyub_syarat_wilayah(saring)
        if saring['pilar']:
            syarat.append(('instansi_id.pilar', '=', saring['pilar']))
        if pakai_periode and saring['mulai']:
            syarat.append(('tanggal', '>=', saring['mulai']))
        return self.env['guyub.sambang'].sudo().search(syarat)

    @api.model
    def _guyub_pilar_giat(self, giat):
        instansi = giat.instansi_id | giat.peserta_instansi_ids \
            | giat.peserta_user_ids.guyub_instansi_id
        return set(instansi.mapped('pilar'))

    @api.model
    def _guyub_tepat_tenggat(self, masalah):
        """Laporan hasil terakhir instansi utama tidak melewati tenggatnya."""
        tugas = masalah.penugasan_ids.filtered(
            lambda t: t.peran == 'utama' and t.state != 'dibatalkan')[:1]
        laporan = masalah.perkembangan_ids.filtered(lambda p: p.state_baru == 'evaluasi')
        if not tugas.tenggat or not laporan:
            return False
        return hari_wib(max(laporan.mapped('waktu'))) <= tugas.tenggat

    def _guyub_capaian(self, masalah):
        sah = masalah.filtered(lambda m: m.state not in ('baru', 'ditolak'))
        selesai = sah.filtered(lambda m: m.state == 'selesai')
        tepat = selesai.filtered(self._guyub_tepat_tenggat)
        return {'terverifikasi': len(sah), 'selesai': len(selesai), 'tepat': len(tepat),
                'persen_selesai': persen(len(selesai), len(sah)),
                'persen_tepat': persen(len(tepat), len(selesai))}

    def _guyub_poliran(self, saring):
        """Data POLIRAN menurut tempat tinggal pencari kerja; kebutuhan menurut usaha."""
        env = self.env(su=True)
        warga = env['guyub.pencari.kerja'].search(self._guyub_syarat_wilayah(saring))
        batas = awal_hari_utc(saring['mulai']) if saring['mulai'] else None

        def dalam_periode(waktu):
            return batas is None or (waktu and waktu >= batas)

        didata = warga.filtered(lambda p: dalam_periode(p.create_date))
        peserta = warga.filtered(lambda p: any(
            s.state != 'batal' and dalam_periode(s.create_date) for s in p.peserta_ids))
        terserap = warga.filtered(lambda p: any(
            s.state == 'diterima' and dalam_periode(s.tanggal_putus) for s in p.penyaluran_ids))

        # Kebutuhan yang masih terbuka adalah keadaan sekarang, tidak disaring periode
        hari_ini = self._guyub_hari_ini()
        butuh = env['guyub.kebutuhan.kerja'].search(
            self._guyub_syarat_wilayah(saring)
            + [('state', '=', 'dibuka'), ('usaha_id.active', '=', True),
               '|', ('batas_waktu', '=', False), ('batas_waktu', '>=', hari_ini)])
        sisa = {b.id: max(0, b.jumlah - b._guyub_diterima()) for b in butuh}
        lulus = warga.filtered(lambda p: any(
            s.state == 'lulus' and dalam_periode(s.waktu_catat) for s in p.peserta_ids))
        return didata, peserta, lulus, terserap, butuh, sisa

    def _guyub_tren(self, saring):
        """Dua belas bulan terakhir, mengikuti filter selain periode."""
        awal = self._guyub_mulai('12_bulan')
        bulan = [(awal + relativedelta(months=n)).strftime('%Y-%m') for n in range(12)]
        giat = Counter(g.tanggal.strftime('%Y-%m')
                       for g in self._guyub_giat(saring, pakai_periode=False))
        masalah = Counter(hari_wib(m.create_date).strftime('%Y-%m')
                          for m in self._guyub_masalah(saring, pakai_periode=False)
                          if m.state != 'ditolak')
        return {'bulan': bulan, 'giat': [giat[b] for b in bulan],
                'masalah': [masalah[b] for b in bulan]}

    def _guyub_lewat_tenggat(self, saring):
        """Dibaca dengan hak pengguna sendiri, tidak memakai sudo."""
        Masalah = self.env['guyub.masalah']
        if not Masalah.has_access('read'):
            return {'jumlah': 0, 'baris': []}
        syarat = self._guyub_syarat_wilayah(saring) + [('lewat_tenggat', '=', True)]
        if saring['pilar']:
            syarat.append(('instansi_id.pilar', '=', saring['pilar']))
        if saring['kategori']:
            syarat.append(('kategori_id', '=', saring['kategori'].id))
        hari_ini = fields.Date.context_today(self)
        baris = []
        for masalah in Masalah.search(syarat):
            telat = masalah.penugasan_ids.filtered(
                lambda t: t.state in ('ditugaskan', 'dikerjakan') and t.tenggat
                and t.tenggat < hari_ini).sorted('tenggat')[:1]
            if telat:
                baris.append({
                    'id': masalah.id, 'nomor': masalah.name, 'judul': masalah.judul,
                    'instansi': telat.instansi_id.display_name,
                    'tenggat': fields.Date.to_string(telat.tenggat),
                    'hari': (hari_ini - telat.tenggat).days})
        baris.sort(key=lambda b: (-b['hari'], b['nomor']))
        return {'jumlah': len(baris), 'baris': baris[:BATAS_DAFTAR]}

    # ── Kinerja satuan ──

    def _guyub_cakupan_kinerja(self):
        """Instansi yang kinerjanya boleh dilihat; None berarti tidak boleh sama sekali."""
        user = self.env.user
        Instansi = self.env['guyub.instansi'].sudo()
        if self.env.su or user.has_group('jogja_guyub.group_posko') \
                or user.has_group('jogja_guyub.group_admin'):
            return Instansi.search([])
        unit = user.sudo().guyub_instansi_id
        if unit and (user.has_group('jogja_guyub.group_pimpinan')
                     or user.has_group('jogja_guyub.group_operator')):
            return Instansi.search([('id', 'child_of', unit.id)])
        return None

    @api.model
    def _guyub_terlambat(self, masalah, hari_ini):
        """Tugas instansi utama masih berjalan dan tenggatnya sudah lewat."""
        return any(t.peran == 'utama' and t.state in ('ditugaskan', 'dikerjakan') and t.tenggat
                   and t.tenggat < hari_ini for t in masalah.penugasan_ids)

    def _guyub_kinerja_satuan(self, cakupan, saring, masalah, giat, hari_ini):
        """Satu baris per satuan; angka satuan atas sudah memuat satuan bawahannya."""
        semua = self.env['guyub.instansi'].sudo().with_context(active_test=False).search([])
        pilar = (saring['pilar'],) if saring['pilar'] else PILAR_SATUAN
        satuan = cakupan.filtered(lambda i: i.pilar in pilar and i.pilar in PILAR_SATUAN
                                  and i.tingkat in TINGKAT_SATUAN)
        kolaborasi = {g.id for g in giat if len(self._guyub_pilar_giat(g)) >= 2}

        def silsilah(unit):
            atasan = [int(i) for i in unit.parent_path.split('/') if i]
            return satuan.browse(atasan).filtered(lambda i: i in satuan)

        baris = []
        for unit in satuan:
            bawahan = set(semua.filtered(
                lambda i: i.parent_path.startswith(unit.parent_path)).ids)
            milik_giat = giat.filtered(lambda g: g.instansi_id.id in bawahan)
            laporan = masalah.filtered(lambda m: m.instansi_id.id in bawahan)
            capaian = self._guyub_capaian(laporan)
            jalur = silsilah(unit)
            baris.append({
                'id': unit.id, 'nama': unit.name, 'pilar': unit.pilar,
                'jenjang': len(jalur) - 1,
                'urutan': [list(PILAR_SATUAN).index(unit.pilar)] + [a.name for a in jalur],
                'giat': len(milik_giat),
                'kolaborasi': len(kolaborasi & set(milik_giat.ids)),
                'laporan': len(laporan), 'selesai': capaian['selesai'],
                'persen_selesai': capaian['persen_selesai'],
                'persen_tepat': capaian['persen_tepat'],
                'lewat': sum(1 for m in laporan if self._guyub_terlambat(m, hari_ini)),
            })
        baris.sort(key=lambda b: (b['urutan'][0], b['urutan'][1:]))
        for satu in baris:
            del satu['urutan']
        return baris

    def _guyub_kinerja_penanggung_jawab(self, cakupan, masalah, hari_ini):
        """Menurut instansi utama, untuk laporan yang dicatat atau ditangani dalam cakupan."""
        ids = set(cakupan.ids)
        ditangani = masalah.filtered(lambda m: m.instansi_utama_id and (
            m.instansi_id.id in ids or m.instansi_utama_id.id in ids))
        baris = []
        for unit in ditangani.instansi_utama_id:
            milik = ditangani.filtered(lambda m: m.instansi_utama_id == unit)
            selesai = milik.filtered(lambda m: m.state == 'selesai')
            tepat = selesai.filtered(self._guyub_tepat_tenggat)
            baris.append({
                'id': unit.id, 'nama': unit.name, 'ditugasi': len(milik),
                'selesai': len(selesai), 'belum': len(milik) - len(selesai),
                'persen_selesai': persen(len(selesai), len(milik)),
                'persen_tepat': persen(len(tepat), len(selesai)),
                'lewat': sum(1 for m in milik if self._guyub_terlambat(m, hari_ini)),
            })
        baris.sort(key=lambda b: (-b['lewat'], -b['ditugasi'], b['nama']))
        return baris

    def _guyub_kinerja(self, saring, masalah, giat):
        cakupan = self._guyub_cakupan_kinerja()
        if cakupan is None:
            return False
        hari_ini = self._guyub_hari_ini()
        return {
            'satuan': self._guyub_kinerja_satuan(cakupan, saring, masalah, giat, hari_ini),
            'penanggung_jawab': self._guyub_kinerja_penanggung_jawab(cakupan, masalah, hari_ini),
        }

    # ── Titik peta ──

    def _guyub_baca_titik(self, model, syarat, rincian):
        """Dibaca dengan hak pengguna sendiri, tidak memakai sudo."""
        Model = self.env[model]
        if not Model.has_access('read'):
            return {'jumlah': 0, 'baris': []}
        syarat = syarat + [('latitude', '!=', 0), ('longitude', '!=', 0)]
        baris = []
        for rec in Model.search(syarat, order='id desc', limit=BATAS_TITIK):
            # Judul dan uraian tidak dikirim; rinciannya dibuka lewat formulir
            baris.append(dict(rincian(rec), id=rec.id, lintang=rec.latitude, bujur=rec.longitude,
                              nomor=rec.name, desa=rec.desa_id.display_name))
        return {'jumlah': Model.search_count(syarat), 'baris': baris}

    # ── Metode publik ──

    @api.model
    def titik(self, saring=None):
        """Titik lokasi permasalahan dan giat untuk peta."""
        self._guyub_cek_pengguna()
        saring = self._guyub_filter(saring)
        dasar = self._guyub_syarat_wilayah(saring)
        if saring['pilar']:
            dasar.append(('instansi_id.pilar', '=', saring['pilar']))
        masalah = dasar + [('state', '!=', 'ditolak')]
        if saring['kategori']:
            masalah.append(('kategori_id', '=', saring['kategori'].id))
        giat = list(dasar)
        if saring['mulai']:
            masalah.append(('create_date', '>=', awal_hari_utc(saring['mulai'])))
            giat.append(('tanggal', '>=', saring['mulai']))
        status = dict(STATUS)
        jenis = dict(self.env['guyub.sambang']._fields['jenis']._description_selection(self.env))
        return {
            'masalah': self._guyub_baca_titik('guyub.masalah', masalah, lambda m: {
                'keterangan': status[m.state], 'selesai': m.state == 'selesai'}),
            'giat': self._guyub_baca_titik('guyub.sambang', giat, lambda g: {
                'keterangan': '%s %s' % (jenis.get(g.jenis, ''), g.tanggal.strftime('%d/%m/%Y'))}),
        }

    @api.model
    def pilihan(self):
        """Isi daftar filter."""
        self._guyub_cek_pengguna()
        boleh = self._guyub_boleh_poliran()
        return {
            'periode': PERIODE, 'pilar': PILAR,
            'kategori': [(k.id, k.name) for k in self.env['guyub.kategori.masalah'].search([])],
            'lapisan': LAPISAN_UMUM + (LAPISAN_POLIRAN if boleh else []),
            'boleh_poliran': boleh,
        }

    @api.model
    def ambil(self, saring=None):
        self._guyub_cek_pengguna()
        saring = self._guyub_filter(saring)
        anak, tingkat_anak = self._guyub_anak_wilayah(saring['tingkat'], saring['wilayah'])
        ids = anak.ids
        kategori = {nama: self.env.ref('jogja_guyub.kategori_%s' % nama).id
                    for nama in ('kamtibmas', 'sosial', 'ekonomi')}

        def per_wilayah(pasangan):
            hitung = Counter()
            for desa, nilai in pasangan:
                hitung[self._guyub_kunci_anak(desa, tingkat_anak)] += nilai
            return {i: hitung[i] for i in ids}

        masalah = self._guyub_masalah(saring)
        tercatat = masalah.filtered(lambda m: m.state != 'ditolak')
        selesai = tercatat.filtered(lambda m: m.state == 'selesai')
        # Lapisan Kamtibmas dan sosial-ekonomi punya kategorinya sendiri
        semua_kategori = self._guyub_masalah(saring, pakai_kategori=False)
        sah = semua_kategori.filtered(lambda m: m.state not in ('baru', 'ditolak'))
        kamtibmas = sah.filtered(lambda m: m.kategori_id.id == kategori['kamtibmas'])
        sosek = sah.filtered(
            lambda m: m.kategori_id.id in (kategori['sosial'], kategori['ekonomi']))

        giat = self._guyub_giat(saring)
        pilar_giat = [len(self._guyub_pilar_giat(g)) for g in giat]
        capaian_total = self._guyub_capaian(masalah)
        angka = {
            # Sama dengan lapisan peta Kamtibmas: hanya yang sudah diverifikasi
            'kamtibmas': len(kamtibmas),
            'kamtibmas_selesai': len(kamtibmas.filtered(lambda m: m.state == 'selesai')),
            'terverifikasi': capaian_total['terverifikasi'],
            'persen_terverifikasi': persen(capaian_total['terverifikasi'], len(tercatat)),
            'sambang': len(giat.filtered(lambda g: g.jenis == 'sambang')),
            'giat': len(giat),
            'kolaborasi': sum(1 for n in pilar_giat if n >= 2),
            'kolaborasi_lengkap': sum(1 for n in pilar_giat if n >= 3),
            'masalah': len(tercatat), 'selesai': len(selesai),
            'belum': len(tercatat) - len(selesai),
        }

        capaian = []
        for wilayah in anak:
            milik = masalah.filtered(
                lambda m: self._guyub_kunci_anak(m.desa_id, tingkat_anak) == wilayah.id)
            capaian.append(dict(self._guyub_capaian(milik), id=wilayah.id, nama=wilayah.name))

        peta = {
            'masalah': per_wilayah((m.desa_id, 1) for m in tercatat),
            'kamtibmas': per_wilayah((m.desa_id, 1) for m in kamtibmas),
            'sosek': per_wilayah((m.desa_id, 1) for m in sosek),
            'giat': per_wilayah((g.desa_id, 1) for g in giat),
            'capaian': {c['id']: c['persen_selesai'] for c in capaian},
        }

        if self._guyub_boleh_poliran():
            didata, peserta, lulus, terserap, butuh, sisa = self._guyub_poliran(saring)
            angka.update({
                'pencari': len(didata),
                'pencari_baru': len(didata.filtered(lambda p: p.state == 'baru')),
                'pencari_terverifikasi': len(didata.filtered(
                    lambda p: p.state == 'terverifikasi')),
                'peserta': len(peserta), 'lulus': len(lulus), 'terserap': len(terserap),
                'kebutuhan': sum(sisa.values()),
            })
            peta['pencari'] = per_wilayah((p.desa_id, 1) for p in didata)
            peta['kebutuhan'] = per_wilayah((b.desa_id, sisa[b.id]) for b in butuh)

        nama_kategori = {k.id: k.name for k in tercatat.kategori_id}
        per_kategori = Counter(m.kategori_id.id for m in tercatat)
        per_status = Counter(m.state for m in tercatat)

        wilayah = saring['wilayah']
        return {
            'wilayah': {'tingkat': saring['tingkat'], 'id': wilayah.id if wilayah else False,
                        'nama': wilayah.name if wilayah else 'D.I. Yogyakarta'},
            'tingkat_anak': tingkat_anak,
            'anak': [{'id': a.id, 'nama': a.name} for a in anak],
            'angka': angka,
            'capaian_total': capaian_total,
            'kinerja': self._guyub_kinerja(saring, tercatat, giat),
            'capaian': capaian,
            'peta': peta,
            'per_kategori': [{'nama': nama_kategori[i], 'jumlah': n}
                             for i, n in per_kategori.most_common()],
            'per_status': [{'kunci': kode, 'nama': label, 'jumlah': per_status[kode]}
                           for kode, label in STATUS if kode != 'ditolak'],
            'tren': self._guyub_tren(saring),
            'lewat_tenggat': self._guyub_lewat_tenggat(saring),
        }

    @api.model
    def geometri(self, tingkat='diy', wilayah_id=False):
        """Batas wilayah satu tingkat di bawah pilihan, agar tidak dikirim sekaligus."""
        self._guyub_cek_pengguna()
        saring = self._guyub_filter({'tingkat': tingkat, 'wilayah_id': wilayah_id})
        anak, tingkat_anak = self._guyub_anak_wilayah(saring['tingkat'], saring['wilayah'])
        return {'tingkat_anak': tingkat_anak,
                'wilayah': [{'id': a.id, 'nama': a.name, 'geometry': a.geometry} for a in anak]}
