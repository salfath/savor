# UAT perangkat dan jaringan Savor

Dokumen ini mencatat batas yang belum dibuktikan di perangkat. Jangan menyatakan transaksi offline penuh, APK rilis, atau printer Bluetooth lulus sebelum checklist ini dicentang di hardware sungguhan.

## Yang sudah ada di kode

- PWA `/pos` dan `/mosaic` hanya men-cache aset statis `/assets/`. Login, API, dan HTML ber-CSRF tetap diambil dari jaringan.
- Shell Android Capacitor membuka `https://savor.gcg.web.id/kerja`.
- APK/AAB tidak disimpan di repo. Build dilakukan dari `mobile/` saat dibutuhkan.
- Printer kasir mendukung Bluetooth SPP, lebar 58 mm sebagai default, serta 80 mm.

## Checklist sebelum pilot

- [ ] Pasang PWA, login, logout, lalu login ulang di ponsel dan tablet.
- [ ] Putuskan jaringan saat membuka kasir, dapur, dan pesan dari meja. Pastikan transaksi tidak dianggap tersimpan jika API gagal.
- [ ] Sambungkan kembali jaringan dan pastikan data draf tidak dobel.
- [ ] Uji izin Bluetooth Android, pemasangan printer 58 mm, lalu 80 mm.
- [ ] Cetak struk, gagalkan printer, sambungkan ulang, lalu cetak ulang.
- [ ] Uji aplikasi Android terpasang: buka, login, bayar, cetak, tutup, buka lagi.

## Yang tidak diklaim

Savor belum menyediakan antrean transaksi offline. Jika jaringan putus, kasir menunggu koneksi. Hasil uji di emulator atau browser desktop tidak menggantikan uji printer dan izin Android.
