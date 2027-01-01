# Fase 3 — Klien mobile Savor

Fase ini membungkus layar Kapten, Kasir, dan Dapur URY agar bisa dipakai di ponsel dan tablet. Clone Ionic Savor lama tidak dihidupkan lagi.

## Lingkup

- PWA untuk `/pos` (kasir dan kapten) dan `/mosaic` (dapur).
- Kapten tetap mobile-first di `/pos/order`.
- Kasir tidak lagi diblokir di bawah 1024px. Menu, keranjang, dan daftar pesanan menyesuaikan layar sempit.
- Dapur memakai kartu tiket yang muat di ponsel.
- Shell Android Capacitor di `mobile/` membuka `https://savor.gcg.web.id/kerja`.

## Di luar lingkup

Cetak Bluetooth ESC/POS, polesan QR/gudang, dan Midtrans. Itu Fase 4 sampai 6.

## Pasang di ponsel

1. Buka stasiun dari `/kerja`.
2. Di browser, pilih pasang aplikasi atau tambahkan ke layar utama.
3. Untuk Android, bangun APK debug dari `mobile/` setelah dependensi Capacitor terpasang. Build Android membutuhkan JDK 21 dan Android SDK yang memuat platform 36.

Service worker hanya men-cache aset statis `/assets/`. Halaman login, API, dan HTML ber-CSRF tetap diambil dari jaringan.

## Catatan operasi

Setelah kode terpasang, bangun ulang POS dan Mosaic agar manifest ikut ke HTML. Jangan menulis kunci atau secret ke repo.
