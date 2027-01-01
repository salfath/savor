# Instalasi Savor

Savor dipasang sebagai app Frappe `ury` di bench Frappe 15 yang sudah memiliki ERPNext.

## Syarat

- Frappe Framework versi 15
- ERPNext versi 15
- Node.js 18.20 atau lebih baru
- Yarn

Frappe HR hanya diperlukan jika laporan karyawan memakainya.

## Ambil app

```sh
bench get-app --branch version-15 erpnext https://github.com/frappe/erpnext.git
bench get-app ury https://github.com/salfath/savor.git
```

## Pasang ke situs

```sh
bench new-site sitename
bench --site sitename install-app erpnext
bench --site sitename install-app ury
bench --site sitename migrate
```

Jangan membangun ulang aset di server produksi saat merilis. Bangun artefak sekali di lingkungan rilis, lalu promosikan artefak yang sama.

Remote kanonik repo ini adalah `https://github.com/salfath/savor`. Jangan memakai remote URY upstream untuk rilis Savor.
