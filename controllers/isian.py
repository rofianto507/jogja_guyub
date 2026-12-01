"""Pemeriksaan isian dan foto dari aplikasi lapangan. Semua yang datang dari ponsel tidak tepercaya.

Tiap rute menyebut field yang diterimanya. Field lain ditolak, sehingga klien tidak bisa
menyisipkan pendata, status, atau kolom terlindung lainnya.
"""
import base64
import io
import json
import re

from PIL import Image

from odoo import fields
from odoo.exceptions import UserError

MAKS_FOTO = 5
MAKS_BYTE_FOTO = 5 * 1024 * 1024
MAKS_PIKSEL = 40_000_000
# Awalan berkas gambar yang diterima, beserta format menurut pustaka gambar.
# WEBP tidak diterima: Odoo tidak memuat pendukungnya sehingga isinya tidak bisa diperiksa.
TANDA_GAMBAR = ((b'\xff\xd8\xff', 'JPEG'), (b'\x89PNG\r\n\x1a\n', 'PNG'))
POLA_KUNCI = re.compile(r'^[A-Za-z0-9-]{16,64}$')


class IsianSalah(UserError):
    pass


def teks(maks=200):
    def baca(nilai, nama):
        if not isinstance(nilai, str):
            raise IsianSalah('%s tidak sah.' % nama)
        nilai = nilai.strip()
        if len(nilai) > maks:
            raise IsianSalah('%s terlalu panjang.' % nama)
        return nilai or False
    return baca


def bulat(bawah=0, atas=2 ** 31 - 1):
    def baca(nilai, nama):
        if not isinstance(nilai, int) or isinstance(nilai, bool) or not bawah <= nilai <= atas:
            raise IsianSalah('%s tidak sah.' % nama)
        return nilai
    return baca


def nomor(nilai, nama):
    """ID record; 0 atau kosong berarti tidak diisi."""
    if nilai in (None, False, 0, ''):
        return False
    return bulat(1)(nilai, nama)


def daftar_nomor(nilai, nama):
    if not isinstance(nilai, list) or len(nilai) > 50:
        raise IsianSalah('%s tidak sah.' % nama)
    return [bulat(1)(satu, nama) for satu in nilai]


def pilihan(*sah):
    def baca(nilai, nama):
        if nilai in (None, False, ''):
            return False
        if nilai not in sah:
            raise IsianSalah('%s tidak sah.' % nama)
        return nilai
    return baca


def koordinat(batas):
    def baca(nilai, nama):
        if nilai in (None, False, ''):
            return 0.0
        if not isinstance(nilai, (int, float)) or isinstance(nilai, bool) \
                or not -batas <= nilai <= batas:
            raise IsianSalah('%s di luar rentang.' % nama)
        return float(nilai)
    return baca


def tanggal(nilai, nama):
    if nilai in (None, False, ''):
        return False
    if not isinstance(nilai, str) or not re.fullmatch(r'\d{4}-\d{2}-\d{2}', nilai):
        raise IsianSalah('%s tidak sah.' % nama)
    try:
        return fields.Date.to_date(nilai)
    except ValueError:
        raise IsianSalah('%s tidak sah.' % nama) from None


def ya(nilai, nama):
    # Hanya nilai benar yang tegas; "true" atau 1 tidak dianggap persetujuan
    if nilai is not True:
        raise IsianSalah('%s wajib dicentang.' % nama)
    return True


def baca_isian(mentah, skema, wajib=()):
    """Ubah teks JSON dari ponsel menjadi nilai yang sudah diperiksa.

    skema: {nama field: (pembaca, label)}
    """
    try:
        isi = json.loads(mentah or '{}')
    except (ValueError, RecursionError):
        raise IsianSalah('Kiriman tidak terbaca.') from None
    if not isinstance(isi, dict):
        raise IsianSalah('Kiriman tidak terbaca.')
    if set(isi) - set(skema):
        raise IsianSalah('Kiriman memuat isian yang tidak dikenal.')
    hasil = {nama: skema[nama][0](nilai, skema[nama][1]) for nama, nilai in isi.items()}
    for nama in wajib:
        if not hasil.get(nama):
            raise IsianSalah('%s wajib diisi.' % skema[nama][1])
    return hasil


def baca_kunci(nilai):
    if not isinstance(nilai, str) or not POLA_KUNCI.match(nilai):
        raise IsianSalah('Kunci kiriman tidak sah.')
    return nilai


def baca_foto(berkas):
    """Periksa berkas unggahan: harus benar-benar gambar dan tidak berlebihan."""
    if len(berkas) > MAKS_FOTO:
        raise IsianSalah('Paling banyak %d foto sekali kirim.' % MAKS_FOTO)
    hasil = []
    for satu in berkas:
        isi = satu.stream.read(MAKS_BYTE_FOTO + 1)
        if len(isi) > MAKS_BYTE_FOTO:
            raise IsianSalah('Ukuran foto paling besar 5 MB.')
        # Nama berkas dan jenis kiriman klien tidak dipercaya; yang diperiksa isinya
        jenis = next((fmt for awalan, fmt in TANDA_GAMBAR if isi.startswith(awalan)), None)
        if not jenis:
            raise IsianSalah('Foto harus berupa gambar JPEG atau PNG.')
        try:
            with Image.open(io.BytesIO(isi), formats=[jenis]) as gambar:
                if gambar.width * gambar.height > MAKS_PIKSEL:
                    raise IsianSalah('Dimensi foto terlalu besar.')
                gambar.verify()
        except IsianSalah:
            raise
        except Exception:
            raise IsianSalah('Berkas foto rusak atau bukan gambar.') from None
        hasil.append(base64.b64encode(isi))
    return hasil
