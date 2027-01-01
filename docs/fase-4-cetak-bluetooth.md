# Fase 4 — Cetak Bluetooth ESC/POS

Fase ini memindahkan cetak thermal Savor lama ke POS v2 dan shell Android. Clone `/home/salus/savor/savor` hanya rujukan.

## Lingkup

- Printer Bluetooth serial klasik, sama seperti `BluetoothSerial` pada aplikasi Ionic lama.
- Struk kasir dan tiket dapur memakai encoder ESC/POS: inisialisasi, perataan, huruf kecil/sedang, tabel menu, garis pemisah, lalu potong kertas.
- Ukuran kertas 58 mm menjadi default. Nilai lama tetap dipakai: huruf `small`, lebar tabel 20, dan 32 garis.
- Ukuran 80 mm memakai lebar tabel 32 dan 48 garis.
- Kasir dan kapten memilih printer yang sudah dipasangkan dari Pengaturan POS.
- QZ Tray, printer jaringan, dan cetak halaman tetap dipakai di browser desktop.

## Di luar lingkup

Polesan QR/gudang dan Midtrans.

## Catatan operasi

Setelah kode terpasang, jalankan `bench --site savor.gcg.web.id migrate` agar field kertas tersedia, lalu bangun ulang POS dan APK Android. Jangan menulis kunci atau secret ke repo.
