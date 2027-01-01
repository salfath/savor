# Panduan pengguna Savor

Panduan ini untuk staf restoran dan tamu yang memakai Savor di `https://savor.gcg.web.id`.

Savor dipakai untuk kerja harian resto: buka kasir, ambil pesanan, kirim ke dapur, cetak tagihan, terima pembayaran, lalu tutup shift. Semua layar memakai data restoran yang sama.

Label di aplikasi memakai **Kasir**, **Pramusaji**, **Dapur**, dan **Manajer**. Layar pramusaji ada di `/pos/order`. Layar tamu ada di `/order`. Keduanya berbeda.

## 1. Peta layar

| Siapa | Alamat | Untuk apa |
|---|---|---|
| Siapa saja | `https://savor.gcg.web.id/` | Halaman depan |
| Staf | `https://savor.gcg.web.id/login` | Masuk |
| Staf yang sudah masuk | `https://savor.gcg.web.id/kerja` | Pilih tempat kerja |
| Kasir | `https://savor.gcg.web.id/pos` | Buka sesi, layani meja, tutup tagihan |
| Pramusaji | `https://savor.gcg.web.id/pos/order` | Ambil pesanan di lantai |
| Dapur | `https://savor.gcg.web.id/mosaic` | Lihat tiket dan tandai hidangan |
| Manajer | `https://savor.gcg.web.id/ury` | Menu, meja, laporan, pengaturan |
| Tamu | `https://savor.gcg.web.id/order` | Pesan dari meja setelah pindai QR |

Di ponsel, buka Kasir, Pramusaji, atau Dapur dari `/kerja`, lalu pasang ke layar utama.

## 2. Masuk dan keluar

1. Buka `https://savor.gcg.web.id/login`.
2. Isi **Email atau nama pengguna** dan **Kata sandi**.
3. Tekan ikon mata jika ingin melihat kata sandi. Tekan lagi untuk menyembunyikan.
4. Tekan **Masuk**.
5. Setelah berhasil, Anda masuk ke **Ruang kerja**.

Jika nama atau kata sandi salah, muncul **Nama pengguna atau kata sandi tidak cocok.** Jika jaringan putus, muncul **Tidak bisa terhubung. Coba lagi.**

Untuk keluar, tekan **Keluar** di ruang kerja, atau pilih **Keluar** dari menu pengguna di layar kasir, dapur, atau manajer.

Halaman `/kerja` menampilkan keempat kartu kepada semua staf yang sudah masuk. Izin dicek saat layar dibuka. Jika peran Anda tidak cocok, muncul **Akses ditolak** atau **Izin diperlukan**.

## 3. Peran

| Peran di akun | Layar utama | Boleh | Tidak boleh |
|---|---|---|---|
| Kasir | `/pos` | Buka dan tutup sesi, buat pesanan, cetak tagihan, terima bayar | Mengubah tarif pajak, menu, atau QR dari layar kasir |
| Pramusaji | `/pos/order` | Ambil pesanan meja, kirim ke dapur, cetak tagihan | Membuka atau menutup kasir, menerima pembayaran, mengubah tagihan yang sudah dicetak |
| Dapur | `/mosaic` | Lihat tiket, tandai **Siap** dan **Sajikan** | Menutup tagihan atau mengubah menu |
| Manajer | `/ury` | Pantau penjualan, atur menu, meja, QR, stok, pengguna, laporan | — |
| Tamu | `/order` | Pesan dari meja, minta tagihan | Menutup tagihan sendiri |

Akun dapur harus terdaftar di cabang. Jika dapur gagal memuat tiket, minta manajer memeriksa data pengguna cabang.

Manajer sistem tidak otomatis masuk ruang manajer. Akun itu perlu peran manajer restoran.

## 4. Kondisi operasional yang perlu diketahui

Bagian ini mengikuti pengaturan resto saat panduan ditulis. Manajer dapat mengubahnya kemudian.

