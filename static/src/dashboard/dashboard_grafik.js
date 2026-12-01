/** @odoo-module **/
// Susunan opsi grafik dashboard. Hanya mengolah angka kiriman server.
// Tooltip memakai renderMode "richText" (digambar di kanvas, bukan HTML) agar nama
// kategori buatan pengguna tidak pernah dibaca sebagai markup.

const BIRU = "#12355b";
const TOSKA = "#1f8a8a";
const TEKS = "#52606d";
const GARIS_BANTU = "#e6ecf0";
// Grafik digambar di kanvas, yang tidak mengenal "inherit": nilai itu membuat ukuran huruf diabaikan
const HURUF = "system-ui, -apple-system, 'Segoe UI', Roboto, Arial, sans-serif";
const BULAN = ["Jan", "Feb", "Mar", "Apr", "Mei", "Jun", "Jul", "Agu", "Sep", "Okt", "Nov", "Des"];

const GERAK = {
    animationDuration: 900,
    animationEasing: "cubicOut",
    animationDurationUpdate: 600,
    animationEasingUpdate: "cubicInOut",
};

function namaBulan(kunci) {
    const bagian = kunci.split("-");
    return BULAN[Number(bagian[1]) - 1] + " " + bagian[0].slice(2);
}

function dasar() {
    return {
        ...GERAK,
        textStyle: { fontFamily: HURUF, color: TEKS },
        grid: { left: 8, right: 16, top: 16, bottom: 8, containLabel: true },
        tooltip: { trigger: "axis", renderMode: "richText", confine: true },
    };
}

function sumbuAngka() {
    return { type: "value", minInterval: 1, splitLine: { lineStyle: { color: GARIS_BANTU } } };
}

function sumbuNama(nama, lebar) {
    return {
        type: "category",
        data: nama,
        axisTick: { show: false },
        axisLine: { lineStyle: { color: "#cbd2d9" } },
        axisLabel: { color: TEKS, width: lebar, overflow: "truncate" },
    };
}

export function opsiTren(tren) {
    const garis = (nama, data, warna) => ({
        // Garis lurus: lengkungan memberi kesan ada nilai di antara dua bulan
        name: nama, type: "line", data: data, symbolSize: 6,
        itemStyle: { color: warna }, lineStyle: { width: 2.5 },
    });
    return {
        ...dasar(),
        grid: { left: 8, right: 16, top: 36, bottom: 8, containLabel: true },
        legend: { top: 0, right: 0, icon: "roundRect", itemHeight: 8 },
        xAxis: sumbuNama(tren.bulan.map(namaBulan)),
        yAxis: sumbuAngka(),
        series: [garis("Giat Lapangan", tren.giat, TOSKA), garis("Permasalahan", tren.masalah, BIRU)],
    };
}

function batang(nama, nilai, warna) {
    return {
        ...dasar(),
        grid: { left: 8, right: 28, top: 4, bottom: 4, containLabel: true },
        xAxis: sumbuAngka(),
        // Dibalik agar urutan pertama berada paling atas
        yAxis: { ...sumbuNama(nama, 120), inverse: true },
        series: [{
            name: "Permasalahan", type: "bar", data: nilai, barMaxWidth: 18,
            itemStyle: { color: warna, borderRadius: [0, 4, 4, 0] },
            // Batang muncul berurutan dari atas
            animationDelay: (urutan) => urutan * 70,
            label: { show: true, position: "right", color: TEKS },
        }],
    };
}

export function opsiKategori(baris) {
    return batang(baris.map((b) => b.nama), baris.map((b) => b.jumlah), TOSKA);
}

// Warna mengikuti kode status, jadi tetap sama walaupun sebagian status sedang kosong
const WARNA_STATUS = {
    baru: "#9fb3c8",
    terverifikasi: "#5bbcb2",
    didisposisi: "#2f7fa8",
    ditangani: "#e3a52f",
    evaluasi: "#8567b0",
    selesai: "#23855a",
};

export function opsiStatus(baris) {
    const isi = baris.filter((b) => b.jumlah);
    const total = isi.reduce((jumlah, b) => jumlah + b.jumlah, 0);
    const jumlahPer = new Map(isi.map((b) => [b.nama, b.jumlah]));
    return {
        ...GERAK,
        textStyle: { fontFamily: HURUF, color: TEKS },
        tooltip: { trigger: "item", renderMode: "richText", confine: true, formatter: "{b}: {c} ({d}%)" },
        // Total di lubang donat
        title: {
            text: String(total), left: "29.5%", top: "center", textAlign: "center",
            textStyle: { fontFamily: HURUF, fontSize: 44, fontWeight: 700, color: BIRU },
        },
        legend: {
            orient: "vertical", left: "60%", top: "center", icon: "circle",
            itemWidth: 10, itemHeight: 10, itemGap: 12, textStyle: { color: TEKS },
            formatter: (nama) => nama + "  " + jumlahPer.get(nama),
        },
        series: [{
            name: "Permasalahan", type: "pie", radius: ["54%", "82%"], center: ["30%", "50%"],
            avoidLabelOverlap: false, label: { show: false }, labelLine: { show: false },
            itemStyle: { borderColor: "#fff", borderWidth: 2 },
            data: isi.map((b) => ({
                name: b.nama, value: b.jumlah, itemStyle: { color: WARNA_STATUS[b.kunci] },
            })),
        }],
    };
}

// Tiap grafik mendaftar di sini; komponen utama tidak perlu mengenali jenisnya
export const GRAFIK = [
    {
        kode: "tren", judul: "Tren 12 Bulan Terakhir", lebar: true,
        opsi: (data) => opsiTren(data.tren),
        kosong: (data) => !data.tren.giat.some(Boolean) && !data.tren.masalah.some(Boolean),
    },
    {
        kode: "kategori", judul: "Permasalahan per Kategori",
        opsi: (data) => opsiKategori(data.per_kategori),
        kosong: (data) => !data.per_kategori.length,
    },
    {
        kode: "status", judul: "Permasalahan per Status",
        opsi: (data) => opsiStatus(data.per_status),
        kosong: (data) => !data.per_status.some((s) => s.jumlah),
    },
];
