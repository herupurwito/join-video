# Penggabung Video

Aplikasi Windows sederhana untuk menggabungkan file video di satu folder.

## Cara pakai

1. Pastikan Python 3, FFmpeg, dan FFprobe terpasang. FFmpeg/FFprobe harus tersedia di `PATH` atau berada di `C:\ffmpeg\bin\`.
2. Klik dua kali **Jalankan Penggabung Video.bat**.
3. Pilih folder berisi video bernomor, misalnya `1.mp4`, `2.mp4`, `10.mp4`.
4. Klik **Gabungkan video**. Hasilnya disimpan sebagai `hasil_gabungan.mp4` di folder yang sama.

Video akan diurutkan secara numerik dan dikodekan ulang ke H.264/AAC agar hasil MP4 lebih kompatibel. Opsi **Periksa kondisi setiap file sebelum menggabungkan** aktif secara default dan memeriksa file satu per satu; jika gagal, aplikasi menampilkan nomor urut dan nama file, lalu menjeda proses. Ganti file itu dengan file yang benar dengan nama yang sama, kemudian pilih **Ya** untuk memeriksa ulang dan melanjutkan; pilih **Tidak** untuk membatalkan. Hapus centang opsi tersebut untuk melewati pemeriksaan awal. Aplikasi tetap membaca durasi video untuk menghitung progress, sehingga kesalahan file mungkin baru terlihat saat proses penggabungan. Klik **Batalkan** untuk menghentikan penggabungan; file sementara akan dibersihkan. Berkas sumber tidak diubah. Jika hasil dengan nama yang sama sudah ada, aplikasi akan meminta konfirmasi sebelum menimpanya.
