# Kantor Virtual TEMUIN.ID

Versi publik lihat-saja. Pengunjung hanya bisa melihat aktivitas kantor;
tidak ada perintah dan tidak ada yang bisa diubah dari halaman ini.

Status divisi diambil dari `status.json` (data tersaring: nama divisi,
status, aktivitas umum, jumlah tim) dan diperbarui berkala mendekati
realtime. Data internal tidak diterbitkan di repo ini.

## Uji karakter 3D skeletal

Satu karakter (Gita) memakai model glTF skeletal orisinal
`models/karyawan-gita.gltf` (animasi idle, walking, sitting, typing)
yang mengikuti state aktivitas kantor yang sudah ada. Karakter
prosedural lama tidak dihapus: ia menjadi fallback bila model gagal
dimuat, dan uji ini bisa dimatikan dengan membuka halaman memakai
parameter `?glb=off`. Varian pria `models/karyawan-pria.gltf` sudah
disiapkan dari rig yang sama tetapi belum diterapkan ke karyawan lain.
Generator asetnya ada di `models/generate_karakter.py`.

Penyempurnaan karakter uji Gita (21 Des 2026): outfit ungu kontras
kursi/sofa, wajah lebih terbaca, kepala mengetik tegak, sofa
ergonomis dan posisi duduk disesuaikan, pencahayaan lebih merata,
crossfade animasi lebih halus, draw call keyboard dan shadow pass
dikurangi. Karakter lain belum diganti, menunggu persetujuan akhir.

Perbaikan teknis karakter uji (21 Des 2026): aktivitas cek HP kini
mengikuti spot-nya (berdiri = pose berdiri, duduk = pose duduk, tidak
ada lagi duduk melayang) dan posisi pinggul saat mengetik dikoreksi
tepat di permukaan dudukan kursi. Generator juga menyiapkan fondasi
variasi gaya rambut karyawan lewat `hair_style` di config
(`HAIR_STYLES_FEMALE`/`HAIR_STYLES_MALE` di `models/generate_karakter.py`):
13 gaya perempuan dan 12 gaya laki-laki, satu rig/material yang sama.
Konsep ini belum diterapkan ke seluruh karyawan, menunggu persetujuan
akhir.

Penyempurnaan menyeluruh (21 Des 2026 malam): status publik kini
diambil dari endpoint terfilter Supabase `kantor_status_publik`
(baca-saja untuk anon, RLS; field persis status.json) dengan poll
45 detik, `status.json` repo tetap fallback. Delapan kepala divisi
memakai karakter glTF skeletal identitas berbeda (gaya rambut,
warna, kacamata per divisi), fallback `?glb=off` tetap. Awan tepi
dikecilkan/dijauhkan. Model pria generik live tidak diganti.

Struktur final (harmonisasi jabatan ACC Datuk 22 Des 2026 12.42 WIB):
kantor 9 tampil total 45 tim. Maya ASPRI 2 tim; Umar CEO seutuhnya
kepala seluruh divisi, 0 tim langsung; Dian kepala Divisi E-book
18 tim (16 tim e-book: Riset & Strategi 6, Produksi 5,
Penjualan & Analisa 5, ditambah 2 tim video Dian); Tegar
(Flip the Tag) 10 tim; Ines (Temuin Insight) 5 tim; Novel 3 tim;
Pandir 0 tim; Gita (Divisi GitHub) 5 tim: Repo & Deploy,
Sinkron Space–GitHub, Karakter & Rambut 3D, QC Visual & Regresi,
Ruang & Lingkungan 3D; Rizki (Divisi Operasional & Keuangan) 2 tim:
Pantau Uang & Claim, Laporan & Tenggat. Kepala divisi Flip the Tag
bernama Tegar di kantor/chat (keputusan Datuk 22 Des 2026 01.11 WIB);
channel/brand tetap Flip the Tag.

Tambahan struktur (Datuk 22 Des 2026 13.15 WIB): seluruh kepala
divisi berada di bawah pantauan Umar sebagai CEO. Maya menerima
laporan gabungan dari Umar, tanpa perlu mengecek satu per satu
divisi; Maya tetap boleh mengecek/audit langsung ke divisi bila
butuh.

Finalisasi visual (ACC Datuk 22 Des 2026 02.03 WIB): 9 kepala divisi
anatomi smooth + outfit kasual + rambut identitas (Dian hijab klasik
masker kacamata, Tegar messy fringe, Rizki short textured), ruang
TEMUIN.ID Industrial Creative Studio (beton ekspos, bata aksen, kayu
natural, besi hitam matte, kaca bingkai hitam, lampu warm, Content
Studio), Bara & Embun Persia berperilaku loaf/grooming/meregang/
mengamati/tidur meringkuk/berjalan. Three.js r128, pathfinding,
aktivitas, 4 animasi, reservasi, zona larangan, endpoint + fallback
status.json, fallback ?glb=off dipertahankan. Android fisik belum
diuji Datuk.

## Monitor Ines — logo platform clipper (perintah Datuk 22 Des 2026 13.00 WIB)

Meja Ines dua monitor seperti Pandir: kanan horizontal animasi edit
video, kiri vertikal logo PNG resmi platform clipper yang sudah
terhubung/terdaftar tampil bergantian (fade halus, ±3 detik per logo,
logo utuh tidak kepotong, latar kontras per logo). Meja tidak dipakai:
kedua monitor layar hitam logo Temuin Insight resmi, sama seperti
monitor lain. Platform awal: Lynk.id, CliperClip, Konten.com,
Ternak Klip, Wefluence (Wefluence pendaftaran diterima, menunggu
persetujuan per cek 22 Des 01.13 WIB).