- Tarif service dan PBJT masih 0. Tagihan masih memakai templat pajak resto yang berlaku, saat ini 11%. Di pembayaran dan struk, pajak itu tampil sebagai **PPN**.
- **Service** dan **PBJT** baru muncul setelah manajer mengisi tarifnya di **Cabang**.
- NPWP belum terisi, jadi struk belum mencetak NPWP. Setelah NPWP perusahaan diisi, baris **NPWP** ikut tercetak.
- Pesan dari meja belum aktif. Manajer perlu membuka **QR meja** lalu menekan **Aktifkan pesan dari meja**.
- Stok bahan masih kosong. Menu yang tidak dilacak stok tetap bisa dijual.
- QRIS dinamis belum aktif. Kasir menandai QRIS statis setelah pembayaran masuk ke rekening resto.
- Tamu membayar di kasir. Tamu tidak menutup tagihan dari ponsel.

## 5. Alur satu shift

Urutan kerja yang biasa dipakai:

1. Manajer memastikan menu, meja, dan akun staf sudah siap.
2. Kasir membuka sesi kasir.
3. Pramusaji atau kasir mengambil pesanan.
4. Dapur mengerjakan tiket, menandai **Siap**, lalu **Sajikan**.
5. Kasir mencetak tagihan, menerima Tunai, Kartu, atau QRIS, lalu mencetak struk.
6. Kasir menutup shift dan mengisi jumlah penutupan.

Jika resto memakai Bayar Langsung, dapur baru mengerjakan pesanan setelah kasir menyelesaikan pembayaran. Jika memakai Bayar Nanti, dapur langsung mendapat tiket saat pesanan dikirim.

## 6. Kasir

### 6.1 Buka sesi

1. Dari `/kerja`, buka **Kasir**.
2. Jika sesi belum ada, muncul **Buka sesi kasir**.
3. Periksa **Perusahaan**, **Cabang**, **Restoran**, dan **Kasir**.
4. Isi **Saldo awal** untuk **Tunai**, **Kartu**, dan **QRIS**. Saldo awal adalah uang atau nilai yang Anda nyatakan di awal shift.
5. Tekan **Buka sesi kasir**.
6. Jika semua saldo 0, tekan **Konfirmasi dan buka**.
7. Jika ada **Daftar periksa pembukaan**, centang item wajib, isi catatan bila perlu, lalu kirim.

Pesan yang sering muncul:

- **Anda tidak berhak membuka sesi. Hubungi manajer.**
- **Sesi kemarin belum ditutup.** Tutup sesi sebelumnya, atau minta manajer.
- **Sesi terbuka di tempat lain.** Lanjutkan hanya jika itu sesi Anda.
- **Kasir utama belum membuka kasir.** Tunggu kasir utama pada mode banyak kasir.

Pramusaji tidak bisa membuka sesi. Jika kasir belum buka, pramusaji melihat **Sesi kasir belum dibuka**.

### 6.2 Layar kasir

Navigasi bawah:

- **Ringkasan** — angka shift
- **Kasir** — menu dan keranjang
- **Meja** — denah meja
- **Reservasi** — hanya jika cabang mengaktifkan reservasi
- **Pesanan** — daftar tagihan
- **Pengaturan** — kertas dan printer

Jenis pesanan:

- **Makan di tempat** — wajib pilih meja
- **Bawa pulang**
- **Antar**
- **Pesan lewat telepon**
- **Pesan antar** — pilih platform pesan antar lebih dulu

Pelanggan wajib dipilih sebelum pesanan dikirim. Cari pelanggan, atau tekan **Tambah pelanggan**. Untuk makan di tempat, isi jumlah **Tamu**.

### 6.3 Ambil pesanan

