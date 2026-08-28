# 📅 Sistem Booking Ruang Rapat

Aplikasi web untuk mengelola pemesanan ruang rapat di lingkungan instansi,
dengan alur persetujuan berjenjang dan **Nota Dinas (ND) sebagai syarat wajib**
setiap pengajuan.

Dibangun menggunakan **Flask** dan **SQLAlchemy**, dengan basis data SQLite.

---

## ✨ Fitur

| Fitur | Keterangan |
|---|---|
| Autentikasi & peran | Empat peran: `master`, `admin`, `kasubag`, `user` |
| Pengajuan booking | Formulir pemesanan dengan unggah berkas Nota Dinas |
| Deteksi bentrok jadwal | Pengajuan ditolak bila beririsan dengan booking lain pada ruang dan waktu yang sama |
| Alur persetujuan | Status `pending` → `approved`, disetujui oleh Kasubag |
| Pembatalan | Pemesan dapat membatalkan booking miliknya (`cancelled`) |
| Cetak PDF | Bukti pemesanan dihasilkan otomatis via ReportLab, memuat lampiran ND |
| Manajemen pengguna | Master/Admin dapat menambah dan menghapus akun |
| CLI administratif | `manage.py` untuk membuat akun Master dan Kasubag dari terminal |

Berkas ND yang diterima: `jpg`, `jpeg`, `png`, `webp`, `pdf`.

---

## 🗂️ Dokumentasi Perancangan

Diagram perancangan sistem tersedia pada folder [`USECASES/`](USECASES):

- **Use Case Diagram** — cakupan fungsi tiap peran
- **ERD** — relasi antar entitas basis data
- **Class Diagram** — struktur model aplikasi
- **Sequence Diagram** — alur login, booking, persetujuan, pembatalan, dan cetak PDF

---

## 🏗️ Struktur Proyek

```
APLIKASI-BOOKING-RAPAT/
├── app.py                 # Aplikasi utama: model, route, logika booking
├── manage.py              # CLI: pembuatan akun master & kasubag
├── requirements.txt
├── .env.example
├── templates/             # Halaman Jinja2
│   ├── base.html
│   ├── login.html
│   ├── index.html         # Dasbor & formulir pemesanan
│   ├── approve.html       # Halaman persetujuan Kasubag
│   ├── users.html
│   ├── add_user.html
│   └── register.html
├── static/                # CSS, JavaScript, logo
├── uploads/               # Berkas ND terunggah (tidak disertakan di repo)
└── USECASES/              # Diagram perancangan sistem
```

---

## 🚀 Menjalankan Aplikasi

**1. Klon dan masuk ke direktori**

```bash
git clone https://github.com/NaufhalMD/APLIKASI-BOOKING-RAPAT.git && cd APLIKASI-BOOKING-RAPAT
```

**2. Buat virtual environment**

```bash
python -m venv .venv && .venv\Scripts\activate
```

Pada Linux/macOS gunakan `source .venv/bin/activate`.

**3. Pasang dependensi**

```bash
pip install -r requirements.txt
```

**4. Siapkan konfigurasi**

```bash
copy .env.example .env
```

Buka `.env`, lalu isi `SECRET_KEY` dengan string acak.

**5. Jalankan**

```bash
python app.py
```

Aplikasi berjalan pada `http://127.0.0.1:5000`.

---

## 👤 Akun Awal

Saat pertama dijalankan, aplikasi membuat akun Master secara otomatis:

```
Email    : master@local
Password : Master123!
```

> ⚠️ Kredensial ini hanya untuk keperluan pengembangan. **Segera ganti** sebelum
> aplikasi digunakan secara nyata.

Akun tambahan dapat dibuat melalui CLI:

```bash
python manage.py create-kasubag
```

Perintah lain: `python manage.py --help`

---

## 🔄 Alur Pemesanan

```
Pengguna mengisi formulir + unggah Nota Dinas
                 │
                 ▼
      Sistem memeriksa bentrok jadwal
                 │
        ┌────────┴────────┐
     bentrok           tersedia
        │                 │
     ditolak         status: pending
                          │
                          ▼
              Kasubag meninjau pengajuan
                          │
                 ┌────────┴────────┐
              disetujui        dibatalkan
            status: approved  status: cancelled
                    │
                    ▼
           Bukti pemesanan (PDF)
```

---

## 🛠️ Teknologi

`Flask 3.0` · `Flask-Login` · `Flask-SQLAlchemy` · `SQLAlchemy 2.0` · `Werkzeug` · `ReportLab`

Kata sandi disimpan dalam bentuk *hash* menggunakan `scrypt` melalui
`werkzeug.security`, tidak pernah dalam bentuk teks biasa.

---

## 👤 Pengembang

**Naufhal Muhammad Dryant** — Universitas Faletehan

---

<sub>Dokumentasi repositori (README, konfigurasi) disusun dengan bantuan Claude.
Kode aplikasi dan perancangan sistem dikerjakan oleh penulis.</sub>
