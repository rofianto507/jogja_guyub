/** @odoo-module **/
// Dashboard pimpinan: filter, kartu angka, peta bertingkat, grafik, dan daftar.
// Seluruh angka dan hak akses ditentukan server (models/dashboard.py).
// Jangan menyarangkan template string: pemadat aset Odoo membuang spasinya.

import { Component, onMounted, onWillStart, onWillUnmount, useRef, useState } from "@odoo/owl";
import { loadCSS, loadJS } from "@web/core/assets";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { standardActionServiceProps } from "@web/webclient/actions/action_service";
import { GRAFIK } from "./dashboard_grafik";
import { GuyubAngka } from "./dashboard_angka";

const LEAFLET_JS = "/jogja_guyub/static/lib/leaflet/leaflet.js";
const LEAFLET_CSS = "/jogja_guyub/static/lib/leaflet/leaflet.css";
const ECHARTS_JS = "/jogja_guyub/static/lib/echarts/echarts.min.js";
// Peta dasar diambil browser dari server OpenStreetMap (perlu internet). Tidak ada data
// Guyub dalam permintaannya. Tanpa internet, wilayah berwarna tetap tampil.
const UBIN = "https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png";
const ATRIBUSI_UBIN = '&copy; <a href="https://www.openstreetmap.org/copyright" target="_blank">OpenStreetMap</a>';
// Kewajiban lisensi sumber batas wilayah
const ATRIBUSI = "Batas wilayah: BPS via OCHA/HDX (CC BY-IGO)";
const WARNA = ["#cdeae5", "#93d2c8", "#4fb3a9", "#1f8a8a", "#12557a"];
const WARNA_NOL = "#eef2f4";
const WARNA_KOSONG = "#d5d9de";
// Cukup gelap agar batas wilayah bernilai nol tetap terlihat
const GARIS = { color: "#8aa4b8", weight: 1 };
const GARIS_SOROT = { color: "#12355b", weight: 3 };
const WARNA_TITIK = { belum: "#d9480f", selesai: "#2f9e44", giat: "#5f3dc4" };

export class GuyubDashboard extends Component {
    static template = "jogja_guyub.Dashboard";
    static components = { GuyubAngka };
    static props = { ...standardActionServiceProps };

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.petaRef = useRef("peta");
        this.rootRef = useRef("akar");
        this.daftarGrafik = GRAFIK;
        this.grafik = new Map();
        this.grafikTerisi = new Set();
        this.diam = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
        this.ukuranPeta = "";
        this.jedaPaskan = null;
        this.petaDasar = null;
        this.state = useState({
            pilihan: null,
            data: null,
            memuat: true,
            gagal: false,
            lapisan: "masalah",
            periode: "semua",
            pilar: "",
            kategori: 0,
            titik: { masalah: false, giat: false },
            dataTitik: null,
            jejak: [{ tingkat: "diy", id: false, nama: "D.I. Yogyakarta" }],
        });
        this.geometri = new Map();
        this.urutan = 0;
        this.peta = null;
        this.lapisanPeta = null;
        this.wilayahTergambar = null;
        this.lapisanTitik = null;
        this.saringAktif = null;