1. Buka **Kasir**.
2. Pilih jenis pesanan. Untuk makan di tempat, pilih meja kosong.
3. Ketuk menu untuk menambah 1. Ketuk dua kali jika hidangan punya varian, tambahan, atau catatan.
4. Hidangan bertanda **Habis** tidak bisa dipilih.
5. Ubah jumlah di keranjang. Pakai **Ubah hidangan** untuk mengganti pilihan.
6. Tambah catatan pesanan jika dapur perlu tahu permintaan khusus.
7. Tekan **Tambah pesanan** atau **Perbarui pesanan**.

Pada Bayar Nanti, pesanan masuk dapur. Pada Bayar Langsung, pesanan menunggu sampai tagihan ditutup, lalu dialog **Pembayaran** terbuka jika peran Anda boleh menagih.

Anda bisa membuka beberapa tab dengan **Tambah pesanan baru**.

### 6.4 Meja

Dari **Meja**:

- Meja **Kosong**: ketuk untuk mulai pesanan.
- Meja **Terisi**: **Lihat** untuk membuka pesanan, atau **Cetak** untuk mencetak tagihan.
- **Aksi meja**: **Gabungkan meja**, **Pisahkan meja**, **Pindahkan meja**, **Pindahkan pramusaji**, **Reservasi meja**.

Aturan meja:

- Dua meja terisi tidak bisa digabung.
- Meja gabungan harus dipisah dulu sebelum dipindah.
- Meja hanya bisa dipindah ke meja kosong di cabang yang sama.
- Meja yang direservasi pada jam itu tidak bisa dipilih untuk tamu lain.

### 6.5 Cetak tagihan dan bayar

Tagihan harus dicetak dulu. Jika belum, muncul **Cetak tagihan sebelum menerima pembayaran**.

1. Buka pesanan, tekan **Cetak**.
2. Setelah tagihan tercetak, tekan **Bayar**.
3. Jika diskon diaktifkan, isi persen lalu **Terapkan**.
4. Isi **Tunai**, **Kartu**, dan/atau **QRIS**. Satu tagihan boleh dipecah ke beberapa metode.
5. Periksa **Subtotal**, **Diskon**, **Service**, pajak, dan **Total**.
6. Untuk tunai, kembalian hanya dihitung dari uang tunai.
7. Untuk QRIS statis, centang bahwa pembayaran sudah diterima di rekening resto. Isi referensi jika ada.
8. Tekan tombol bayar. Setelah berhasil, cetak struk jika perlu.

Aturan bayar:

- Jumlah QRIS atau kartu harus sama dengan sisa tagihan. Kelebihan hanya berlaku untuk tunai.
- Jika bayar kurang, tombol bayar tidak bisa diselesaikan.
- Pramusaji dan tamu tidak menutup tagihan.

Jika Midtrans nanti diaktifkan, kasir dapat menampilkan QRIS dinamis dan menunggu pembayaran lunas sebelum tagihan ditutup.

### 6.6 Gabung dan pisah tagihan

Di **Pesanan**, buka **Aksi pesanan**.

**Gabungkan tagihan** dipakai jika beberapa tagihan draf dibayar bersama. Setelah digabung, pembayaran memakai total gabungan.

**Pisahkan tagihan** dipakai jika tamu membayar terpisah. Pilih hidangan yang dipindah. Minimal satu hidangan harus tetap di tagihan asal.

Status pesanan yang sering terlihat: **Draf**, **Belum ditagih**, **Baru dibayar**, **Lunas**.

### 6.7 Tutup shift

1. Buka menu pengguna, pilih **Tutup shift**.
2. Periksa total sesi.
3. Isi jumlah **Penutupan** untuk setiap metode bayar. Jangan biarkan kolom kosong.
4. Bandingkan **Diharapkan** dan **Selisih**.
5. Tekan **Tutup kasir**, lalu **Ya, tutup kasir**.
6. Selesaikan **Daftar periksa penutupan**, atau **Lewati dulu** jika memang belum bisa diselesaikan.

Sebelum menutup kasir:

