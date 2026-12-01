// Hanya agar aplikasi bisa dipasang dan memberi halaman pengganti saat tidak ada sambungan.
// Halaman aplikasi, data, dan foto tidak pernah disimpan.
"use strict";

// Awalan guyub- membedakan simpanan ini dari milik aplikasi lain di alamat yang sama
var SIMPANAN = "guyub-luring-1";
var LURING = "/jogja_guyub/static/lapangan/luring.html";
var BERKAS = [LURING, "/jogja_guyub/static/lapangan/luring.css",
    "/jogja_guyub/static/lapangan/ikon-192.png"];

self.addEventListener("install", function (peristiwa) {
    peristiwa.waitUntil(caches.open(SIMPANAN).then(function (simpanan) {
        return simpanan.addAll(BERKAS);
    }).then(function () {
        return self.skipWaiting();
    }));
});

self.addEventListener("activate", function (peristiwa) {
    peristiwa.waitUntil(caches.keys().then(function (nama) {
        return Promise.all(nama.filter(function (satu) {
            return satu.indexOf("guyub-") === 0 && satu !== SIMPANAN;
        }).map(function (satu) {
            return caches.delete(satu);
        }));
    }).then(function () {
        return self.clients.claim();
    }));
});

self.addEventListener("fetch", function (peristiwa) {
    var permintaan = peristiwa.request;
    var jalur = new URL(permintaan.url).pathname;
    if (permintaan.method !== "GET") {
        return;
    }
    if (permintaan.mode === "navigate" && jalur === "/guyub") {
        peristiwa.respondWith(fetch(permintaan).catch(function () {
            return caches.match(LURING);
        }));
    } else if (BERKAS.indexOf(jalur) !== -1) {
        peristiwa.respondWith(fetch(permintaan).catch(function () {
            return caches.match(jalur);
        }));
    }
});
