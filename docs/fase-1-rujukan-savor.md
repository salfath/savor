# Fase 1 — Rujukan Savor lama dan aturan freeze

Catatan kerja Fase 1. Pengembangan baru hanya di `/home/salus/savor`. Clone nested `/home/salus/savor/savor` hanya dibaca sebagai rujukan alur, template cetak, dan kasus kafe. Clone itu tidak disalin ke bench dan tidak di-deploy.

Produk live: URY/Savor di `https://savor.gcg.web.id`. App live: `/home/salus/frappe-savor/apps/ury`.

## Aturan freeze

- Kerja baru masuk ke fondasi URY di `/home/salus/savor`.
- `/home/salus/savor/savor` tidak diubah untuk fitur baru dan tidak menjadi sumber deploy.
- Yang dipindahkan adalah perilaku dan alur kerja, bukan salinan kode Vue/Ionic Savor.

## Pola yang tidak boleh ikut

- `get_api_keys` untuk Guest di `savor/savorv2/api/guest.py`.
- `.env` atau kunci yang ter-commit di repo lama.
- Passphrase QR tetap. QR meja lama ada di `savor/savorv2/restaurant_v2/page/qr_table/`.
- Peran Guest yang terlalu luas, termasuk hook Guest di `savor/savorv2/hooks.py`.
- Field stok paralel seperti `menu_no_stock` pada item menu Savor.

## Inventaris kemampuan lama ke permukaan URY

| Kemampuan Savor lama | Rujukan di clone | Permukaan URY tujuan | Fase |
| --- | --- | --- | --- |
| Open Bill / Closed Bill (Bayar Nanti / Bayar Langsung) | `Restaurant Bill Type`, `savorv2/api/restaurant-management.py` | POS Invoice URY, alur kasir dan kapten | Fase 2 |
| Template struk dan KOT | `restaurant-management/src/views/Cashier/PrintInvoice.vue`, `PrintCooking.vue`, `savorv2/api/print.py` | Format cetak URY dan lapisan print POS v2 | Fase 2 / 4 |
| Status dapur per item: Received, Cooked, Served, Cancelled | `Restaurant Kitchen` | Mosaic / URY KOT | Fase 2 |
| Cek stok menu sebelum order | `menu_no_stock`, `savorv2/api/menu_stock.py` | Stok ERPNext dan `URY Menu` | Fase 2 |
| Bluetooth ESC/POS | `PairedDeviceBluetooth.vue`, `BluetoothSerial` di layar cetak Ionic | Adapter print POS v2 / shell mobile | Fase 3 / 4 |
| QR pesan, status pesanan, request bill | Guest SPA `restaurant-management/src/views/Guest/` | Self-order URY `/order` | Fase 5 |
| Gudang, stok habis/sedikit, pembelian langsung | `material_stock.py`, layar stok dapur | Item / Bin / Purchase Order ERPNext di app manajer | Fase 5 |
| Pembayaran lokal | README Midtrans; tidak ada di kode operasional Savor | Payment Request URY / Midtrans | Fase 6 |

## Siap dipakai fase berikutnya

Inventaris ini menjadi peta kerja Fase 2 sampai 6. Setiap fase mengambil perilaku dari kolom rujukan, lalu mengimplementasikannya sebagai aturan URY.