- Selesaikan atau hapus tagihan draf.
- Pada mode banyak kasir, kasir pendamping menutup sesinya lebih dulu.

### 6.8 Pengaturan cetak kasir

Buka **Pengaturan**.

- Pilih **Ukuran kertas** 58 mm atau 80 mm.
- Pilih ukuran huruf.
- Di aplikasi Android Savor, pilih printer Bluetooth yang sudah dipasangkan, lalu **Uji cetak**.
- Di browser komputer, cetak memakai QZ Tray, printer jaringan, atau jendela cetak halaman.

Jika jendela cetak diblokir, izinkan popup untuk situs Savor.

## 7. Pramusaji

### 7.1 Masuk layar lantai

1. Kasir harus sudah membuka sesi.
2. Dari `/kerja`, buka **Pramusaji**.
3. Pilih meja.

Kartu meja menampilkan **Kosong**, **Meja saya**, nama pramusaji lain, **Sudah ditagih**, atau tanda perhatian. Meja gabungan menampilkan meja pasangannya.

### 7.2 Ambil dan kirim pesanan

1. Buka meja.
2. Tambah hidangan dari **Daftar menu**.
3. Periksa **Baru / diubah**.
4. Tekan **Kirim pesanan**.
5. Jika berhasil, muncul **Pesanan dikirim ke dapur.** Pada Bayar Langsung, pesanan menunggu pembayaran di kasir.

Setelah tagihan dicetak, meja bertanda **Sudah ditagih**. Pramusaji tidak mengubah pesanan itu lagi. Pembayaran dilakukan di kasir.

### 7.3 Aksi meja pramusaji

Dari menu aksi, jika peran mengizinkan:

- **Cetak ulang pesanan dapur**
- **Pindahkan meja**
- **Pindahkan pramusaji**
- **Cetak tagihan**

Pramusaji hanya mengubah meja miliknya, kecuali diberi izin transfer. Jika meja milik orang lain, muncul pesan bahwa meja itu ditugaskan ke pramusaji lain, atau layar hanya bisa dilihat.

### 7.4 Yang dikerjakan pramusaji

Boleh:

- Melihat dan mengubah pesanan meja sendiri
- Menambah hidangan dan mengirim ke dapur
- Mencetak tagihan atau tiket dapur sesuai pengaturan

Tidak boleh:

- Membuka atau menutup sesi kasir
- Menerima pembayaran, diskon, atau QRIS
- Membatalkan tagihan
- Mengubah tagihan yang sudah dicetak

Pengaturan printer pramusaji ada di layar printer pada modul pesanan lantai.

## 8. Dapur

### 8.1 Buka layar dapur

1. Dari `/kerja`, buka **Dapur**.
2. Pilih unit dapur.
3. Ketuk di mana saja jika muncul permintaan mengaktifkan suara notifikasi.

Papan menampilkan tiket yang masih dikerjakan. Tiket yang sudah disajikan hilang dari papan.

Warna kartu:

- Putih: makan di tempat
- Krem: bawa pulang
- Kuning: pesanan diubah
- Merah muda: dibatalkan atau sebagian dibatalkan

Jika ada tiket mencurigakan, kartu dapat menulis **CEK DENGAN PRAMUSAJI**.

### 8.2 Kerjakan tiket

Status hidangan di dapur: **Diterima**, **Siap**, **Disajikan**, **Dibatalkan**.

1. Baca meja, jenis pesanan, dan daftar hidangan.
2. Ketuk hidangan untuk mencoret di perangkat itu. Coretan ini hanya penanda lokal.
3. Jika hidangan sudah selesai dimasak, tekan **Siap**.
4. Jika hidangan sudah keluar ke tamu atau siap diambil pramusaji, tekan **Sajikan**.
5. Untuk seluruh tiket, ketuk kartu lalu **Sajikan**.