Sumber logo (aset resmi, tidak digambar ulang): Konten.com dari
`konten.com/images/logo.webp` (dikonversi format ke PNG), Ternak Klip
dari `ternakklip.com/brand/logo-black.png`, Wefluence dari
`wefluence.id/aset/wefluence-tanda-hitam-512.png`, Lynk.id logo resmi
yang terdaftar di aplikasi Google OAuth lynk.id (situs lynk.id menolak
unduhan bot 403), CliperClip favicon resmi cliperclip.com 256px lewat
layanan favicon Google (unduhan langsung ke cliperclip.com ditutup
server). File PNG disimpan di `assets/clipper/` dan ditanam base64 di
`index.html` karena push GitHub connector hanya menerima teks UTF-8.

### Auto-tambah platform baru (wajib, tanpa menunggu perintah Datuk)

Rotasi membaca satu array data-driven `CLIPPER_PLATFORMS` di
`index.html` (publik) dan daftar setara di Space pribadi
`kantor-virtual-temuin-id`. Setiap Ines mendaftar/terhubung ke
platform clipper baru, divisi GitHub Gita WAJIB langsung:

1. Ambil logo PNG resmi dari situs resmi platform baru (logo header/
   favicon resolusi layak; dilarang menggambar/meniru logo sendiri,
   dilarang logo dari situs agregator tak jelas).
2. Simpan file di `assets/clipper/logo-<platform>.png` (publik) dan
   aset Space, tambah 1 entri `{name, bg, dark, src}` ke
   `CLIPPER_PLATFORMS` + daftar Space — tanpa mengubah logika animasi.
3. Push repo `kantor-datuk/temuin.id`, verifikasi live
   https://kantor-datuk.github.io/temuin.id/ dan Space pribadi sama,
   QC visual ukuran HP (logo baru tampil utuh dalam rotasi).

## Divisi Strategi Marketing — Sinta (ACC Datuk 22 Des 2026 16.01 WIB)

Kantor kini 10 tampil total 50 tim: Maya 2, Umar 0, Dian 18, Tegar 10,
Ines 5, Novel 3, Pandir 0, Gita 5, Rizki 2, Sinta 5. Sinta kepala
Divisi Strategi Marketing (5 tim: Riset Pasar & Kompetitor; Funnel &
Penawaran; Konten Promosi; Iklan & Distribusi; Analisa & Optimasi) di
bawah Umar CEO. Karakter GLB identitas sendiri: sleek bob layer cokelat
gelap belah samping, tanpa rona pipi, outfit kasual rapi biru royal
(`models/karyawan-sinta.gltf`, generator `sleek_bob` + `blush: False`).
Meja sendiri di dinding kanan bawah dapur; monitor saat kerja animasi
funnel marketing + grafik penjualan, saat santai/kosong layar hitam logo
Temuin Insight sama seperti monitor lain. Header, pil, kartu, layar
presentasi, dan papan tugas menyebut 10 divisi/50 tim; endpoint status
dan `status.json` memuat baris Sinta 5 tim (total 50). Strip pengumuman,
info, fullscreen, pencatat pengunjung, sinkron status, dan monitor
Gita/Pandir/Ines tidak diubah.

Susun kantor baru (ACC Datuk 22 Des 2026 16.31 WIB): ruangan
diperlebar ±15% (25,3×17,25), 10 divisi total 50 tim termasuk
Sinta Strategi Marketing 5 tim. Klaster kiri produksi konten
(Ines–Pandir–Tegar), klaster kanan jualan (Dian–Sinta–Rizki),
eksekutif Maya–Umar belakang kiri, Novel pojok tenang, Gita
dinding kanan belakang. Meja rapat oval tengah dengan 6 kursi
berfungsi sebagai spot duduk rapat/diskusi karakter santai
(sandaran sisi luar, menghadap meja). Foto Datuk di dinding
belakang samping jendela depan Maya (tidak tertutup rak buku),
jam dinding fungsional WIB di dinding kiri depan Pandir.
Slot cadangan divisi 11–12 ditandai outline lantai pojok depan.
Manifest PWA 10 divisi 50 tim; tidak ada service worker, index
memakai meta no-cache (cache GitHub Pages maks ±10 menit,
tutup-buka aplikasi untuk update).

## Divisi Meta Ads — Adis (ACC Datuk 22 Des 2026 23.19 WIB)

Kantor kini 11 tampil total 54 tim. Adis kepala Divisi Meta Ads
(4 tim: Riset & Strategi Iklan; Media Buying & Campaign; Creative Ads
& Koordinasi Produksi; Analitik & Optimasi) di bawah Umar CEO.
Karakter perempuan ponytail hitam, outfit kasual fuchsia #C026D3,
tanpa rona pipi (`models/karyawan-adis.gltf`, generator `ponytail` +
`blush: False`). Meja di slot cadangan 11 pojok depan kiri tanpa
teks/garis penanda lantai (pot tanaman digeser), monitor saat kerja
animasi dashboard iklan, santai/kosong layar hitam logo Temuin
Insight. Header/pil/kartu 11 divisi 54 tim; endpoint status +
`status.json` memuat baris Adis kerja 4 tim. Tanpa ACC Datuk dilarang
pengeluaran, top-up saldo iklan, launch kampanye berbayar, ubah
harga/penawaran. Space pribadi disamakan (model GLB, meja, monitor
ads, seed Adis).
