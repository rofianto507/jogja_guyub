// Guyub Lapangan: Beranda dan Tugas.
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

    function tampilkan(judul, isi, bisaKembali) {
        el("judul").textContent = judul;
        el("kembali").hidden = !bisaKembali;
        var wadah = el("isi");
        wadah.textContent = "";
        tempel(wadah, isi);
        window.scrollTo(0, 0);
    }

    var jedaPesan = null;

    function beriTahu(teks, galat) {
        var kotak = el("pesan");
        kotak.textContent = teks;
        kotak.className = galat ? "pesan galat" : "pesan";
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
            ? buat("a", { class: "tombol utama", href: MASUK }, "Masuk")
            : buat("button", { type: "button", class: "tombol", onclick: ulangi }, "Coba Lagi");
        return buat("div", { class: "kartu" }, buat("p", {}, galat.pesan || "Terjadi kesalahan."), aksi);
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
        var pratinjau = buat("div", { class: "foto-deret" });

        function gambarUlang() {
            pratinjau.textContent = "";
            daftar.forEach(function (satu, n) {
                tempel(pratinjau, buat("div", { class: "foto-pilih" },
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
            type: "file", accept: "image/*", multiple: true, class: "tersembunyi",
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
        return buat("div", {}, buat("label", { class: "tombol" }, "Tambah Foto", masukan), pratinjau);
    }

    // ── Formulir tindakan ──

    // opsi: {judul, label, wajibTeks, pakaiFoto, wajibFoto, tombol, jalur, tanpaIsian}
    function formulirAksi(opsi, selesai) {
        var foto = [];
        // Satu kunci per formulir: kirim ulang tidak menggandakan data
        var kunci = kunciBaru();
        var teks = opsi.tanpaIsian ? null : buat("textarea", {
            rows: 5, maxlength: 5000, id: "teks-aksi",
            oninput: function () {
                adaIsian = true;
            },
        });
        var tombol = buat("button", { type: "submit", class: "tombol utama" }, opsi.tombol);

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
            tombol.textContent = "Mengirim...";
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
                tombol.textContent = opsi.tombol;
                beriTahu(galat.pesan || "Gagal mengirim.", true);
                if (galat.kode === "sesi") {
                    tempel(wadah, buat("a", { class: "tombol", href: MASUK, target: "_blank", rel: "noopener" },
                        "Masuk di tab baru, lalu muat ulang"));
                }
            });
        }

        var wadah = buat("form", { class: "kartu formulir", onsubmit: proses, novalidate: true },
            buat("h2", {}, opsi.judul),
            teks ? buat("label", { for: "teks-aksi" }, opsi.label + (opsi.wajibTeks ? " *" : "")) : null,
            teks,
            opsi.pakaiFoto ? pemilihFoto(foto) : null,
            opsi.wajibFoto ? buat("p", { class: "samar" }, "Foto bukti wajib.") : null,
            tombol,
            buat("button", {
                type: "button", class: "tombol",
                onclick: function () {
                    if (!sedangKirim && bolehTinggalkan()) {
                        selesai();
                    }
                },
            }, "Batal"));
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
        return buat("span", { class: "lencana " + (jenis || "") }, teks);
    }

    function kartuMasalah(m) {
        return buat("a", { class: "kartu pilih", href: "#masalah/" + m.id },
            buat("div", { class: "baris" }, buat("small", {}, m.nomor),
                lencana(m.status), m.lewat_tenggat ? lencana("Lewat Tenggat", "merah") : null),
            buat("strong", {}, m.judul),
            buat("span", { class: "samar" }, m.kategori + " · " + m.desa),
            m.tenggat ? buat("span", { class: "samar" }, "Tenggat " + tanggal(m.tenggat)) : null);
    }

    function deretFoto(daftar) {
        if (!daftar.length) {
            return null;
        }
        return buat("div", { class: "foto-deret" }, daftar.map(function (alamat) {
            return buat("a", { href: alamat, target: "_blank", rel: "noopener" },
                buat("img", { src: alamat, alt: "Foto", loading: "lazy" }));
        }));
    }

    function butir(label, nilai) {
        return nilai ? [buat("dt", {}, label), buat("dd", {}, nilai)] : null;
    }

    // ── Layar ──

    function layarBeranda(nomor) {
        return minta("awal").then(function (data) {
            if (nomor !== urutan) {
                return;
            }
            awal = data;
            pasangMenu("beranda");
            tampilkan("Beranda", [
                buat("div", { class: "kartu" },
                    buat("strong", {}, data.pengguna.nama),
                    buat("span", { class: "samar" }, data.pengguna.instansi)),
                buat("div", { class: "dua" },
                    buat("a", { class: "kartu angka pilih", href: "#tugas" },
                        buat("b", {}, data.jumlah_tugas), buat("span", {}, "Tugas Aktif")),
                    buat("a", { class: "kartu angka pilih" + (data.jumlah_lewat ? " genting" : ""), href: "#tugas" },
                        buat("b", {}, data.jumlah_lewat), buat("span", {}, "Lewat Tenggat"))),
                buat("a", { class: "tombol", href: KELUAR }, "Keluar"),
            ]);
        });
    }

    function layarTugas(nomor) {
        return minta("tugas").then(function (daftar) {
            if (nomor !== urutan) {
                return;
            }
            pasangMenu("tugas");
            tampilkan("Tugas Saya", daftar.length
                ? daftar.map(kartuMasalah)
                : buat("p", { class: "kosong" }, "Tidak ada tugas aktif."));
        });
    }

    function bukaFormulir(opsi, id) {
        el("isi").textContent = "";
        tempel(el("isi"), formulirAksi(opsi, function () {
            muat();
        }));
        el("judul").textContent = opsi.judul;
        el("menu").hidden = true;
        window.scrollTo(0, 0);
    }

    function tombolAksi(teks, opsi, utama) {
        return buat("button", {
            type: "button", class: utama ? "tombol utama" : "tombol",
            onclick: function () {
                bukaFormulir(opsi);
            },
        }, teks);
    }

    function kartuTugas(t) {
        var dasar = "tugas/" + t.id + "/";
        return buat("div", { class: "kartu" },
            buat("div", { class: "baris" }, buat("strong", {}, t.instansi), lencana(t.peran), lencana(t.status)),
            buat("dl", {},
                butir("Petugas", t.petugas), butir("Tenggat", tanggal(t.tenggat)),
                butir("Instruksi", t.instruksi), butir("Hasil", t.hasil)),
            t.boleh.mulai ? tombolAksi("Mulai Kerjakan", {
                judul: "Mulai Kerjakan Tugas", tombol: "Mulai", jalur: dasar + "mulai", tanpaIsian: true,
            }, true) : null,
            t.boleh.selesai ? tombolAksi("Selesaikan Tugas", {
                judul: "Selesaikan Tugas", label: "Hasil Tugas", wajibTeks: true, pakaiFoto: true,
                tombol: "Kirim Hasil", jalur: dasar + "selesai",
            }, true) : null);
    }

    function layarRincian(nomor, id) {
        return minta("masalah/" + id).then(function (m) {
            if (nomor !== urutan) {
                return;
            }
            pasangMenu("tugas");
            var dasar = "masalah/" + m.id + "/";
            tampilkan(m.nomor, [
                buat("div", { class: "kartu" },
                    buat("div", { class: "baris" }, lencana(m.status),
                        m.lewat_tenggat ? lencana("Lewat Tenggat", "merah") : null),
                    buat("h2", {}, m.judul),
                    buat("p", { class: "uraian" }, m.uraian),
                    buat("dl", {},
                        butir("Kategori", m.kategori), butir("Prioritas", m.prioritas),
                        butir("Kalurahan", m.desa), butir("Pencatat", m.pembuat),
                        butir("Instansi Pencatat", m.instansi),
                        butir("Instansi Utama", m.instansi_utama), butir("Tenggat", tanggal(m.tenggat))),
                    deretFoto(m.foto)),
                m.boleh.mulai ? tombolAksi("Mulai Tangani", {
                    judul: "Mulai Tangani", tombol: "Mulai", jalur: dasar + "mulai", tanpaIsian: true,
                }, true) : null,
                m.boleh.lapor ? tombolAksi("Laporkan Hasil", {
                    judul: "Laporkan Hasil", label: "Hasil Penanganan", wajibTeks: true, pakaiFoto: true,
                    wajibFoto: true, tombol: "Kirim Laporan", jalur: dasar + "lapor",
                }, true) : null,
                m.boleh.catat ? tombolAksi("Catat Perkembangan", {
                    judul: "Catat Perkembangan", label: "Catatan", wajibTeks: true, pakaiFoto: true,
                    tombol: "Kirim Catatan", jalur: dasar + "catat",
                }) : null,
                m.tugas.length ? [buat("h3", {}, "Penugasan"), m.tugas.map(kartuTugas)] : null,
                m.riwayat.length ? [buat("h3", {}, "Perkembangan"), m.riwayat.map(function (r) {
                    return buat("div", { class: "kartu riwayat" },
                        buat("small", {}, r.waktu + " · " + r.oleh),
                        r.status ? lencana(r.status) : null,
                        r.catatan ? buat("p", { class: "uraian" }, r.catatan) : null,
                        deretFoto(r.foto));
                })] : null,
            ], true);
        });
    }

    function pasangMenu(aktif) {
        var menu = el("menu");
        menu.textContent = "";
        [["beranda", "Beranda"], ["tugas", "Tugas"]].forEach(function (satu) {
            tempel(menu, buat("a", {
                href: "#" + satu[0], class: satu[0] === aktif ? "aktif" : "",
                "aria-current": satu[0] === aktif ? "page" : false,
            }, satu[1]));
        });
        menu.hidden = false;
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
                tampilkan("Guyub", buat("div", { class: "kartu" }, buat("p", {}, galat.pesan),
                    buat("a", { class: "tombol utama", href: "/odoo" }, "Buka Backend"),
                    buat("a", { class: "tombol", href: KELUAR }, "Keluar")));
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
        window.location.hash = "#tugas";
    });
    muat();
}());