Tidak ada tombol mulai masak. Alurnya **Diterima**, lalu **Siap**, lalu **Sajikan**.

Tiket batal dikonfirmasi dengan **Konfirmasi**. Konfirmasi batal hanya berhasil jika akun yang masuk punya peran manajer.

Jam di kartu adalah lama tiket menunggu. Warna merah berarti pesanan sudah melewati batas waktu peringatan.

Jika papan kosong, muncul **Tidak ada pesanan aktif** untuk unit itu.

## 9. Tamu di meja

Alur ini berlaku setelah manajer mengaktifkan pesan dari meja dan QR sudah dicetak.

1. Tamu memindai QR di meja, atau membuka `/order` lalu menempel tautan QR.
2. Layar menampilkan **Pesan dari meja** dan nama meja.
3. Tamu memilih menu, membuka keranjang, lalu **Kirim pesanan**.
4. Pesanan tamu menampilkan status **Diterima**, **Selesai Dimasak**, **Tersaji**, atau **Dibatalkan**.
5. Jika ingin membayar, tamu menekan **Minta tagihan**.
6. Staf membawa tagihan. Tamu membayar di kasir.

Tamu tidak menutup tagihan sendiri. Jika tautan dibuka tanpa kode meja, aplikasi meminta tamu memindai ulang QR.

**Mulai ulang** mengosongkan keranjang tamu.

Saat panduan ini ditulis, pesan dari meja belum aktif. Sampai QR diaktifkan dan dicetak, pesanan tetap diambil kasir atau pramusaji.

Permintaan tagihan tamu belum punya daftar khusus di layar kasir. Staf tetap perlu memastikan meja yang minta tagihan dilayani.

## 10. Manajer

Hanya akun dengan peran manajer restoran yang masuk `/ury`. Jika tidak, muncul **Bagian ini hanya untuk manajer restoran.**

Di kepala halaman, pilih cabang aktif sebelum membuka QR atau stok.

Menu samping:

- **Ringkasan**
- **Laporan**
- **Menu**
- **Meja**
- **Ruang**
- **Cabang**
- **QR meja**
- **Stok bahan**
- **Pengaturan kasir**
- **Pengguna**
- **Pesan antar**
- **Pengaturan laba rugi**
- **Unit dapur**

### 10.1 Ringkasan

**Ringkasan** menampilkan penjualan hari ini, jumlah pesanan, keterisian meja, rata-rata nilai pesanan, dan pesanan dapur yang masih tertunda. Dari sini manajer juga bisa membuka kasir atau dapur.

### 10.2 Menu

1. Buka **Menu**.
2. Tambah kategori jika perlu.
3. Tekan **Tambah hidangan** atau **Tambah menu**.
4. Isi nama, harga, kategori, dan gambar jika ada.
5. Untuk banyak hidangan, pakai unggah CSV.

Hidangan yang tidak aktif tidak muncul untuk dijual.

### 10.3 Ruang dan meja

1. Buat **Ruang** lebih dulu, misalnya ruang utama.
2. Buka **Meja**, tekan **Tambah meja**.
3. Isi nama meja, ruang, jumlah kursi, dan bentuk.
4. Pakai **Ubah denah** jika posisi meja perlu digeser.

Status meja yang terlihat manajer: **Tersedia**, **Terisi**, **Dipesan**, **Dibersihkan**.

### 10.4 Cabang, pajak, dan NPWP

Buka **Cabang**.

Yang diatur di sini:

- Nama, alamat, awalan nomor tagihan
- **NPWP**
- **Templat pajak bawaan**
- **Service charge (%)** dan akunnya
- **PBJT (%)** dan akunnya
- Menu aktif

Urutan hitung tagihan setelah tarif diisi: diskon, lalu service, lalu PBJT dari dasar setelah diskon ditambah service.

Selama service dan PBJT masih 0, kasir tetap memakai templat pajak bawaan. Jangan mengubah tarif di tengah shift tanpa keputusan resto, karena tagihan berikutnya langsung mengikuti angka baru.

