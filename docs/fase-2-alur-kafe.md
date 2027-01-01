# Fase 2 — Alur kafe Indonesia di atas URY

Fase ini memindahkan perilaku kafe Savor lama ke aturan URY. Clone `/home/salus/savor/savor` hanya rujukan.

## Lingkup

- **Bayar Nanti / Bayar Langsung** pada POS Profile (`custom_bill_mode`: `Pay Later` / `Pay Now`).
- Bayar Nanti: pesanan masuk dapur saat dikirim, tagihan dibayar kemudian.
- Bayar Langsung: pesanan tersimpan, dapur menunggu sampai kasir menyelesaikan pembayaran.
- Status dapur per item: Diterima, Siap, Disajikan, Dibatalkan.
- Cek stok menu memakai Item, Bin, dan BOM ERPNext. Field `menu_no_stock` Savor lama tidak dipakai.

## Di luar lingkup

Klien mobile, cetak Bluetooth, polesan QR/gudang, dan Midtrans.

## Catatan operasi

Setelah kode terpasang, jalankan `bench --site savor.gcg.web.id migrate` agar field baru tersedia. Jangan menulis kunci atau secret ke repo.
