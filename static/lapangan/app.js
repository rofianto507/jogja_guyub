// Guyub Lapangan: Beranda, Tugas, dan Profil.
// - Semua teks dari server dipasang dengan textContent; tidak pernah dibaca sebagai HTML.
// - Tidak ada data yang disimpan di penyimpanan browser.
// - Hak akses sepenuhnya ditentukan server; tombol hanya mengikuti penanda kirimannya.
(function () {
    "use strict";

    var API = "/guyub/api/";
    var MASUK = "/web/login?redirect=%2Fguyub";
    var KELUAR = "/web/session/logout?redirect=%2Fguyub";
    var MAKS_FOTO = 5;
    var SISI_FOTO = 1600;

    var awal = null;
    var urutan = 0;
    var sedangKirim = false;
    // Isian yang belum terkirim; ditanyakan dulu sebelum ditinggalkan
    var adaIsian = false;
    var alamatAktif = "";
    // Layar daftar terakhir, tujuan tombol kembali dari halaman rincian
    var asalRincian = "#tugas";
    // Selama formulir terbuka, tombol kembali berarti batal
    var batalkanFormulir = null;

    function el(id) {
        return document.getElementById(id);
    }

    // buat("p", {class: "x"}, "teks", anak, ...)
    function buat(nama, sifat) {
        var node = document.createElement(nama);
        Object.keys(sifat || {}).forEach(function (kunci) {
            var nilai = sifat[kunci];
            if (kunci.indexOf("on") === 0) {
                node.addEventListener(kunci.slice(2), nilai);
            } else if (nilai !== false && nilai !== null && nilai !== undefined) {
                node.setAttribute(kunci, nilai === true ? "" : nilai);
            }
        });
        for (var i = 2; i < arguments.length; i++) {
            tempel(node, arguments[i]);
        }
        return node;
    }

    function tempel(induk, anak) {
        if (Array.isArray(anak)) {
            anak.forEach(function (satu) {
                tempel(induk, satu);
            });
        } else if (anak instanceof Node) {
            induk.appendChild(anak);
        } else if (anak !== null && anak !== undefined && anak !== false && anak !== "") {
            induk.appendChild(document.createTextNode(String(anak)));
        }
    }

    function ikon(nama) {
        return buat("i", { class: "fa " + nama, "aria-hidden": "true" });
    }

    // sub: halaman rincian atau formulir, tanpa bilah atas dan menu utama
    function aturKerangka(judul, sub) {
        el("judul").textContent = judul;
        el("app").className = sub ? "gy-shell gy-sub" : "gy-shell";
    }

    function tampilkan(judul, isi, sub) {
        batalkanFormulir = null;
        aturKerangka(judul, sub);
        var wadah = el("isi");
        wadah.textContent = "";
        tempel(wadah, isi);
        wadah.scrollTop = 0;
    }

    var jedaPesan = null;

    function beriTahu(teks, galat) {
        var kotak = el("pesan");
        kotak.textContent = teks;
        kotak.className = galat ? "gy-toast galat" : "gy-toast";
        kotak.hidden = false;
        clearTimeout(jedaPesan);
        jedaPesan = setTimeout(function () {
            kotak.hidden = true;
        }, galat ? 7000 : 3500);
    }

    // ── Server ──

    function Gagal(pesan, kode) {
        this.pesan = pesan;
        this.kode = kode;
    }

    function minta(jalur, pilihan) {
        var opsi = Object.assign({ credentials: "same-origin", redirect: "manual" }, pilihan || {});
        return fetch(API + jalur, opsi).then(function (r) {
            // Sesi habis membuat server mengalihkan ke halaman masuk
            if (r.type === "opaqueredirect" || (r.status >= 300 && r.status < 400)) {
                throw new Gagal("Sesi berakhir. Silakan masuk lagi.", "sesi");
            }
            return r.json().then(function (isi) {
                if (!isi.ok) {
                    throw new Gagal(isi.galat, r.status);
                }
                return isi.data;
            }, function () {
                throw new Gagal(r.status === 400
                    ? "Kiriman ditolak. Muat ulang halaman lalu coba lagi."
                    : "Server tidak bisa memproses permintaan.", r.status);
            });
        }, function () {
            throw new Gagal("Tidak terhubung. Periksa sinyal lalu coba lagi.", "jaringan");
        });
    }

    function kunciBaru() {
        // getRandomValues tersedia juga di http biasa; randomUUID tidak
        var acak = new Uint8Array(16);
        window.crypto.getRandomValues(acak);
        return Array.prototype.map.call(acak, function (b) {
            return ("0" + b.toString(16)).slice(-2);
        }).join("");
    }

    function kirim(jalur, isi, foto, kunci) {
        var formulir = new FormData();
        formulir.append("csrf_token", awal.csrf);
        formulir.append("kunci", kunci);
        formulir.append("data", JSON.stringify(isi || {}));
        (foto || []).forEach(function (satu, n) {
            formulir.append("foto", satu.berkas, "foto" + (n + 1) + ".jpg");
        });
        return minta(jalur, { method: "POST", body: formulir });
    }

    function tampilanGagal(galat, ulangi) {
        var aksi = galat.kode === "sesi"
            ? buat("a", { class: "gy-tombol utama", href: MASUK }, ikon("fa-sign-in"), "Masuk")
            : buat("button", { type: "button", class: "gy-tombol", onclick: ulangi },
                ikon("fa-refresh"), "Coba Lagi");
        return buat("div", { class: "gy-kosong" }, ikon("fa-exclamation-triangle"),
            buat("p", {}, galat.pesan || "Terjadi kesalahan."), aksi);
    }

    // ── Foto ──

    // Diperkecil dan diubah menjadi JPEG di ponsel sebelum dikirim
    function perkecil(berkas) {
        return new Promise(function (selesai, tolak) {
            var alamat = URL.createObjectURL(berkas);
            var gambar = new Image();
            gambar.onload = function () {
                var skala = Math.min(1, SISI_FOTO / Math.max(gambar.width, gambar.height));
                var kanvas = document.createElement("canvas");
                kanvas.width = Math.max(1, Math.round(gambar.width * skala));
                kanvas.height = Math.max(1, Math.round(gambar.height * skala));
                var konteks = kanvas.getContext("2d");
                konteks.fillStyle = "#ffffff";
                konteks.fillRect(0, 0, kanvas.width, kanvas.height);
                konteks.drawImage(gambar, 0, 0, kanvas.width, kanvas.height);
                URL.revokeObjectURL(alamat);
                kanvas.toBlob(function (hasil) {
                    if (hasil) {
                        selesai(hasil);
                    } else {
                        tolak(new Error("gagal"));
                    }
                }, "image/jpeg", 0.82);
            };
            gambar.onerror = function () {
                URL.revokeObjectURL(alamat);
                tolak(new Error("bukan gambar"));
            };
            gambar.src = alamat;
        });
    }

    function pemilihFoto(daftar) {
        var pratinjau = buat("div", { class: "gy-foto-deret" });

        function gambarUlang() {
            pratinjau.textContent = "";
            daftar.forEach(function (satu, n) {
                tempel(pratinjau, buat("div", { class: "gy-foto-pilih" },
                    buat("img", { src: satu.alamat, alt: "Foto " + (n + 1) }),
                    buat("button", {
                        type: "button", "aria-label": "Buang foto " + (n + 1),
                        onclick: function () {
                            URL.revokeObjectURL(satu.alamat);
                            daftar.splice(n, 1);
                            gambarUlang();
                        },
                    }, "×")));
            });
        }

        var masukan = buat("input", {
            type: "file", accept: "image/*", multiple: true, class: "gy-tersembunyi",
            onchange: function (peristiwa) {
                var dipilih = Array.prototype.slice.call(peristiwa.target.files || []);
                peristiwa.target.value = "";
                if (daftar.length + dipilih.length > MAKS_FOTO) {
                    beriTahu("Paling banyak " + MAKS_FOTO + " foto.", true);
                    dipilih = dipilih.slice(0, MAKS_FOTO - daftar.length);
                }
                dipilih.reduce(function (antre, berkas) {
                    return antre.then(function () {
                        return perkecil(berkas).then(function (kecil) {
                            adaIsian = true;
                            daftar.push({ berkas: kecil, alamat: URL.createObjectURL(kecil) });
                            gambarUlang();
                        }, function () {
                            beriTahu("Berkas itu bukan foto yang bisa dibaca.", true);
                        });
                    });
                }, Promise.resolve());
            },
        });
        return buat("div", { class: "gy-kartu" },
            buat("h2", { class: "gy-kartu-judul" }, ikon("fa-camera"), "Foto"),
            buat("label", { class: "gy-tombol gy-foto-tambah" }, ikon("fa-plus"), "Tambah Foto", masukan),
            pratinjau);
    }

    // ── Formulir tindakan ──

    // opsi: {judul, label, wajibTeks, pakaiFoto, wajibFoto, tombol, jalur, tanpaIsian}
    function formulirAksi(opsi, selesai) {
        var foto = [];
        // Satu kunci per formulir: kirim ulang tidak menggandakan data
        var kunci = kunciBaru();
        var teks = opsi.tanpaIsian ? null : buat("textarea", {
            rows: 5, maxlength: 5000, id: "teks-aksi", class: "gy-textarea",
            oninput: function () {
                adaIsian = true;
            },
        });
        var tulisan = buat("span", {}, opsi.tombol);
        var tombol = buat("button", { type: "submit", class: "gy-tombol utama" }, ikon("fa-paper-plane"), tulisan);

        function proses(peristiwa) {
            peristiwa.preventDefault();
            if (sedangKirim) {
                return;
            }
            var isiTeks = teks ? teks.value.trim() : "";
            if (opsi.wajibTeks && !isiTeks) {
                beriTahu(opsi.label + " wajib diisi.", true);
                return;
            }
            if (opsi.wajibFoto && !foto.length) {
                beriTahu("Foto bukti wajib dilampirkan.", true);
                return;
            }
            sedangKirim = true;
            tombol.disabled = true;
            tulisan.textContent = "Mengirim...";
            kirim(opsi.jalur, teks ? { teks: isiTeks } : {}, foto, kunci).then(function () {
                sedangKirim = false;
                adaIsian = false;
                foto.forEach(function (satu) {
                    URL.revokeObjectURL(satu.alamat);
                });
                beriTahu("Tersimpan.");
                selesai();
            }, function (galat) {
                // Isian tetap di layar agar bisa dikirim ulang
                sedangKirim = false;
                tombol.disabled = false;
                tulisan.textContent = opsi.tombol;
                beriTahu(galat.pesan || "Gagal mengirim.", true);
                if (galat.kode === "sesi") {
                    tempel(badan, buat("a", { class: "gy-tombol", href: MASUK, target: "_blank", rel: "noopener" },
                        "Masuk di tab baru, lalu muat ulang"));
                }
            });
        }

        function batal() {
            if (!sedangKirim && bolehTinggalkan()) {
                selesai();
            }
        }

        var badan = buat("div", { class: "gy-bagian" },
            teks ? buat("div", { class: "gy-kartu" },
                buat("label", { class: "gy-label", for: "teks-aksi" }, opsi.label + (opsi.wajibTeks ? " *" : "")),
                teks) : buat("div", { class: "gy-kartu" }, buat("p", {}, "Tekan " + opsi.tombol + " untuk melanjutkan.")),
            opsi.pakaiFoto ? pemilihFoto(foto) : null,
            opsi.wajibFoto ? buat("p", { class: "gy-label" }, "Foto bukti wajib") : null);
        var wadah = buat("form", { class: "gy-formulir", onsubmit: proses, novalidate: true },
            badan,
            buat("div", { class: "gy-bilah-kirim" },
                buat("button", { type: "button", class: "gy-tombol", onclick: batal }, "Batal"),
                tombol));
        batalkanFormulir = batal;
        return wadah;
    }

    function bolehTinggalkan() {
        if (adaIsian && !window.confirm("Isian belum terkirim. Tinggalkan?")) {
            return false;
        }
        adaIsian = false;
        return true;
    }

    // ── Bagian bersama ──

    function tanggal(teks) {
        if (!teks) {
            return "";
        }
        var b = teks.split("-");
        return b[2] + "/" + b[1] + "/" + b[0];
    }

    function lencana(teks, jenis) {
        return buat("span", { class: "gy-lencana " + (jenis || "") }, teks);
    }

    function itemMasalah(m) {
        return buat("a", {
            class: m.lewat_tenggat ? "gy-item genting" : "gy-item", href: "#masalah/" + m.id,
        },
            buat("span", { class: "gy-item-ikon" }, ikon(m.lewat_tenggat ? "fa-clock-o" : "fa-tasks")),
            buat("div", { class: "gy-item-isi" },
                buat("div", { class: "gy-item-kepala" },
                    buat("span", { class: "gy-item-kode" }, m.nomor), lencana(m.status),
                    m.lewat_tenggat ? lencana("Lewat Tenggat", "merah") : null),
                buat("div", { class: "gy-item-judul" }, m.judul),
                buat("div", { class: "gy-item-meta" },
                    buat("span", {}, ikon("fa-map-marker"), m.desa),
                    m.tenggat ? buat("span", {}, ikon("fa-calendar"), tanggal(m.tenggat)) : null)),
            ikon("fa-chevron-right"));
    }

    function kosong(nama, teks) {
        return buat("div", { class: "gy-kosong" }, ikon(nama), buat("span", {}, teks));
    }

    function judulBagian(nama, teks, jumlah) {
        return buat("h2", { class: "gy-bagian-judul" }, ikon(nama), teks,
            jumlah ? buat("span", { class: "gy-jumlah" }, jumlah) : null);
    }

    function deretFoto(daftar) {
        if (!daftar.length) {
            return null;
        }
        return buat("div", { class: "gy-foto-deret" }, daftar.map(function (alamat) {
            return buat("a", { href: alamat, target: "_blank", rel: "noopener" },
                buat("img", { src: alamat, alt: "Foto", loading: "lazy" }));
        }));
    }

    // panjang: teks bebas ditaruh di bawah labelnya
    function butir(label, nilai, panjang) {
        return nilai ? buat("div", { class: panjang ? "gy-info panjang" : "gy-info" },
            buat("span", {}, label), buat("b", {}, nilai)) : null;
    }

    function inisial(nama) {
        return String(nama || "?").trim().split(/\s+/).slice(0, 2).map(function (kata) {
            return kata.charAt(0).toUpperCase();
        }).join("");
    }

    function sapaan() {
        var jam = new Date().getHours();
        if (jam < 11) {
            return { teks: "Selamat Pagi", ikon: "fa-sun-o" };
        }
        if (jam < 15) {
            return { teks: "Selamat Siang", ikon: "fa-sun-o" };
        }
        return jam < 18 ? { teks: "Selamat Sore", ikon: "fa-sun-o" } : { teks: "Selamat Malam", ikon: "fa-moon-o" };
    }

    function kartuAngka(nama, judul, angka, keterangan, genting) {
        return buat("a", { class: genting ? "gy-kpi genting" : "gy-kpi", href: "#tugas" },
            buat("div", { class: "gy-kpi-kepala" }, ikon(nama), judul, ikon("fa-chevron-right")),
            buat("div", { class: "gy-kpi-angka" }, angka),
            buat("div", { class: "gy-kpi-ket" }, keterangan));
    }

    // ── Layar ──

    function layarBeranda(nomor) {
        return Promise.all([minta("awal"), minta("tugas")]).then(function (hasil) {
            if (nomor !== urutan) {
                return;
            }
            var data = hasil[0];
            var daftar = hasil[1];
            var salam = sapaan();
            awal = data;
            asalRincian = "#beranda";
            pasangMenu("beranda");
            tampilkan("Beranda", [
                buat("div", { class: "gy-sapaan" }, ikon(salam.ikon),
                    buat("div", { class: "gy-sapaan-isi" },
                        buat("div", { class: "gy-sapaan-teks" }, salam.teks + "!"),
                        buat("div", { class: "gy-sapaan-nama" }, data.pengguna.nama)),
                    buat("span", { class: "gy-avatar", "aria-hidden": "true" }, inisial(data.pengguna.nama))),
                buat("section", { class: "gy-bagian" },
                    judulBagian("fa-tasks", "Tugas Saya"),
                    buat("div", { class: "gy-kpi-grid" },
                        kartuAngka("fa-list-ul", "Tugas Aktif", data.jumlah_tugas, "Perlu dikerjakan"),
                        kartuAngka("fa-clock-o", "Lewat Tenggat", data.jumlah_lewat, "Perlu segera",
                            data.jumlah_lewat > 0))),
                buat("section", { class: "gy-bagian" },
                    judulBagian("fa-history", "Perlu Ditindaklanjuti"),
                    daftar.length ? daftar.slice(0, 3).map(itemMasalah)
                        : kosong("fa-check-circle-o", "Tidak ada tugas aktif.")),
            ]);
        });
    }

    function layarTugas(nomor) {
        return minta("tugas").then(function (daftar) {
            if (nomor !== urutan) {
                return;
            }
            asalRincian = "#tugas";
            pasangMenu("tugas");
            tampilkan("Tugas Saya", buat("section", { class: "gy-bagian" },
                judulBagian("fa-tasks", "Tugas Saya", daftar.length),
                daftar.length ? daftar.map(itemMasalah) : kosong("fa-check-circle-o", "Tidak ada tugas aktif.")));
        });
    }

    function konfirmasiKeluar() {
        var selubung = buat("div", { class: "gy-selubung", role: "dialog", "aria-modal": "true" });
        tempel(selubung, buat("div", { class: "gy-dialog" }, ikon("fa-sign-out"),
            buat("p", {}, "Yakin ingin keluar dari akun?"),
            buat("div", { class: "gy-dialog-aksi" },
                buat("button", {
                    type: "button", class: "gy-tombol",
                    onclick: function () {
                        selubung.remove();
                    },
                }, "Batal"),
                buat("a", { class: "gy-tombol utama", href: KELUAR }, "Keluar"))));
        tempel(el("isi"), selubung);
    }

    function layarProfil(nomor) {
        return minta("awal").then(function (data) {
            if (nomor !== urutan) {
                return;
            }
            awal = data;
            pasangMenu("profil");
            var orang = data.pengguna;
            tampilkan("Profil", [
                buat("div", { class: "gy-profil" },
                    buat("span", { class: "gy-avatar", "aria-hidden": "true" }, inisial(orang.nama)),
                    buat("div", { class: "gy-profil-isi" },
                        buat("div", { class: "gy-profil-nama" }, orang.nama),
                        buat("span", { class: "gy-profil-lencana" }, orang.peran),
                        buat("span", { class: "gy-profil-lencana" }, orang.pilar_nama))),
                buat("div", { class: "gy-kartu" },
                    buat("h2", { class: "gy-kartu-judul" }, ikon("fa-building-o"), "Penugasan Akun"),
                    butir("Instansi", orang.instansi),
                    butir("Pilar", orang.pilar_nama),
                    butir("Peran", orang.peran),
                    butir("Kalurahan Binaan", data.desa_binaan.map(function (d) {
                        return d[1];
                    }).join(", "))),
                buat("button", { type: "button", class: "gy-tombol utama", onclick: konfirmasiKeluar },
                    ikon("fa-sign-out"), "Keluar dari Akun"),
            ]);
        });
    }

    function bukaFormulir(opsi) {
        var wadah = el("isi");
        wadah.textContent = "";
        tempel(wadah, formulirAksi(opsi, function () {
            muat();
        }));
        aturKerangka(opsi.judul, true);
        wadah.scrollTop = 0;
    }

    function tombolAksi(teks, nama, opsi, utama) {
        return buat("button", {
            type: "button", class: utama ? "gy-tombol utama" : "gy-tombol",
            onclick: function () {
                bukaFormulir(opsi);
            },
        }, ikon(nama), teks);
    }

    function kartuTugas(t) {
        var dasar = "tugas/" + t.id + "/";
        return buat("div", { class: "gy-kartu" },
            buat("div", { class: "gy-item-kepala" }, lencana(t.peran), lencana(t.status)),
            buat("h2", {}, t.instansi),
            butir("Petugas", t.petugas), butir("Tenggat", tanggal(t.tenggat)),
            butir("Instruksi", t.instruksi, true), butir("Hasil", t.hasil, true),
            t.boleh.mulai ? tombolAksi("Mulai Kerjakan", "fa-play", {
                judul: "Mulai Kerjakan Tugas", tombol: "Mulai", jalur: dasar + "mulai", tanpaIsian: true,
            }, true) : null,
            t.boleh.selesai ? tombolAksi("Selesaikan Tugas", "fa-check", {
                judul: "Selesaikan Tugas", label: "Hasil Tugas", wajibTeks: true, pakaiFoto: true,
                tombol: "Kirim Hasil", jalur: dasar + "selesai",
            }, true) : null);
    }

    function layarRincian(nomor, id) {
        return minta("masalah/" + id).then(function (m) {
            if (nomor !== urutan) {
                return;
            }
            var dasar = "masalah/" + m.id + "/";
            var aksi = [
                m.boleh.mulai ? tombolAksi("Mulai Tangani", "fa-play", {
                    judul: "Mulai Tangani", tombol: "Mulai", jalur: dasar + "mulai", tanpaIsian: true,
                }, true) : null,
                m.boleh.lapor ? tombolAksi("Laporkan Hasil", "fa-flag-checkered", {
                    judul: "Laporkan Hasil", label: "Hasil Penanganan", wajibTeks: true, pakaiFoto: true,
                    wajibFoto: true, tombol: "Kirim Laporan", jalur: dasar + "lapor",
                }, true) : null,
                m.boleh.catat ? tombolAksi("Catat Perkembangan", "fa-pencil", {
                    judul: "Catat Perkembangan", label: "Catatan", wajibTeks: true, pakaiFoto: true,
                    tombol: "Kirim Catatan", jalur: dasar + "catat",
                }) : null,
            ].filter(Boolean);
            tampilkan(m.nomor, [
                buat("div", { class: "gy-kartu" },
                    buat("div", { class: "gy-item-kepala" }, lencana(m.status),
                        m.lewat_tenggat ? lencana("Lewat Tenggat", "merah") : null),
                    buat("h2", {}, m.judul),
                    buat("p", { class: "gy-uraian" }, m.uraian),
                    deretFoto(m.foto)),
                aksi.length ? buat("div", { class: "gy-aksi" }, aksi) : null,
                buat("div", { class: "gy-kartu" },
                    buat("h2", { class: "gy-kartu-judul" }, ikon("fa-info-circle"), "Informasi"),
                    butir("Kategori", m.kategori), butir("Prioritas", m.prioritas),
                    butir("Kalurahan", m.desa), butir("Pencatat", m.pembuat),
                    butir("Instansi Pencatat", m.instansi),
                    butir("Instansi Utama", m.instansi_utama), butir("Tenggat", tanggal(m.tenggat))),
                m.tugas.length ? buat("section", { class: "gy-bagian" },
                    judulBagian("fa-users", "Penugasan"), m.tugas.map(kartuTugas)) : null,
                m.riwayat.length ? buat("section", { class: "gy-bagian" },
                    judulBagian("fa-history", "Perkembangan"), m.riwayat.map(function (r) {
                        return buat("div", { class: "gy-kartu" },
                            buat("div", { class: "gy-riwayat-kepala" }, r.waktu + " \u00b7 " + r.oleh,
                                r.status ? lencana(r.status) : null),
                            r.catatan ? buat("p", { class: "gy-uraian" }, r.catatan) : null,
                            deretFoto(r.foto));
                    })) : null,
            ], true);
        });
    }

    function pasangMenu(aktif) {
        var menu = el("menu");
        menu.textContent = "";
        [["beranda", "Beranda", "fa-home"], ["tugas", "Tugas", "fa-tasks"],
            ["profil", "Profil", "fa-user-circle"]].forEach(function (satu) {
            var lewat = satu[0] === "tugas" && awal && awal.jumlah_lewat;
            tempel(menu, buat("a", {
                href: "#" + satu[0], class: satu[0] === aktif ? "aktif" : "",
                "aria-current": satu[0] === aktif ? "page" : false,
            }, buat("span", { class: "gy-menu-ikon" }, ikon(satu[2])), buat("span", {}, satu[1]),
                lewat ? buat("span", { class: "gy-menu-angka", title: "Lewat tenggat" }, lewat) : null));
        });
        menu.hidden = false;
    }

    function tanggal(teks) {
        if (!teks) {
            return "";
        }
        var b = teks.split("-");
        return b[2] + "/" + b[1] + "/" + b[0];
    }

    // ── Perpindahan layar ──

    function muat() {
        var nomor = ++urutan;
        var bagian = window.location.hash.replace(/^#/, "").split("/");
        alamatAktif = window.location.hash;
        var layar;
        if (bagian[0] === "masalah" && /^\d+$/.test(bagian[1] || "")) {
            layar = function () {
                return layarRincian(nomor, bagian[1]);
            };
        } else if (bagian[0] === "profil") {
            layar = function () {
                return layarProfil(nomor);
            };
        } else if (bagian[0] === "tugas") {
            layar = function () {
                return layarTugas(nomor);
            };
        } else {
            layar = function () {
                return layarBeranda(nomor);
            };
        }
        // Data awal memuat token kiriman, jadi harus ada sebelum layar mana pun
        var siap = awal ? Promise.resolve() : minta("awal").then(function (data) {
            awal = data;
        });
        return siap.then(layar).catch(function (galat) {
            if (nomor !== urutan) {
                return;
            }
            if (!(galat instanceof Gagal)) {
                window.console.error(galat);
            }
            if (galat.kode === 403 && !awal) {
                el("menu").hidden = true;
                tampilkan("Guyub", buat("div", { class: "gy-kosong" }, ikon("fa-lock"), buat("p", {}, galat.pesan),
                    buat("a", { class: "gy-tombol utama", href: "/odoo" }, "Buka Backend"),
                    buat("a", { class: "gy-tombol", href: KELUAR }, "Keluar")));
                return;
            }
            tampilkan("Guyub", tampilanGagal(galat, muat), Boolean(bagian[1]));
        });
    }

    window.addEventListener("hashchange", function () {
        if (window.location.hash === alamatAktif) {
            return;
        }
        if (sedangKirim || !bolehTinggalkan()) {
            window.location.hash = alamatAktif;
            return;
        }
        muat();
    });
    window.addEventListener("beforeunload", function (peristiwa) {
        if (adaIsian || sedangKirim) {
            peristiwa.preventDefault();
            peristiwa.returnValue = "";
        }
    });
    el("kembali").addEventListener("click", function () {
        if (batalkanFormulir) {
            batalkanFormulir();
        } else {
            window.location.hash = asalRincian;
        }
    });
    muat();
}());