NPWP di struk diambil dari data perusahaan. Mengisi NPWP hanya di catatan cabang belum cukup jika data perusahaan masih kosong.

### 10.5 QR meja

1. Buka **QR meja**.
2. Pilih cabang.
3. Jika belum aktif, tekan **Aktifkan pesan dari meja**.
4. Cetak QR tiap meja, atau salin tautannya.
5. Tempel QR di meja yang sesuai.

Tamu memindai kode itu. Jangan memakai kata sandi tetap untuk pesan dari meja.

QR **Ambil sendiri** hanya muncul jika pengambilan sendiri diaktifkan.

### 10.6 Stok bahan

Buka **Stok bahan**.

- **Habis**: jumlah 0 atau kurang
- **Sedikit**: 1 sampai 10
- **Cukup**: lebih dari 10

Jika daftar kosong, belum ada bahan stok, atau lokasi stok belum diatur di pengaturan kasir.

Untuk menambah stok:

1. Isi **Pembelian langsung**.
2. Pilih pemasok, atau buat pemasok baru.
3. Tambah bahan dan jumlah.
4. Tekan **Terima pembelian**.

Pembayaran kas tidak dicatat di layar ini.

Menu yang dilacak stok akan tampil **Habis** di kasir jika bahannya tidak cukup.

### 10.7 Pengguna

1. Buka **Pengguna**.
2. Tekan **Tambah pengguna**.
3. Isi nama, email atau nama pengguna, dan peran: **Kasir**, **Pramusaji**, **Manajer**, atau **Dapur**.
4. Pastikan pengguna terhubung ke cabang.

Berikan kata sandi awal secara langsung kepada staf. Jangan menaruh kata sandi di grup chat umum.

### 10.8 Pengaturan kasir

Buka **Pengaturan kasir**.

Yang sering diubah manajer:

- Mode tagihan **Bayar Nanti** atau **Bayar Langsung**
- Metode bayar **Tunai**, **Kartu**, **QRIS**
- Lokasi stok
- Diskon
- Cetak ulang pesanan dapur
- Banyak kasir
- Wajib tutup kasir harian
- Ukuran kertas cetak

Ubah pengaturan ini di luar jam ramai, lalu minta kasir memuat ulang layar.

### 10.9 Pesan antar

Buka **Pesan antar**. Tambah platform seperti GoFood atau GrabFood, lalu hubungkan daftar harga dan metode pembayarannya. Kasir memilih **Pesan antar** saat membuat pesanan dari platform itu.

### 10.10 Unit dapur

Buka **Unit dapur**. Buat unit sesuai stasiun masak, lalu hubungkan kelompok item. Layar dapur hanya menampilkan tiket unit yang dipilih.

### 10.11 Laporan

Buka **Laporan**. Pilih rentang tanggal dan cabang.

Ringkasan penjualan:

- Penjualan hari ini
- Penjualan harian
- Tagihan harian
- Penjualan bulanan
- Penjualan per jam
- Penjualan per jenis layanan
- Tagihan dibatalkan
- Rata-rata nilai tagihan

Pelanggan dan menu:

- Penjualan per menu
- Riwayat pembelian per bahan
- Data pelanggan
- Detail pelanggan harian
- Pelanggan berulang

Karyawan dan operasional:

- Penjualan karyawan
- Penjualan menu per karyawan
- Pesanan produksi selesai

Keuangan:

- Laba rugi harian

Jika laporan kosong, belum ada data pada rentang itu.

**Laba rugi harian** baru terisi setelah dokumen laba rugi hari itu dibuat dan dikirim. Atur jam operasional dan biaya di **Pengaturan laba rugi**. Jika harga beli bahan belum diisi, harga pokok bisa terlihat terlalu rendah.

### 10.12 Setup awal

