/** @odoo-module **/
// Angka kartu yang menghitung naik. Dibuat komponen tersendiri agar tiap bingkai animasi
// hanya menggambar ulang angkanya, bukan seluruh dashboard.

import { Component, onMounted, onWillUnmount, onWillUpdateProps, useState } from "@odoo/owl";

const LAMA = 800;
// Bilangan bulat atau desimal, boleh berakhiran persen. Selain itu ("-") tidak dianimasikan.
const POLA = /^(\d+)(?:\.(\d+))?(%?)$/;

export function pecahAngka(nilai) {
    const cocok = POLA.exec(String(nilai));
    if (!cocok) {
        return null;
    }
    return { angka: Number(String(nilai).replace("%", "")), desimal: (cocok[2] || "").length, akhiran: cocok[3] };
}

export function tulisAntara(awal, tujuan, bagian) {
    // Melambat menjelang angka tujuan
    const halus = 1 - Math.pow(1 - bagian, 3);
    return (awal + (tujuan.angka - awal) * halus).toFixed(tujuan.desimal) + tujuan.akhiran;
}

export class GuyubAngka extends Component {
    static template = "jogja_guyub.Angka";
    static props = { nilai: [String, Number] };

    setup() {
        this.bingkai = null;
        this.sekarang = 0;
        const tujuan = pecahAngka(this.props.nilai);
        this.state = useState({ teks: tujuan ? tulisAntara(0, tujuan, 0) : String(this.props.nilai) });
        onMounted(() => this.jalankan(this.props.nilai));
        onWillUpdateProps((baru) => {
            if (baru.nilai !== this.props.nilai) {
                this.jalankan(baru.nilai);
            }
        });
        onWillUnmount(() => this.hentikan());
    }

    hentikan() {
        if (this.bingkai !== null) {
            window.cancelAnimationFrame(this.bingkai);
            this.bingkai = null;
        }
    }

    jalankan(nilai) {
        this.hentikan();
        const tujuan = pecahAngka(nilai);
        const diam = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
        if (!tujuan || diam) {
            this.sekarang = tujuan ? tujuan.angka : 0;
            this.state.teks = String(nilai);
            return;
        }
        const awal = this.sekarang;
        let mulai = null;
        const langkah = (waktu) => {
            if (mulai === null) {
                mulai = waktu;
            }
            const bagian = Math.min(1, (waktu - mulai) / LAMA);
            this.sekarang = awal + (tujuan.angka - awal) * (1 - Math.pow(1 - bagian, 3));
            // Bingkai terakhir memakai teks asli dari dashboard
            this.state.teks = bagian < 1 ? tulisAntara(awal, tujuan, bagian) : String(nilai);
            this.bingkai = bagian < 1 ? window.requestAnimationFrame(langkah) : null;
        };
        this.bingkai = window.requestAnimationFrame(langkah);
    }
}
