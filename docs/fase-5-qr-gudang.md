# Fase 5 — QR pesan mandiri dan gudang

Fase ini merapikan alur tamu di `/order` dan menambahkan gudang di aplikasi manajer. Clone `/home/salus/savor/savor` hanya rujukan perilaku.

## Lingkup

- Tamu tanpa tautan meja melihat pemindai kamera, atau bisa menempel tautan QR.
- Status dapur per item tampil di pesanan tamu: Diterima, Selesai Dimasak, Tersaji, Dibatalkan.
- Halaman tamu menyegarkan pesanan dan permintaan tagihan secara berkala.
- Manajer mencetak QR meja bertanda tangan dari `/ury/qr`. Jika profil pesan mandiri belum ada, manajer dapat mengaktifkannya tanpa melihat secret.
- Manajer melihat stok habis, sedikit, dan cukup di `/ury/warehouse` dari Item dan Bin gudang profil kasir.
- Pembelian langsung membuat Purchase Order lalu Purchase Receipt. Akun kas lama tidak dipakai.

Ambang stok: habis jika jumlah `<= 0`, sedikit jika `1` sampai `10`, cukup jika lebih dari `10`.

## Di luar lingkup

Pembayaran Midtrans ada di Fase 6.

## Catatan operasi

Jangan memakai passphrase QR tetap, kunci Guest, atau field stok paralel. Secret penandatangan QR tetap di server.
