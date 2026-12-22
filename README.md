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