        onWillStart(async () => {
            // Jangan memuat ulang bila sudah ada: global milik modul lain tidak boleh tertimpa
            if (!window.L) {
                await loadCSS(LEAFLET_CSS);
                await loadJS(LEAFLET_JS);
            }
            if (!window.echarts) {
                await loadJS(ECHARTS_JS);
            }
            this.state.pilihan = await this.orm.call("guyub.dashboard", "pilihan", []);
        });
        onMounted(() => {
            this.buatPeta();
            this.buatGrafik();
            this.muat();
        });
        onWillUnmount(() => {
            this.bongkarPeta();
            this.bongkarGrafik();
        });
    }

    get tempat() {
        return this.state.jejak[this.state.jejak.length - 1];
    }

    buatPeta() {
        const L = window.L;
        this.peta = L.map(this.petaRef.el, {
            zoomSnap: 0.25,
            scrollWheelZoom: false,
            attributionControl: false,
        });
        L.control.attribution({ prefix: false })
            .addAttribution(ATRIBUSI_UBIN)
            .addAttribution(ATRIBUSI)
            .addTo(this.peta);
        this.peta.setView([-7.88, 110.42], 10);
        this.petaDasar = L.tileLayer(UBIN, { maxZoom: 19 });
        // Panel sendiri agar titik tetap di atas wilayah yang disorot
        this.peta.createPane("guyubTitik").style.zIndex = 450;
        this.pengamat = new ResizeObserver(() => {
            // Ditunda dan hanya bila ukurannya benar-benar berubah, agar gerak peta tidak terpotong
            clearTimeout(this.jedaPaskan);
            this.jedaPaskan = setTimeout(() => this.paskan(), 160);
        });
        this.pengamat.observe(this.petaRef.el);
    }

    paskan() {
        if (!this.peta) {
            return;
        }
        const el = this.petaRef.el;
        const ukuran = el.clientWidth + "x" + el.clientHeight;
        if (ukuran === this.ukuranPeta) {
            return;
        }
        this.ukuranPeta = ukuran;
        this.peta.invalidateSize();
        // Wilayah dipaskan ulang agar tidak terpotong saat ukuran wadah berubah
        if (this.lapisanPeta && this.lapisanPeta.getBounds().isValid()) {
            this.peta.fitBounds(this.lapisanPeta.getBounds(), { padding: [12, 12], animate: false });
        }
    }

    bongkarPeta() {
        this.urutan++;
        clearTimeout(this.jedaPaskan);
        if (this.pengamat) {
            this.pengamat.disconnect();
        }
        if (this.peta) {
            this.peta.remove();
            this.peta = null;
        }
    }

    async muat() {
        const nomor = ++this.urutan;
        const tempat = this.tempat;
        const saring = {
            periode: this.state.periode,
            tingkat: tempat.tingkat,
            wilayah_id: tempat.id,
            pilar: this.state.pilar || false,
            kategori_id: this.state.kategori || false,
        };
        this.state.memuat = true;
        this.state.gagal = false;
        this.saringAktif = saring;
        this.state.dataTitik = null;
        this.gambarTitik();
        try {
            const kunci = tempat.tingkat + ":" + tempat.id;
            const [batas, data] = await Promise.all([
                this.geometri.has(kunci)
                    ? null
                    : this.orm.call("guyub.dashboard", "geometri", [tempat.tingkat, tempat.id]),
                this.orm.call("guyub.dashboard", "ambil", [saring]),
            ]);
            if (batas) {
                this.geometri.set(kunci, this.bentuk(batas.wilayah));
            }
            // Jawaban lama diabaikan bila filter sudah berganti
            if (nomor !== this.urutan) {
                return;
            }
            this.state.data = data;
            await this.jedaBingkai();
            if (nomor !== this.urutan) {
                return;
            }
            this.gambar(kunci);
            await this.jedaBingkai();
            if (nomor !== this.urutan) {
                return;
            }
            this.gambarGrafik();
            if (this.pakaiTitik) {
                await this.muatTitik();
            }
        } catch (galat) {
            if (nomor === this.urutan) {
                this.state.gagal = true;
                this.tampilkanPeta();
            }
            throw galat;
        } finally {
            if (nomor === this.urutan) {
                this.state.memuat = false;
            }
        }
    }

    // Menunggu sampai perubahan sebelumnya sudah tergambar di layar
    jedaBingkai() {
        return new Promise((selesai) =>
            window.requestAnimationFrame(() => window.requestAnimationFrame(selesai)));
    }

    tampilkanPeta() {
        if (this.petaRef.el) {
            this.petaRef.el.classList.add("guyub-siap");
        }
    }

    pudarkan(namaPanel) {
        const panel = this.peta.getPane(namaPanel);
        if (panel && !this.diam) {
            panel.animate([{ opacity: 0 }, { opacity: 1 }], { duration: 520, easing: "ease-out" });
        }
    }

    bentuk(wilayah) {
        const fitur = [];
        for (const satu of wilayah) {
            if (!satu.geometry) {
                continue;
            }
            const isi = JSON.parse(satu.geometry);
            fitur.push({
                type: "Feature",
                properties: { id: satu.id, nama: satu.nama },
                geometry: isi.type === "Feature" ? isi.geometry : isi,
            });
        }
        return { type: "FeatureCollection", features: fitur };
    }

    // Peta

    nilai(id) {
        const lapisan = this.state.data.peta[this.state.lapisan] || {};
        const angka = lapisan[id];
        return angka === undefined ? null : angka;
    }

    get puncak() {
        if (this.state.lapisan === "capaian") {
            return 100;
        }
        const lapisan = this.state.data.peta[this.state.lapisan] || {};
        return Math.max(0, ...Object.values(lapisan).map((v) => v || 0));
    }

    warna(angka) {
        if (angka === null) {
            return WARNA_KOSONG;
        }
        if (!angka) {
            return WARNA_NOL;
        }
        const kelas = Math.ceil((angka / this.puncak) * WARNA.length) - 1;
        return WARNA[Math.min(WARNA.length - 1, Math.max(0, kelas))];
    }

    get legenda() {
        if (!this.state.data) {
            return [];
        }
        const capaian = this.state.lapisan === "capaian";
        const puncak = this.puncak;
        const butir = [{ warna: capaian ? WARNA_KOSONG : WARNA_NOL, teks: capaian ? "Belum ada data" : "0" }];
        if (capaian) {
            butir.push({ warna: WARNA_NOL, teks: "0%" });
        }
        let bawah = 0;
        for (let n = 0; n < WARNA.length && puncak; n++) {
            const atas = capaian ? (n + 1) * 20 : Math.floor((puncak * (n + 1)) / WARNA.length);
            if (atas > bawah) {
                const rentang = capaian ? "sampai " + atas + "%" : this.rentang(bawah + 1, atas);
                butir.push({ warna: WARNA[n], teks: rentang });
                bawah = atas;
            }
        }
        return butir;
    }

    rentang(dari, sampai) {
        return dari === sampai ? String(sampai) : dari + " - " + sampai;
    }

    teksNilai(angka) {
        if (angka === null) {
            return "Belum ada data";
        }
        return this.state.lapisan === "capaian" ? angka + "%" : String(angka);
    }

    get namaLapisan() {
        const cocok = this.state.pilihan.lapisan.find((l) => l[0] === this.state.lapisan);
        return cocok ? cocok[1] : "";
    }

    isiTooltip(fitur) {
        // Disusun sebagai elemen dengan textContent agar nama tidak dibaca sebagai HTML
        const wadah = document.createElement("div");
        const nama = document.createElement("strong");
        nama.textContent = fitur.properties.nama;
        const angka = document.createElement("div");
        angka.textContent = this.namaLapisan + ": " + this.teksNilai(this.nilai(fitur.properties.id));
        wadah.append(nama, angka);
        return wadah;
    }

    gaya(fitur) {
        const angka = this.nilai(fitur.properties.id);
        return {
            fillColor: this.warna(angka),
            // Tembus pandang agar peta dasar terbaca; wilayah tanpa angka dibuat lebih tipis
            fillOpacity: angka ? 0.72 : 0.4,
            ...GARIS,
        };
    }

    gambar(kunci) {
        if (!this.peta || !this.state.data) {
            return;
        }
        const L = window.L;
        const koleksi = this.geometri.get(kunci);
        const pindah = this.wilayahTergambar !== kunci;
        if (this.lapisanPeta && !pindah) {
            // Wilayah sama: cukup ganti warnanya, sehingga berubah halus tanpa berkedip
            this.lapisanPeta.setStyle((fitur) => this.gaya(fitur));
            return;
        }
        const pertama = !this.wilayahTergambar;
        if (this.lapisanPeta) {
            this.lapisanPeta.remove();
        }
        this.lapisanPeta = L.geoJSON(koleksi, {
            style: (fitur) => ({ className: "guyub-wilayah", ...this.gaya(fitur) }),
            onEachFeature: (fitur, bagian) => {
                bagian.bindTooltip(() => this.isiTooltip(fitur), { sticky: true });
                bagian.on({
                    mouseover: () => {
                        bagian.setStyle(GARIS_SOROT);
                        bagian.bringToFront();
                    },
                    mouseout: () => bagian.setStyle(GARIS),
                    click: () => this.telusuri(fitur.properties.id, fitur.properties.nama),
                });
            },
        }).addTo(this.peta);
        if (koleksi.features.length) {
            this.peta.invalidateSize();
            const batas = this.lapisanPeta.getBounds();
            if (pertama || this.diam) {
                this.peta.fitBounds(batas, { padding: [12, 12], animate: false });
            } else {
                this.peta.flyToBounds(batas, { padding: [12, 12], duration: 0.7 });
            }
        }
        if (!this.peta.hasLayer(this.petaDasar)) {
            this.petaDasar.addTo(this.peta);
        }
        this.pudarkan("overlayPane");
        this.tampilkanPeta();
        this.wilayahTergambar = kunci;
    }

    // Titik lokasi

    get pakaiTitik() {
        return this.state.titik.masalah || this.state.titik.giat;
    }

    async muatTitik() {
        const nomor = this.urutan;
        const hasil = await this.orm.call("guyub.dashboard", "titik", [this.saringAktif]);
        if (nomor === this.urutan) {
            this.state.dataTitik = hasil;
            this.gambarTitik();
        }
    }

    ubahTitik(jenis) {
        this.state.titik[jenis] = !this.state.titik[jenis];
        // Saat dashboard masih memuat, titik diambil oleh muat()
        if (this.pakaiTitik && !this.state.dataTitik && !this.state.memuat && this.saringAktif) {
            this.muatTitik();
        } else {
            this.gambarTitik();
        }
    }

    warnaTitik(jenis, titik) {
        if (jenis === "giat") {
            return WARNA_TITIK.giat;
        }
        return titik.selesai ? WARNA_TITIK.selesai : WARNA_TITIK.belum;
    }

    isiTooltipTitik(titik) {
        const wadah = document.createElement("div");
        const nomor = document.createElement("strong");
        nomor.textContent = titik.nomor;
        wadah.append(nomor);
        for (const teks of [titik.keterangan, titik.desa]) {
            const baris = document.createElement("div");
            baris.textContent = teks;
            wadah.append(baris);
        }
        return wadah;
    }

    gambarTitik() {
        if (this.lapisanTitik) {
            this.lapisanTitik.remove();
            this.lapisanTitik = null;
        }
        if (!this.peta || !this.state.dataTitik) {
            return;
        }
        const L = window.L;
        this.lapisanTitik = L.layerGroup();
        // Giat digambar lebih dulu agar permasalahan berada di atasnya
        for (const [jenis, model] of [["giat", "guyub.sambang"], ["masalah", "guyub.masalah"]]) {
            if (!this.state.titik[jenis]) {
                continue;
            }
            for (const titik of this.state.dataTitik[jenis].baris) {
                const tanda = L.circleMarker([titik.lintang, titik.bujur], {
                    pane: "guyubTitik",
                    radius: jenis === "giat" ? 4.5 : 6,
                    color: "#ffffff",
                    weight: 1.5,
                    fillColor: this.warnaTitik(jenis, titik),
                    fillOpacity: 0.95,
                });
                tanda.bindTooltip(() => this.isiTooltipTitik(titik));
                tanda.on("click", () => this.bukaCatatan(model, titik.id));
                this.lapisanTitik.addLayer(tanda);
            }
        }
        this.lapisanTitik.addTo(this.peta);
        this.pudarkan("guyubTitik");
    }

    get legendaTitik() {
        const data = this.state.dataTitik;
        if (!data) {
            return [];
        }
        const butir = [];
        const tambah = (warna, teks, jumlah) => butir.push({ warna: warna, teks: teks + " (" + jumlah + ")" });
        if (this.state.titik.masalah) {
            const selesai = data.masalah.baris.filter((t) => t.selesai).length;
            tambah(WARNA_TITIK.belum, "Permasalahan belum selesai", data.masalah.baris.length - selesai);
            tambah(WARNA_TITIK.selesai, "Permasalahan selesai", selesai);
        }
        if (this.state.titik.giat) {
            tambah(WARNA_TITIK.giat, "Giat lapangan", data.giat.baris.length);
        }
        for (const [jenis, nama] of [["masalah", "permasalahan"], ["giat", "giat"]]) {
            const isi = data[jenis];
            if (this.state.titik[jenis] && isi.jumlah > isi.baris.length) {
                butir.push({ warna: "transparent",
                             teks: "Titik " + nama + ": " + isi.baris.length + " dari " + isi.jumlah });
            }
        }
        return butir;
    }

    // Tindakan pengguna

    telusuri(id, nama) {
        if (this.tempat.tingkat === "desa" || this.state.memuat) {
            return;
        }
        this.state.jejak.push({ tingkat: this.state.data.tingkat_anak, id: id, nama: nama });
        this.muat();
    }

    kembaliKe(posisi) {
        if (posisi < this.state.jejak.length - 1) {
            this.state.jejak.splice(posisi + 1);
            this.muat();
        }
    }

    pilihWilayah(ev) {
        const id = Number(ev.target.value);
        const cocok = this.state.data.anak.find((a) => a.id === id);
        ev.target.value = "";
        if (cocok) {
            this.telusuri(cocok.id, cocok.nama);
        }
    }

    ubahFilter(nama, ev) {
        const nilai = ev.target.value;
        this.state[nama] = nama === "kategori" ? Number(nilai) : nilai;
        this.muat();
    }

    pilihLapisan(kode) {
        this.state.lapisan = kode;
        if (this.state.data) {
            this.gambar(this.wilayahTergambar);
        }
    }

    get filterAktif() {
        const pilihan = this.state.pilihan;
        if (!pilihan) {
            return [];
        }
        const nama = (daftar, nilai) => {
            const cocok = daftar.find((satu) => satu[0] === nilai);
            return cocok ? cocok[1] : "";
        };
        const aktif = [];
        if (this.state.periode !== "semua") {
            aktif.push({ kode: "periode", ikon: "fa-calendar", teks: nama(pilihan.periode, this.state.periode) });
        }
        if (this.state.pilar) {
            aktif.push({ kode: "pilar", ikon: "fa-users", teks: nama(pilihan.pilar, this.state.pilar) });
        }
        if (this.state.kategori) {
            aktif.push({ kode: "kategori", ikon: "fa-tag", teks: nama(pilihan.kategori, this.state.kategori) });
        }
        return aktif;
    }

    // Grafik

    buatGrafik() {
        const wadah = this.rootRef.el.querySelectorAll("[data-grafik]");
        // Grafik mengikuti ukuran wadahnya; wadah memakai contain: size agar tidak membesar sendiri
        this.pengamatGrafik = new ResizeObserver((daftar) => {
            for (const satu of daftar) {
                const grafik = this.grafik.get(satu.target.dataset.grafik);
                if (grafik) {
                    grafik.resize();
                }
            }
        });
        for (const el of wadah) {
            this.grafik.set(el.dataset.grafik, window.echarts.init(el));
            this.pengamatGrafik.observe(el);
        }
    }

    gambarGrafik() {
        for (const satu of this.daftarGrafik) {
            const grafik = this.grafik.get(satu.kode);
            if (!grafik) {
                continue;
            }
            if (satu.kosong(this.state.data)) {
                grafik.clear();
                this.grafikTerisi.delete(satu.kode);
            } else {
                grafik.setOption(satu.opsi(this.state.data), this.grafikTerisi.has(satu.kode)
                    ? { replaceMerge: ["series"] } : { notMerge: true });
                this.grafikTerisi.add(satu.kode);
            }
        }
    }

    bongkarGrafik() {
        if (this.pengamatGrafik) {
            this.pengamatGrafik.disconnect();
        }
        for (const grafik of this.grafik.values()) {
            grafik.dispose();
        }
        this.grafik.clear();
        this.grafikTerisi.clear();
    }

    grafikKosong(satu) {
        return Boolean(this.state.data) && satu.kosong(this.state.data);
    }

    // Daftar

    bukaMasalah(id) {
        this.bukaCatatan("guyub.masalah", id);
    }

    bukaCatatan(model, id) {
        // Daftar dan titik sudah disaring menurut hak lihat pengguna; form tetap diperiksa server
        this.action.doAction({
            type: "ir.actions.act_window",
            res_model: model,
            res_id: id,
            views: [[false, "form"]],
        });
    }

    tanggal(teks) {
        const bagian = teks.split("-");
        return bagian[2] + "/" + bagian[1] + "/" + bagian[0];
    }

    get capaianWilayah() {
        // Wilayah dengan masalah terverifikasi terbanyak di atas
        return [...this.state.data.capaian].sort(
            (a, b) => b.terverifikasi - a.terverifikasi || a.nama.localeCompare(b.nama));
    }

    get bisaTelusuri() {
        return this.tempat.tingkat !== "desa";
    }

    get judulWilayah() {
        const nama = { kabupaten: "Kabupaten/Kota", kecamatan: "Kapanewon/Kemantren",
                       desa: "Kalurahan/Kelurahan" };
        return nama[this.state.data.tingkat_anak];
    }

    // Kartu angka

    // Jumlah kerangka sama dengan jumlah kartu, agar tata letak tidak melompat saat data tiba
    get kerangkaKartu() {
        return Array.from({ length: this.state.pilihan && this.state.pilihan.boleh_poliran ? 12 : 8 },
                          (_, n) => n);
    }

    get kartu() {
        const a = this.state.data.angka;
        const c = this.state.data.capaian_total;
        const kartu = [
            { kode: "sambang", judul: "Kegiatan Polisi Bersama Masyarakat", nilai: a.sambang,
              rinci: "Sambang, dari " + a.giat + " giat lapangan" },
            { kode: "kolaborasi", judul: "Kegiatan Kolaborasi Tiga Pilar", nilai: a.kolaborasi,
              rinci: a.kolaborasi_lengkap + " di antaranya lengkap 3 pilar" },
            { kode: "masalah", judul: "Permasalahan", nilai: a.masalah, rinci: "Tercatat, tanpa yang ditolak" },
            { kode: "kamtibmas", judul: "Laporan Kamtibmas", nilai: a.kamtibmas,
              rinci: "Terverifikasi, " + a.kamtibmas_selesai + " sudah selesai" },
            { kode: "selesai", judul: "Selesai", nilai: a.selesai, rinci: a.belum + " belum selesai" },
            { kode: "persen", judul: "Capaian Selesai", nilai: this.persen(c.persen_selesai),
              rinci: c.selesai + " dari " + c.terverifikasi + " terverifikasi" },
            { kode: "tepat", judul: "Selesai Tepat Tenggat", nilai: this.persen(c.persen_tepat),
              rinci: c.tepat + " dari " + c.selesai + " yang selesai" },
        ];
        if (this.state.pilihan.boleh_poliran) {
            kartu.push(
                { kode: "pencari", judul: "Masyarakat Terdata POLIRAN", nilai: a.pencari,
                  rinci: a.pencari_terverifikasi + " diverifikasi, " + a.pencari_baru + " baru" },
                { kode: "peserta", judul: "Peserta Pelatihan", nilai: a.peserta, rinci: "Orang terdaftar" },
                { kode: "lulus", judul: "Lulus Pelatihan", nilai: a.lulus, rinci: "Orang dinyatakan lulus" },
                { kode: "terserap", judul: "Terserap Kerja", nilai: a.terserap, rinci: "Orang berstatus diterima" },
                { kode: "kebutuhan", judul: "Posisi Kerja Dibutuhkan", nilai: a.kebutuhan,
                  rinci: "Sisa posisi yang masih dibuka" }
            );
        }
        if (!this.state.pilihan.boleh_poliran) {
            kartu.push({ kode: "terverifikasi", judul: "Laporan Terverifikasi",
                         nilai: this.persen(a.persen_terverifikasi),
                         rinci: a.terverifikasi + " dari " + a.masalah + " tercatat" });
        }
        // Jumlahnya selalu genap (12 untuk yang berhak melihat POLIRAN, 8 untuk lainnya)
        // agar baris kartu terisi penuh di tiap lebar layar; lihat dashboard.css
        return kartu;
    }

    persen(angka) {
        return angka === null ? "-" : angka + "%";
    }
}

registry.category("actions").add("guyub_dashboard", GuyubDashboard);
