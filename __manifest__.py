{
    'name': 'Guyub',
    'version': '19.0.1.18.0',
    'summary': 'Kolaborasi Polri, TNI, Pemerintah Daerah, dan masyarakat D.I. Yogyakarta',
    'description': """
Guyub - Satu Data, Satu Gerak, Bersama Menjaga Yogyakarta.

Prototipe platform kolaborasi tiga pilar (Polri, TNI, Pemerintah Daerah).

Tahap A: wilayah D.I. Yogyakarta, instansi tiga pilar, peran pengguna, dan akun demo.
Tahap B1: data dan hak akses sambang, pencari kerja, usaha, dan kebutuhan tenaga kerja.
Tahap B2: tampilan, verifikasi pencari kerja, penanda data serupa, dan data demo pendataan.
Tahap B3: giat lapangan Polri (Sambang) dan Babinsa (Komsos) dengan pelaporan bertingkat.
Tahap D1: data dan hak akses pengaduan dan permasalahan.
Tahap D2: alur verifikasi, disposisi, penanganan, dan evaluasi permasalahan.
Tahap D3: tampilan permasalahan, Tugas Saya, dan data demo permasalahan.
Tahap C1: data, hak akses, dan alur pelatihan serta penyaluran tenaga kerja.
Tahap C2: tampilan pelatihan, pencarian kandidat, rekap kekurangan keahlian, dan data demo.
Tahap E1: perhitungan indikator dashboard pimpinan.
Tahap E2: layar dashboard dengan filter, kartu angka, dan peta bertingkat.
Tahap E3: grafik, daftar lewat tenggat, dan tabel capaian wilayah.
Tahap F1: jalur data aplikasi lapangan.
Tahap F2: halaman aplikasi lapangan dengan Beranda dan Tugas.
Hanya mencakup giat dan permasalahan umum; perkara rahasia tidak dicatat di sistem ini.
""",
    'category': 'Tools',
    'author': 'Cv Sel Studio',
    'website': 'https://selstudio.id',
    'depends': ['base', 'web', 'mail'],
    'data': [
        'security/security.xml',
        'security/ir.model.access.csv',
        'security/rules.xml',
        'security/rules_masalah.xml',
        'security/rules_poliran.xml',
        'data/sequence.xml',
        'data/keahlian.xml',
        'data/kategori_masalah.xml',
        'data/wilayah_diy.xml',
        'views/wilayah_views.xml',
        'views/instansi_views.xml',
        'views/res_users_views.xml',
        'views/sambang_views.xml',
        'views/pencari_kerja_views.xml',
        'views/usaha_views.xml',
        'views/masalah_views.xml',
        'views/poliran_views.xml',
        'views/dashboard_views.xml',
        'views/lapangan_templates.xml',
        'views/menu.xml',
    ],
    # Leaflet dan ECharts tidak dimasukkan ke bundel; dimuat dashboard hanya bila belum tersedia
    'assets': {
        'web.assets_backend': [
            'jogja_guyub/static/src/dashboard/dashboard.css',
            'jogja_guyub/static/src/dashboard/dashboard.xml',
            'jogja_guyub/static/src/dashboard/dashboard_grafik.js',
            'jogja_guyub/static/src/dashboard/dashboard_angka.js',
            'jogja_guyub/static/src/dashboard/dashboard.js',
        ],
    },
    'demo': [
        'demo/00_instansi.xml',
        'demo/01_users.xml',
        'demo/02_pendataan.xml',
        'demo/03_giat_tni.xml',
        'demo/04_masalah.xml',
        'demo/05_poliran.xml',
        'demo/06_wilayah.xml',
    ],
    'installable': True,
    'application': True,
    'license': 'LGPL-3',
}
