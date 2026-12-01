// Guyub Lapangan: pencatatan giat, pengaduan, dan POLIRAN, serta tindak lanjut tugas.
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
    // Tawaran pasang ke layar utama dari browser, bila ada
    var tawaranPasang = null;
    var nomorMedan = 0;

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

    // ── Isian ──

    function tandaiIsian() {
        adaIsian = true;
    }

    function kartuIsian(judul, namaIkon) {
        var kartu = buat("div", { class: "gy-kartu gy-isian" },
            judul ? buat("h2", { class: "gy-kartu-judul" }, ikon(namaIkon), judul) : null);
        for (var i = 2; i < arguments.length; i++) {
            tempel(kartu, arguments[i]);
        }
        return kartu;
    }

    function medan(label, kontrol, wajib) {
        var id = "medan-" + (++nomorMedan);
        kontrol.setAttribute("id", id);
        return buat("div", { class: "gy-medan" },
            buat("label", { class: "gy-label", for: id }, label + (wajib ? " *" : "")), kontrol);
    }

    // Formulir hanya dikirim lewat tombol kirim, bukan tombol Enter di kotak isian
    function tahanEnter(peristiwa) {
        if (peristiwa.key === "Enter") {
            peristiwa.preventDefault();
        }
    }

    function kotakIsi(sifat, nilai) {
        // autocomplete dimatikan agar browser tidak menyimpan data warga
        var node = buat("input", Object.assign(
            { type: "text", class: "gy-input", autocomplete: "off", oninput: tandaiIsian,
                onkeydown: tahanEnter }, sifat));
        if (nilai) {
            node.value = nilai;
        }
        return node;
    }

    function areaTeks(baris) {
        return buat("textarea", {
            rows: baris || 4, maxlength: 5000, class: "gy-textarea", oninput: tandaiIsian,
        });
    }

    function kotakPilih(daftar, nilai, kosongnya) {
        var node = buat("select", { class: "gy-input", onchange: tandaiIsian },
            kosongnya ? buat("option", { value: "" }, kosongnya) : null,
            daftar.map(function (satu) {
                return buat("option", { value: satu[0] }, satu[1]);
            }));
        node.value = nilai || "";
        return node;
    }

    function pilihBanyak(label, daftar) {
        var kotak = [];
        var node = buat("div", { class: "gy-medan" }, buat("span", { class: "gy-label" }, label),
            buat("div", { class: "gy-pilihan" }, daftar.map(function (satu) {
                var centang = buat("input", { type: "checkbox", onchange: tandaiIsian });
                kotak.push([satu[0], centang]);
                return buat("label", { class: "gy-centang" }, centang, buat("span", {}, satu[1]));
            })));
        return {
            node: node,
            nilai: function () {
                return kotak.filter(function (satu) {
                    return satu[1].checked;
                }).map(function (satu) {
                    return satu[0];
                });
            },
        };
    }

    // Pilihan dari server: kalurahan, instansi, atau usaha.
    // opsi: {banyak, terpilih: [[id, nama]], saran: [[id, nama]], wajib}
    function pencari(apa, label, opsi) {
        var terpilih = (opsi.terpilih || []).slice();
        var antre = null;
        var nomorCari = 0;
        var daftarPilih = buat("div", { class: "gy-terpilih" });
        var daftarHasil = buat("div", { class: "gy-hasil" });
        var kotak = kotakIsi({
            type: "search", placeholder: "Ketik minimal 2 huruf",
            oninput: function () {
                var kata = kotak.value.trim();
                var nomor = ++nomorCari;
                clearTimeout(antre);
                daftarHasil.textContent = "";
                if (kata.length < 2) {
                    return;
                }
                antre = setTimeout(function () {
                    minta("cari/" + apa + "?q=" + encodeURIComponent(kata)).then(function (hasil) {
                        // Jawaban untuk ketikan lama diabaikan
                        if (nomor !== nomorCari) {
                            return;
                        }
                        daftarHasil.textContent = "";
                        tempel(daftarHasil, hasil.length ? hasil.map(tombolHasil)
                            : buat("div", { class: "gy-hasil-kosong" }, "Tidak ditemukan."));
                    }, function (galat) {
                        if (nomor === nomorCari) {
                            beriTahu(galat.pesan || "Pencarian gagal.", true);
                        }
                    });
                }, 300);
            },
        });

        function pilih(satu) {
            nomorCari++;
            tandaiIsian();
            if (!opsi.banyak) {
                terpilih = [satu];
            } else if (!terpilih.some(function (ada) {
                return ada[0] === satu[0];
            })) {
                terpilih.push(satu);
            }
            kotak.value = "";
            daftarHasil.textContent = "";
            gambarTerpilih();
        }

        function tombolHasil(satu) {
            return buat("button", {
                type: "button", class: "gy-hasil-satu",
                onclick: function () {
                    pilih(satu);
                },
            }, satu[1]);
        }

        function gambarTerpilih() {
            daftarPilih.textContent = "";
            tempel(daftarPilih, terpilih.map(function (satu, n) {
                return buat("span", { class: "gy-chip" }, buat("span", {}, satu[1]), buat("button", {
                    type: "button", "aria-label": "Hapus " + satu[1],
                    onclick: function () {
                        tandaiIsian();
                        terpilih.splice(n, 1);
                        gambarTerpilih();
                    },
                }, "×"));
            }));
        }

        gambarTerpilih();
        var node = medan(label, kotak, opsi.wajib);
        if ((opsi.saran || []).length > 1) {
            tempel(node, buat("div", { class: "gy-saran" }, opsi.saran.map(tombolHasil)));
        }
        tempel(node, daftarHasil);
        tempel(node, daftarPilih);
        return {
            node: node,
            nilai: function () {
                var ids = terpilih.map(function (satu) {
                    return satu[0];
                });
                return opsi.banyak ? ids : ids[0];
            },
        };
    }

    function pencariDesa() {
        var binaan = awal.desa_binaan;
        // Terisi otomatis hanya bila pilihannya pasti
        return pencari("desa", "Kalurahan", {
            wajib: true, saran: binaan, terpilih: binaan.length === 1 ? binaan : [],
        });
    }

    function pengambilLokasi() {
        var titik = null;
        var tampil = buat("div", { class: "gy-lokasi" });
        var tulisan = buat("span", {}, "Ambil Titik Lokasi");
        var tombol = buat("button", { type: "button", class: "gy-tombol", onclick: ambil },
            ikon("fa-crosshairs"), tulisan);

        function selesaiMencari() {
            tombol.disabled = false;
            tulisan.textContent = titik ? "Ambil Ulang Titik" : "Ambil Titik Lokasi";
        }

        function gambarTitik() {
            tampil.textContent = "";
            if (titik) {
                tempel(tampil, [
                    buat("span", {}, ikon("fa-map-marker"), titik.latitude + ", " + titik.longitude
                        + " (akurasi \u00b1" + titik.akurasi + " m)"),
                    buat("button", {
                        type: "button", class: "gy-tautan",
                        onclick: function () {
                            titik = null;
                            gambarTitik();
                            selesaiMencari();
                        },
                    }, "Hapus titik"),
                ]);
            }
        }

        function ambil() {
            var geo = window.navigator && window.navigator.geolocation;
            if (!window.isSecureContext || !geo) {
                beriTahu("Lokasi hanya bisa diambil lewat sambungan aman (HTTPS).", true);
                return;
            }
            tombol.disabled = true;
            tulisan.textContent = "Mencari lokasi...";
            geo.getCurrentPosition(function (posisi) {
                // Formulir sudah ditutup sebelum lokasi didapat
                if (tampil.isConnected === false) {
                    return;
                }
                titik = {
                    latitude: Number(posisi.coords.latitude.toFixed(6)),
                    longitude: Number(posisi.coords.longitude.toFixed(6)),
                    akurasi: Math.round(posisi.coords.accuracy),
                };
                tandaiIsian();
                gambarTitik();
                selesaiMencari();
            }, function (galat) {
                if (tampil.isConnected === false) {
                    return;
                }
                selesaiMencari();
                beriTahu(galat.code === 1 ? "Izin lokasi ditolak."
                    : "Lokasi tidak ditemukan. Coba lagi di tempat terbuka.", true);
            }, { enableHighAccuracy: true, timeout: 20000, maximumAge: 0 });
        }

        return {
            node: kartuIsian("Titik Lokasi", "fa-map-marker", tombol, tampil),
            nilai: function () {
                return titik ? { latitude: titik.latitude, longitude: titik.longitude } : {};
            },
        };
    }

    // daftar: [[nama, label, ambil, wajib]]. Isian kosong tidak ikut dikirim.
    function kumpulkan(daftar, tetap) {
        var isi = Object.assign({}, tetap);
        for (var i = 0; i < daftar.length; i++) {
            var nilai = daftar[i][2]();
            if (typeof nilai === "string") {
                nilai = nilai.trim();
            }
            var kosongnya = nilai === undefined || nilai === null || nilai === "" || nilai === false
                || (Array.isArray(nilai) && !nilai.length);
            if (kosongnya) {
                if (daftar[i][3]) {
                    return { galat: daftar[i][1] + " wajib diisi." };
                }
            } else {
                isi[daftar[i][0]] = nilai;
            }
        }
        return { isi: isi };
    }

    // Angka bulat dari kotak isian; teks lain diteruskan apa adanya agar ditolak dengan jelas
    function angka(kotak) {
        return function () {
            var teks = String(kotak.value || "").trim();
            return /^\d+$/.test(teks) ? Number(teks) : teks;
        };
    }

    function nilaiDari(kotak) {
        return function () {
            return kotak.value;
        };
    }

    // ── Formulir ──

    // opsi: {judul, tombol, jalur, bagian, foto, periksa() -> {isi} atau {galat}, sesudah(hasil)}
    function formulir(opsi, batalkan) {
        // Satu kunci per formulir: kirim ulang tidak menggandakan data
        var kunci = kunciBaru();
        var tulisan = buat("span", {}, opsi.tombol);
        var tombol = buat("button", { type: "submit", class: "gy-tombol utama" }, ikon("fa-paper-plane"), tulisan);

        function proses(peristiwa) {
            peristiwa.preventDefault();
            if (sedangKirim) {
                return;
            }
            var hasil = opsi.periksa();
            if (hasil.galat) {
                beriTahu(hasil.galat, true);
                return;
            }
            sedangKirim = true;
            tombol.disabled = true;
            tulisan.textContent = "Mengirim...";
            kirim(opsi.jalur, hasil.isi, opsi.foto, kunci).then(function (data) {
                sedangKirim = false;
                adaIsian = false;
                (opsi.foto || []).forEach(function (satu) {
                    URL.revokeObjectURL(satu.alamat);
                });
                beriTahu("Tersimpan.");
                opsi.sesudah(data);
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
                batalkan();
            }
        }

        var badan = buat("div", { class: "gy-bagian" }, opsi.bagian);
        var wadah = buat("form", { class: "gy-formulir", onsubmit: proses, novalidate: true },
            badan,
            buat("div", { class: "gy-bilah-kirim" },
                buat("button", { type: "button", class: "gy-tombol", onclick: batal }, "Batal"),
                tombol));
        batalkanFormulir = batal;
        return wadah;
    }

    function bukaFormulir(opsi) {
        var wadah = el("isi");
        wadah.textContent = "";
        // Batal memuat ulang layar asal formulir
        tempel(wadah, formulir(opsi, muat));
        aturKerangka(opsi.judul, true);
        wadah.scrollTop = 0;
    }

    function ke(alamat) {
        if (window.location.hash === alamat) {
            muat();
        } else {
            window.location.hash = alamat;
        }
    }

    // Tindakan atas permasalahan dan tugas. opsi: {judul, label, wajibTeks, pakaiFoto, wajibFoto,
    // tombol, jalur, tanpaIsian}
    function formAksi(opsi) {
        var foto = [];
        var teks = opsi.tanpaIsian ? null : areaTeks(5);
        bukaFormulir({
            judul: opsi.judul, tombol: opsi.tombol, jalur: opsi.jalur, foto: foto, sesudah: muat,
            bagian: [
                teks ? kartuIsian(null, null, medan(opsi.label, teks, opsi.wajibTeks))
                    : kartuIsian(null, null, buat("p", {}, "Tekan " + opsi.tombol + " untuk melanjutkan.")),
                opsi.pakaiFoto ? pemilihFoto(foto) : null,
                opsi.wajibFoto ? buat("p", { class: "gy-label" }, "Foto bukti wajib") : null,
            ],
            periksa: function () {
                var isiTeks = teks ? teks.value.trim() : "";
                if (opsi.wajibTeks && !isiTeks) {
                    return { galat: opsi.label + " wajib diisi." };
                }
                if (opsi.wajibFoto && !foto.length) {
                    return { galat: "Foto bukti wajib dilampirkan." };
                }
                return { isi: teks ? { teks: isiTeks } : {} };
            },
        });
    }

    function formGiat() {
        var foto = [];
        var jenis = awal.giat.jenis;
        var tanggalGiat = kotakIsi({ type: "date", max: awal.hari_ini }, awal.hari_ini);
        var desa = pencariDesa();
        var uraian = areaTeks(4);
        var aspirasi = areaTeks(3);
        var peserta = pencari("instansi", "Instansi Peserta", { banyak: true });
        var lokasi = pengambilLokasi();
        bukaFormulir({
            judul: "Catat " + jenis, tombol: "Simpan " + jenis, jalur: "giat/baru", foto: foto,
            sesudah: function () {
                ke("#giat");
            },
            bagian: [
                kartuIsian("Kegiatan", "fa-street-view", medan("Tanggal", tanggalGiat), desa.node,
                    medan("Uraian Kegiatan", uraian, true), medan("Aspirasi Warga", aspirasi),
                    peserta.node),
                pemilihFoto(foto),
                lokasi.node,
            ],
            periksa: function () {
                return kumpulkan([
                    ["desa_id", "Kalurahan", desa.nilai, true],
                    ["uraian", "Uraian Kegiatan", nilaiDari(uraian), true],
                    ["tanggal", "Tanggal", nilaiDari(tanggalGiat)],
                    ["aspirasi", "Aspirasi Warga", nilaiDari(aspirasi)],
                    ["peserta_instansi_ids", "Instansi Peserta", peserta.nilai],
                ], lokasi.nilai());
            },
        });
    }

    function infoGiat(giat) {
        return giat ? kartuIsian("Dari Giat", "fa-link",
            butir("Nomor", giat.nomor), butir("Tanggal", tanggal(giat.tanggal)),
            butir("Kalurahan", giat.desa)) : null;
    }

    // giat diisi bila pengaduan dicatat dari sebuah giat
    function formMasalah(giat) {
        var foto = [];
        var judul = kotakIsi({ maxlength: 200 });
        var kategori = kotakPilih(awal.kategori, "", "Pilih kategori");
        // Asal Giat Lapangan hanya sah bila ada giatnya, jadi tidak ditawarkan tanpa giat
        var asal = giat ? null : kotakPilih(awal.asal.filter(function (satu) {
            return satu[0] !== "giat";
        }), "pengaduan");
        var prioritas = kotakPilih(awal.prioritas, "2_sedang");
        var desa = giat ? pencari("desa", "Kalurahan", { wajib: true, terpilih: [[giat.desa_id, giat.desa]] })
            : pencariDesa();
        var uraian = areaTeks(5);
        var lokasi = pengambilLokasi();
        bukaFormulir({
            judul: "Catat Pengaduan", tombol: "Simpan Pengaduan", jalur: "masalah/baru", foto: foto,
            sesudah: function (data) {
                asalRincian = "#pengaduan";
                ke("#masalah/" + data.id);
            },
            bagian: [
                infoGiat(giat),
                kartuIsian("Permasalahan", "fa-bullhorn", medan("Judul", judul, true),
                    medan("Kategori", kategori, true), asal ? medan("Asal", asal, true) : null,
                    medan("Prioritas", prioritas), desa.node, medan("Uraian", uraian, true)),
                pemilihFoto(foto),
                lokasi.node,
            ],
            periksa: function () {
                var tetap = lokasi.nilai();
                if (giat) {
                    tetap.asal = "giat";
                    tetap.sambang_id = giat.id;
                }
                return kumpulkan([
                    ["judul", "Judul", nilaiDari(judul), true],
                    ["kategori_id", "Kategori", function () {
                        return Number(kategori.value) || "";
                    }, true],
                    asal ? ["asal", "Asal", nilaiDari(asal), true] : null,
                    ["prioritas", "Prioritas", nilaiDari(prioritas)],
                    ["desa_id", "Kalurahan", desa.nilai, true],
                    ["uraian", "Uraian", nilaiDari(uraian), true],
                ].filter(Boolean), tetap);
            },
        });
    }

    function formPencari(giat) {
        var nama = kotakIsi({ maxlength: 100 });
        var usia = kotakIsi({ inputmode: "numeric", maxlength: 2 });
        var kelamin = kotakPilih([["L", "Laki-laki"], ["P", "Perempuan"]], "", "Pilih jenis kelamin");
        var desa = giat ? pencari("desa", "Kalurahan", { wajib: true, terpilih: [[giat.desa_id, giat.desa]] })
            : pencariDesa();
        var pendidikan = kotakPilih(awal.pendidikan, "", "Pilih pendidikan");
        var kontak = kotakIsi({ inputmode: "tel", maxlength: 50 });
        var keahlian = pilihBanyak("Keahlian Dimiliki", awal.keahlian);
        var minat = pilihBanyak("Keahlian Diminati", awal.keahlian);
        var setuju = buat("input", { type: "checkbox", onchange: tandaiIsian });
        bukaFormulir({
            judul: "Tambah Pencari Kerja", tombol: "Simpan Data", jalur: "pencari/baru",
            sesudah: function () {
                ke("#poliran");
            },
            bagian: [
                infoGiat(giat),
                kartuIsian("Data Warga", "fa-user", medan("Nama", nama, true), medan("Usia", usia, true),
                    medan("Jenis Kelamin", kelamin, true), desa.node,
                    medan("Pendidikan Terakhir", pendidikan, true), medan("Kontak", kontak)),
                kartuIsian("Keahlian", "fa-wrench", keahlian.node, minat.node),
                kartuIsian(null, null, buat("label", { class: "gy-setuju" }, setuju,
                    buat("span", {}, "Warga Setuju Didata dan Diteruskan ke Pemberi Kerja *"))),
            ],
            periksa: function () {
                return kumpulkan([
                    ["name", "Nama", nilaiDari(nama), true],
                    ["usia", "Usia", angka(usia), true],
                    ["jenis_kelamin", "Jenis Kelamin", nilaiDari(kelamin), true],
                    ["desa_id", "Kalurahan", desa.nilai, true],
                    ["pendidikan", "Pendidikan Terakhir", nilaiDari(pendidikan), true],
                    ["persetujuan", "Persetujuan warga", function () {
                        return setuju.checked === true;
                    }, true],
                    ["kontak", "Kontak", nilaiDari(kontak)],
                    ["keahlian_ids", "Keahlian Dimiliki", keahlian.nilai],
                    ["minat_ids", "Keahlian Diminati", minat.nilai],
                ], giat ? { sambang_id: giat.id } : {});
            },
        });
    }

    function formUsaha(giat) {
        var nama = kotakIsi({ maxlength: 150 });
        var jenis = kotakPilih(awal.jenis_usaha, "", "Pilih jenis");
        var bidang = kotakIsi({ maxlength: 100 });
        var desa = giat ? pencari("desa", "Kalurahan", { wajib: true, terpilih: [[giat.desa_id, giat.desa]] })
            : pencariDesa();
        var alamat = kotakIsi({ maxlength: 200 });
        var narahubung = kotakIsi({ maxlength: 100 });
        var kontak = kotakIsi({ inputmode: "tel", maxlength: 50 });
        var lokasi = pengambilLokasi();
        bukaFormulir({
            judul: "Tambah Usaha", tombol: "Simpan Usaha", jalur: "usaha/baru",
            sesudah: function () {
                ke("#poliran");
            },
            bagian: [
                infoGiat(giat),
                kartuIsian("Usaha/Pemberi Kerja", "fa-industry", medan("Nama Usaha", nama, true),
                    medan("Jenis", jenis, true), medan("Bidang Usaha", bidang), desa.node,
                    medan("Alamat", alamat), medan("Narahubung", narahubung), medan("Kontak", kontak)),
                lokasi.node,
            ],
            periksa: function () {
                var tetap = lokasi.nilai();
                if (giat) {
                    tetap.sambang_id = giat.id;
                }
                return kumpulkan([
                    ["name", "Nama Usaha", nilaiDari(nama), true],
                    ["jenis", "Jenis", nilaiDari(jenis), true],
                    ["desa_id", "Kalurahan", desa.nilai, true],
                    ["bidang", "Bidang Usaha", nilaiDari(bidang)],
                    ["alamat", "Alamat", nilaiDari(alamat)],
                    ["narahubung", "Narahubung", nilaiDari(narahubung)],
                    ["kontak", "Kontak", nilaiDari(kontak)],
                ], tetap);
            },
        });
    }

    // usaha: [id, nama] bila dibuka dari kartu usaha
    function formKebutuhan(usaha) {
        var tempat = pencari("usaha", "Usaha", { wajib: true, terpilih: usaha ? [usaha] : [] });
        var posisi = kotakIsi({ maxlength: 100 });
        var jumlah = kotakIsi({ inputmode: "numeric", maxlength: 5 }, "1");
        var keahlian = pilihBanyak("Keahlian Dibutuhkan", awal.keahlian);
        var pendidikan = kotakPilih(awal.pendidikan, "", "Tidak dibatasi");
        var usiaMin = kotakIsi({ inputmode: "numeric", maxlength: 2 });
        var usiaMax = kotakIsi({ inputmode: "numeric", maxlength: 2 });
        var batas = kotakIsi({ type: "date" });
        bukaFormulir({
            judul: "Kebutuhan Tenaga Kerja", tombol: "Simpan Kebutuhan", jalur: "kebutuhan/baru",
            sesudah: function () {
                ke("#poliran");
            },
            bagian: [
                kartuIsian("Kebutuhan", "fa-briefcase", tempat.node, medan("Posisi", posisi, true),
                    medan("Jumlah Dibutuhkan", jumlah, true), medan("Batas Waktu", batas)),
                kartuIsian("Syarat", "fa-check-square-o", keahlian.node,
                    medan("Pendidikan Minimal", pendidikan), medan("Usia Minimal", usiaMin),
                    medan("Usia Maksimal", usiaMax)),
            ],
            periksa: function () {
                return kumpulkan([
                    ["usaha_id", "Usaha", tempat.nilai, true],
                    ["posisi", "Posisi", nilaiDari(posisi), true],
                    ["jumlah", "Jumlah Dibutuhkan", angka(jumlah), true],
                    ["batas_waktu", "Batas Waktu", nilaiDari(batas)],
                    ["keahlian_ids", "Keahlian Dibutuhkan", keahlian.nilai],
                    ["pendidikan_min", "Pendidikan Minimal", nilaiDari(pendidikan)],
                    ["usia_min", "Usia Minimal", angka(usiaMin)],
                    ["usia_max", "Usia Maksimal", angka(usiaMax)],
                ], {});
            },
        });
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
                catatCepat(data),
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

    function pasangAplikasi() {
        var tawaran = tawaranPasang;
        // Satu tawaran hanya bisa dipakai sekali
        tawaranPasang = null;
        if (tawaran) {
            tawaran.prompt();
            muat();
        }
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
                tawaranPasang ? tombolBuka("Pasang di Layar Utama", "fa-download", pasangAplikasi) : null,
                buat("button", { type: "button", class: "gy-tombol utama", onclick: konfirmasiKeluar },
                    ikon("fa-sign-out"), "Keluar dari Akun"),
            ]);
        });
    }

    function tombolBuka(teks, nama, buka, utama) {
        return buat("button", {
            type: "button", class: utama ? "gy-tombol utama" : "gy-tombol", onclick: buka,
        }, ikon(nama), teks);
    }

    function tombolAksi(teks, nama, opsi, utama) {
        return tombolBuka(teks, nama, function () {
            formAksi(opsi);
        }, utama);
    }

    function ubin(teks, nama, buka) {
        return buat("button", { type: "button", class: "gy-ubin", onclick: buka },
            buat("span", { class: "gy-item-ikon" }, ikon(nama)), buat("span", {}, teks));
    }

    function catatCepat(data) {
        return buat("section", { class: "gy-bagian" },
            judulBagian("fa-bolt", "Catat Cepat"),
            buat("div", { class: "gy-cepat" },
                data.giat.boleh ? ubin(data.giat.jenis, "fa-street-view", formGiat) : null,
                ubin("Pengaduan", "fa-bullhorn", function () {
                    formMasalah(null);
                }),
                data.poliran ? ubin("Pencari Kerja", "fa-user-plus", function () {
                    formPencari(null);
                }) : null,
                data.poliran ? ubin("Usaha", "fa-industry", function () {
                    formUsaha(null);
                }) : null),
            data.poliran ? buat("a", { class: "gy-item", href: "#poliran" },
                buat("span", { class: "gy-item-ikon" }, ikon("fa-users")),
                buat("div", { class: "gy-item-isi" },
                    buat("div", { class: "gy-item-judul" }, "Data POLIRAN Saya"),
                    buat("div", { class: "gy-item-meta" }, "Pencari kerja, usaha, dan kebutuhan")),
                ikon("fa-chevron-right")) : null);
    }

    function kartuGiat(g) {
        return buat("div", { class: "gy-kartu" },
            buat("div", { class: "gy-item-kepala" },
                buat("span", { class: "gy-item-kode" }, g.nomor), lencana(g.jenis)),
            buat("div", { class: "gy-item-meta" },
                buat("span", {}, ikon("fa-map-marker"), g.desa),
                buat("span", {}, ikon("fa-calendar"), tanggal(g.tanggal)),
                g.foto ? buat("span", {}, ikon("fa-camera"), g.foto) : null),
            buat("p", { class: "gy-uraian" }, g.uraian),
            buat("div", { class: "gy-tombol-deret" },
                tombolBuka("Pengaduan", "fa-bullhorn", function () {
                    formMasalah(g);
                }),
                awal.poliran ? tombolBuka("Pencari Kerja", "fa-user-plus", function () {
                    formPencari(g);
                }) : null,
                awal.poliran ? tombolBuka("Usaha", "fa-industry", function () {
                    formUsaha(g);
                }) : null));
    }

    function layarGiat(nomor) {
        return minta("giat").then(function (daftar) {
            if (nomor !== urutan) {
                return;
            }
            var jenis = awal.giat.jenis;
            pasangMenu("giat");
            tampilkan(jenis, [
                tombolBuka("Catat " + jenis, "fa-plus", formGiat, true),
                buat("section", { class: "gy-bagian" },
                    judulBagian("fa-street-view", jenis + " Saya", daftar.length),
                    daftar.length ? daftar.map(kartuGiat) : kosong("fa-folder-open-o", "Belum ada catatan.")),
            ]);
        });
    }

    function layarPengaduan(nomor) {
        return minta("masalah").then(function (daftar) {
            if (nomor !== urutan) {
                return;
            }
            asalRincian = "#pengaduan";
            pasangMenu("pengaduan");
            tampilkan("Pengaduan", [
                tombolBuka("Catat Pengaduan", "fa-plus", function () {
                    formMasalah(null);
                }, true),
                buat("section", { class: "gy-bagian" },
                    judulBagian("fa-bullhorn", "Pengaduan Saya", daftar.length),
                    daftar.length ? daftar.map(itemMasalah) : kosong("fa-folder-open-o", "Belum ada catatan.")),
            ]);
        });
    }

    function barisData(namaIkon, judul, keterangan, tanda) {
        return buat("div", { class: "gy-item" },
            buat("span", { class: "gy-item-ikon" }, ikon(namaIkon)),
            buat("div", { class: "gy-item-isi" },
                buat("div", { class: "gy-item-judul" }, judul),
                buat("div", { class: "gy-item-meta" }, keterangan)),
            tanda);
    }

    function layarPoliran(nomor) {
        return Promise.all([minta("pencari"), minta("usaha")]).then(function (hasil) {
            if (nomor !== urutan) {
                return;
            }
            var warga = hasil[0];
            var usaha = hasil[1];
            asalRincian = "#beranda";
            tampilkan("POLIRAN", [
                buat("div", { class: "gy-aksi" },
                    tombolBuka("Tambah Pencari Kerja", "fa-user-plus", function () {
                        formPencari(null);
                    }, true),
                    tombolBuka("Tambah Usaha", "fa-industry", function () {
                        formUsaha(null);
                    }),
                    tombolBuka("Tambah Kebutuhan Kerja", "fa-briefcase", function () {
                        formKebutuhan(null);
                    })),
                buat("section", { class: "gy-bagian" },
                    judulBagian("fa-users", "Pencari Kerja Saya", warga.length),
                    warga.length ? warga.map(function (w) {
                        return barisData("fa-user", w.nama, w.usia + " tahun \u00b7 " + w.desa,
                            lencana(w.status));
                    }) : kosong("fa-folder-open-o", "Belum ada catatan.")),
                buat("section", { class: "gy-bagian" },
                    judulBagian("fa-industry", "Usaha Saya", usaha.length),
                    usaha.length ? usaha.map(function (u) {
                        return barisData("fa-industry", u.nama,
                            u.jenis + " \u00b7 " + u.desa + " \u00b7 " + u.kebutuhan + " kebutuhan",
                            buat("button", {
                                type: "button", class: "gy-kecil", "aria-label": "Tambah kebutuhan " + u.nama,
                                onclick: function () {
                                    formKebutuhan([u.id, u.nama]);
                                },
                            }, ikon("fa-plus")));
                    }) : kosong("fa-folder-open-o", "Belum ada catatan.")),
            ], true);
        });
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
        [["beranda", "Beranda", "fa-home"],
            awal && awal.giat.boleh ? ["giat", awal.giat.jenis, "fa-street-view"] : null,
            ["pengaduan", "Pengaduan", "fa-bullhorn"], ["tugas", "Tugas", "fa-tasks"],
            ["profil", "Profil", "fa-user-circle"]].filter(Boolean).forEach(function (satu) {
            var lewat = satu[0] === "tugas" && awal && awal.jumlah_lewat;
            tempel(menu, buat("a", {
                href: "#" + satu[0], class: satu[0] === aktif ? "aktif" : "",
                "aria-current": satu[0] === aktif ? "page" : false,
            }, buat("span", { class: "gy-menu-ikon" }, ikon(satu[2])), buat("span", {}, satu[1]),
                lewat ? buat("span", { class: "gy-menu-angka", title: "Lewat tenggat" }, lewat) : null));
        });
        menu.hidden = false;
    }

    // ── Perpindahan layar ──

    function muat() {
        var nomor = ++urutan;
        var bagian = window.location.hash.replace(/^#/, "").split("/");
        alamatAktif = window.location.hash;
        // Dipilih sesudah data awal ada, karena layar yang tersedia bergantung pada pengguna
        function layar() {
            if (bagian[0] === "masalah" && /^\d+$/.test(bagian[1] || "")) {
                return layarRincian(nomor, bagian[1]);
            }
            if (bagian[0] === "giat" && awal.giat.boleh) {
                return layarGiat(nomor);
            }
            if (bagian[0] === "poliran" && awal.poliran) {
                return layarPoliran(nomor);
            }
            var lain = { pengaduan: layarPengaduan, tugas: layarTugas, profil: layarProfil };
            return (Object.prototype.hasOwnProperty.call(lain, bagian[0]) ? lain[bagian[0]]
                : layarBeranda)(nomor);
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
            tampilkan("Guyub", tampilanGagal(galat, muat), Boolean(bagian[1]) || bagian[0] === "poliran");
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
    window.addEventListener("beforeinstallprompt", function (peristiwa) {
        peristiwa.preventDefault();
        tawaranPasang = peristiwa;
    });
    window.addEventListener("appinstalled", function () {
        tawaranPasang = null;
    });
    // Hanya tersedia lewat HTTPS atau localhost
    if (window.navigator && window.navigator.serviceWorker) {
        window.navigator.serviceWorker.register("/guyub/sw.js", { scope: "/guyub" }).catch(function (galat) {
            window.console.error(galat);
        });
    }
    muat();
}());