Wizard setup hanya muncul jika perusahaan atau cabang belum ada. Resto yang sudah berjalan mengatur operasional dari menu manajer, bukan dari wizard.

## 11. Cetak

Urutan cetak kasir:

1. Aplikasi Android Savor memakai printer Bluetooth.
2. Jika tidak, sistem mencoba QZ Tray jika diaktifkan di profil.
3. Jika tidak, sistem mencoba printer jaringan.
4. Jika tidak, browser membuka halaman struk untuk dicetak.

Struk memuat nama resto, meja, kasir, hidangan, diskon, service jika ada, pajak, total, metode bayar, dan kembalian tunai jika ada.

Kertas 58 mm adalah ukuran bawaan. Ganti ke 80 mm di pengaturan cetak jika printer memakai kertas lebar.

## 12. Reservasi

Menu **Reservasi** muncul di kasir hanya jika cabang mengaktifkannya.

Kasir atau peran yang diizinkan dapat membuat reservasi meja, melihat jamnya, menyelesaikan tamu datang, atau membatalkan. Meja yang sedang direservasi tidak dipilih untuk tamu lain pada jam itu.

## 13. Masalah yang sering terjadi

| Yang terlihat | Yang dilakukan |
|---|---|
| Tidak bisa masuk | Periksa nama pengguna dan kata sandi. Minta manajer mengatur ulang jika perlu. |
| Kartu Manajer terbuka, lalu akses ditolak | Akun belum punya peran manajer restoran. |
| Pramusaji melihat sesi kasir belum dibuka | Kasir membuka sesi lebih dulu. |
| Dapur tidak melihat tiket | Pastikan pesanan sudah dikirim, unit dapur benar, dan akun terdaftar di cabang. |
| Tidak bisa bayar | Cetak tagihan dulu. Samakan jumlah bayar dengan sisa tagihan. |
| QRIS tidak menutup tagihan | Untuk QRIS statis, pastikan uang sudah masuk, lalu centang konfirmasi. |
| Struk tidak keluar | Periksa printer, izin popup, atau pilihan Bluetooth di aplikasi Android. |
| Tamu tidak bisa pesan dari QR | Manajer mengaktifkan pesan dari meja dan mencetak QR yang benar. |
| Menu bertanda Habis | Cek stok bahan, atau jual menu yang tidak dilacak stok. |
| Tutup kasir ditolak | Isi semua metode bayar, selesaikan tagihan draf, dan tutup kasir pendamping lebih dulu. |
| Layar terasa data lama | Muat ulang. Di menu pengguna ada **Hapus cache**. |

## 14. Istilah di layar

| Istilah | Artinya |
|---|---|
| Sesi kasir | Shift kasir yang sedang dibuka |
| Bayar Nanti | Pesanan masuk dapur dulu, bayar kemudian |
| Bayar Langsung | Dapur menunggu sampai kasir menerima bayar |
| Draf | Pesanan tersimpan, tagihan belum dicetak |
| Belum ditagih | Tagihan sudah dicetak, belum lunas |
| Tiket dapur | Pesanan yang dikerjakan dapur |
| Siap | Hidangan selesai dimasak |
| Disajikan | Hidangan sudah keluar dari dapur |
| QRIS | Pembayaran pindai kode QR |
| PBJT | Pajak restoran daerah, jika tarifnya sudah diisi |
| PPN | Pajak yang tampil selama tagihan masih memakai templat pajak bawaan |
| NPWP | Nomor pajak resto, tercetak di struk jika sudah diisi |

## 15. Yang tidak dilakukan dari panduan ini

Panduan ini tidak mengganti keputusan resto soal tarif pajak, NPWP, QR meja, stok, atau QRIS dinamis. Manajer mengubahnya di layar masing-masing setelah keputusannya jelas.

Jangan membagikan kata sandi staf, kunci pembayaran, atau kode rahasia QR. Tamu hanya perlu QR meja yang sudah dicetak.
