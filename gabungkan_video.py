import json
import re
import shutil
import subprocess
import tempfile
import threading
from pathlib import Path
from tkinter import BooleanVar, Tk, filedialog, messagebox, ttk
from tkinter.scrolledtext import ScrolledText


VIDEO_EXTENSIONS = {
    ".avi",
    ".flv",
    ".m2ts",
    ".m4v",
    ".mkv",
    ".mov",
    ".mp4",
    ".mts",
    ".ts",
    ".webm",
    ".wmv",
}
OUTPUT_NAME = "hasil_gabungan.mp4"
TEMP_OUTPUT_PREFIX = ".hasil-gabungan-"


class MergeCancelled(Exception):
    pass


def natural_sort_key(path):
    parts = re.split(r"(\d+)", path.name.casefold())
    return tuple(
        (0, int(part)) if part.isdigit() else (1, part)
        for part in parts
    ) + ((1, path.name.casefold()), (1, path.name))


def find_ffmpeg():
    executable = shutil.which("ffmpeg")
    if executable:
        return executable

    common_path = Path(r"C:\ffmpeg\bin\ffmpeg.exe")
    if common_path.is_file():
        return str(common_path)
    return None


def find_ffprobe(ffmpeg):
    executable = shutil.which("ffprobe")
    if executable:
        return executable

    sibling = Path(ffmpeg).with_name("ffprobe.exe")
    if sibling.is_file():
        return str(sibling)
    return None


def concat_file_line(path):
    escaped_path = path.resolve().as_posix().replace("'", r"'\''")
    return "file '{}'\n".format(escaped_path)


class VideoMerger:
    def __init__(self, root):
        self.root = root
        self.root.title("Penggabung Video")
        self.root.geometry("560x440")
        self.root.minsize(480, 380)
        self.folder = None
        self.cancel_event = threading.Event()
        self.active_process = None

        container = ttk.Frame(root, padding=16)
        container.pack(fill="both", expand=True)

        ttk.Label(
            container,
            text="Gabungkan video berdasarkan urutan nama file",
            font=("", 12, "bold"),
        ).pack(anchor="w")
        ttk.Label(
            container,
            text="Contoh urutan: 1.mp4, 2.mp4, 10.mp4",
        ).pack(anchor="w", pady=(4, 12))

        folder_row = ttk.Frame(container)
        folder_row.pack(fill="x")
        self.folder_label = ttk.Label(folder_row, text="Belum ada folder dipilih")
        self.folder_label.pack(side="left", fill="x", expand=True)
        ttk.Button(folder_row, text="Pilih folder...", command=self.choose_folder).pack(
            side="right"
        )

        self.check_files_var = BooleanVar(value=True)
        ttk.Checkbutton(
            container,
            text="Periksa kondisi setiap file sebelum menggabungkan",
            variable=self.check_files_var,
        ).pack(anchor="w", pady=(10, 0))

        button_row = ttk.Frame(container)
        button_row.pack(anchor="w", pady=12)
        self.merge_button = ttk.Button(
            button_row, text="Gabungkan video", command=self.start_merge, state="disabled"
        )
        self.merge_button.pack(side="left")
        self.cancel_button = ttk.Button(
            button_row, text="Batalkan", command=self.cancel_merge, state="disabled"
        )
        self.cancel_button.pack(side="left", padx=(8, 0))

        progress_row = ttk.Frame(container)
        progress_row.pack(fill="x", pady=(0, 10))
        self.progress = ttk.Progressbar(
            progress_row, orient="horizontal", mode="determinate", maximum=100
        )
        self.progress.pack(fill="x", expand=True)
        self.progress_label = ttk.Label(progress_row, text="Menunggu proses")
        self.progress_label.pack(anchor="e", pady=(4, 0))

        self.log = ScrolledText(container, height=9, state="disabled", wrap="word")
        self.log.pack(fill="both", expand=True)

        self.write_log("Pilih folder yang berisi file video.")

    def write_log(self, text):
        self.log.configure(state="normal")
        self.log.insert("end", text + "\n")
        self.log.see("end")
        self.log.configure(state="disabled")

    def choose_folder(self):
        selected = filedialog.askdirectory(title="Pilih folder video")
        if selected:
            self.folder = Path(selected)
            self.folder_label.configure(text=str(self.folder))
            self.merge_button.configure(state="normal")

    def start_merge(self):
        if self.folder is None:
            return

        stale_temps = [
            path
            for path in self.folder.iterdir()
            if path.is_file()
            and path.name.startswith(TEMP_OUTPUT_PREFIX)
            and path.suffix.casefold() == ".mp4"
        ]
        for stale_temp in stale_temps:
            try:
                stale_temp.unlink()
                self.write_log("Membersihkan file sementara lama: " + stale_temp.name)
            except OSError as error:
                self.write_log(
                    "Tidak dapat membersihkan file sementara {}: {}".format(
                        stale_temp.name, error
                    )
                )

        videos = sorted(
            (
                path
                for path in self.folder.iterdir()
                if path.is_file() and path.suffix.casefold() in VIDEO_EXTENSIONS
                and not path.name.startswith(TEMP_OUTPUT_PREFIX)
            ),
            key=natural_sort_key,
        )
        output = self.folder / OUTPUT_NAME
        videos = [path for path in videos if path.resolve() != output.resolve()]

        if len(videos) < 2:
            messagebox.showwarning(
                "Video tidak cukup",
                "Folder harus berisi minimal dua file video yang didukung.",
            )
            return

        ffmpeg = find_ffmpeg()
        if not ffmpeg:
            messagebox.showerror(
                "FFmpeg tidak ditemukan",
                "Pasang FFmpeg dan tambahkan ke PATH, lalu buka kembali aplikasi.",
            )
            return

        if output.exists() and not messagebox.askyesno(
            "Timpa hasil lama?",
            "{} sudah ada. Apakah ingin menggantinya?".format(output.name),
        ):
            return

        self.merge_button.configure(state="disabled")
        self.cancel_button.configure(state="normal")
        self.cancel_event.clear()
        self.progress.configure(value=0)
        self.progress_label.configure(text="Menyiapkan...")
        self.write_log("Urutan video:")
        for video in videos:
            self.write_log("  " + video.name)
        self.write_log("Menyiapkan proses... hasil: " + output.name)

        threading.Thread(
            target=self.merge_videos,
            args=(ffmpeg, videos, output, self.check_files_var.get()),
            daemon=True,
        ).start()

    def cancel_merge(self):
        if self.cancel_event.is_set():
            return

        self.cancel_event.set()
        self.cancel_button.configure(state="disabled")
        self.progress_label.configure(text="Membatalkan...")
        self.write_log("Pembatalan diminta...")
        if self.active_process is not None:
            try:
                self.active_process.terminate()
            except OSError as error:
                self.write_log("Tidak dapat menghentikan FFmpeg: " + str(error))

    def merge_videos(self, ffmpeg, videos, output, check_files=True):
        concat_path = None
        temp_output = None
        try:
            self.check_cancelled()
            ffprobe = find_ffprobe(ffmpeg)
            if not ffprobe:
                raise RuntimeError(
                    "FFprobe tidak ditemukan. Pastikan FFprobe terpasang bersama FFmpeg."
                )

            if check_files:
                self.write_log_from_worker(
                    "Memeriksa setiap file sebelum penggabungan..."
                )
                for index, video in enumerate(videos, start=1):
                    while True:
                        self.check_cancelled()
                        self.root.after(
                            0,
                            self.update_progress,
                            0,
                            "Memeriksa file {} dari {}: {}".format(
                                index, len(videos), video.name
                            ),
                        )
                        detail = self.validate_video(ffmpeg, video)
                        if detail is None:
                            self.root.after(
                                0,
                                self.write_log,
                                "Pemeriksaan file ke-{} lulus: {}".format(
                                    index, video.name
                                ),
                            )
                            break

                        self.root.after(
                            0,
                            self.write_log,
                            "File ke-{} ({}) gagal diperiksa: {}".format(
                                index, video.name, detail
                            ),
                        )
                        if not self.wait_for_replacement(index, video):
                            raise MergeCancelled()
            else:
                self.write_log_from_worker(
                    "Pemeriksaan kondisi file dilewati sesuai pilihan."
                )

            total_duration = 0.0
            for video in videos:
                self.check_cancelled()
                result = subprocess.run(
                    [
                        ffprobe,
                        "-v",
                        "error",
                        "-show_entries",
                        "format=duration",
                        "-of",
                        "json",
                        str(video),
                    ],
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    check=False,
                )
                self.check_cancelled()
                if result.returncode != 0:
                    detail = result.stderr.strip() or "Tidak dapat membaca durasi video."
                    raise RuntimeError("{}: {}".format(video.name, detail))

                metadata = json.loads(result.stdout)
                duration = float(metadata["format"]["duration"])
                if duration <= 0:
                    raise RuntimeError(
                        "Durasi video tidak valid: {}".format(video.name)
                    )
                total_duration += duration
                self.root.after(
                    0,
                    self.write_log,
                    "Durasi {}: {}".format(video.name, self.format_time(duration)),
                )

            self.check_cancelled()
            with tempfile.NamedTemporaryFile(
                mode="w", encoding="utf-8", suffix=".txt", delete=False
            ) as concat_file:
                concat_path = Path(concat_file.name)
                concat_file.writelines(concat_file_line(video) for video in videos)

            with tempfile.NamedTemporaryFile(
                suffix=".mp4", prefix=TEMP_OUTPUT_PREFIX, dir=self.folder, delete=False
            ) as output_file:
                temp_output = Path(output_file.name)

            command = [
                ffmpeg,
                "-hide_banner",
                "-loglevel",
                "error",
                "-progress",
                "pipe:1",
                "-nostats",
                "-y",
                "-f",
                "concat",
                "-safe",
                "0",
                "-i",
                str(concat_path),
                "-c:v",
                "libx264",
                "-preset",
                "medium",
                "-crf",
                "20",
                "-c:a",
                "aac",
                "-b:a",
                "192k",
                "-movflags",
                "+faststart",
                str(temp_output),
            ]
            self.root.after(0, self.write_log, "Proses penggabungan dimulai.")
            process = subprocess.Popen(
                command,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                encoding="utf-8",
                errors="replace",
            )
            self.active_process = process
            if self.cancel_event.is_set():
                process.terminate()

            last_percent = 0
            last_logged_percent = 0
            error_lines = []
            progress_data = {}
            for line in process.stdout:
                line = line.strip()
                if "=" not in line:
                    if line:
                        self.root.after(0, self.write_log, "FFmpeg: " + line)
                        error_lines.append(line)
                    continue

                key, value = line.split("=", 1)
                progress_data[key] = value
                if key == "progress":
                    out_time = progress_data.get("out_time_us")
                    if out_time is None:
                        out_time = progress_data.get("out_time_ms")
                    if out_time and out_time != "N/A":
                        elapsed = int(out_time) / 1_000_000
                        percent = min(99, int(elapsed * 100 / total_duration))
                        if percent > last_percent:
                            last_percent = percent
                            self.root.after(
                                0,
                                self.update_progress,
                                percent,
                                "{}% — {}".format(
                                    percent, self.format_time(elapsed)
                                ),
                            )
                        if percent >= last_logged_percent + 10:
                            last_logged_percent = (percent // 10) * 10
                            self.root.after(
                                0,
                                self.write_log,
                                "Proses: {}% ({})".format(
                                    percent, self.format_time(elapsed)
                                ),
                            )
                    progress_data = {}

            return_code = process.wait()
            self.active_process = None
            self.check_cancelled()
            if return_code != 0:
                detail = "\n".join(error_lines).strip() or "FFmpeg gagal memproses video."
                self.root.after(0, self.show_failure, detail)
                return

            temp_output.replace(output)
            temp_output = None
            self.root.after(0, self.update_progress, 100, "Selesai — 100%")
            self.root.after(0, self.show_success, output)
        except MergeCancelled:
            self.root.after(0, self.show_cancelled)
        except (OSError, RuntimeError, ValueError, KeyError, json.JSONDecodeError) as error:
            self.root.after(0, self.show_failure, str(error))
        finally:
            self.active_process = None
            if concat_path is not None:
                concat_path.unlink(missing_ok=True)
            if temp_output is not None:
                temp_output.unlink(missing_ok=True)
            self.root.after(0, self.finish_merge)

    def check_cancelled(self):
        if self.cancel_event.is_set():
            raise MergeCancelled()

    def validate_video(self, ffmpeg, video):
        command = [
            ffmpeg,
            "-hide_banner",
            "-v",
            "error",
            "-xerror",
            "-err_detect",
            "explode",
            "-i",
            str(video),
            "-map",
            "0:v?",
            "-map",
            "0:a?",
            "-f",
            "null",
            "-",
        ]
        with tempfile.TemporaryFile() as error_output:
            process = subprocess.Popen(
                command,
                stdout=subprocess.DEVNULL,
                stderr=error_output,
            )
            self.active_process = process
            try:
                while True:
                    try:
                        return_code = process.wait(timeout=0.2)
                        break
                    except subprocess.TimeoutExpired:
                        self.check_cancelled()
            finally:
                self.active_process = None

            self.check_cancelled()
            if return_code == 0:
                return None

            error_output.seek(0, 2)
            error_output.seek(max(0, error_output.tell() - 2000))
            detail = error_output.read().decode("utf-8", errors="replace").strip()
            if not detail:
                detail = "FFmpeg tidak dapat membaca isi file ini."
            return detail[-1000:]

    def wait_for_replacement(self, index, video):
        answered = threading.Event()
        choice = {}

        def ask():
            self.progress_label.configure(
                text="Dijeda — file ke-{} bermasalah".format(index)
            )
            choice["retry"] = messagebox.askyesno(
                "File video bermasalah",
                (
                    "Pemeriksaan gagal pada file ke-{}:\n{}\n\n"
                    "Ganti file tersebut dengan file yang benar dan gunakan nama "
                    "yang sama di folder, lalu pilih Ya untuk memeriksa ulang dan "
                    "melanjutkan. Pilih Tidak untuk membatalkan."
                ).format(index, video.name),
            )
            answered.set()

        self.root.after(0, ask)
        while not answered.wait(0.2):
            self.check_cancelled()
        self.check_cancelled()
        return choice["retry"]

    def write_log_from_worker(self, text):
        self.root.after(0, self.write_log, text)

    def finish_merge(self):
        self.merge_button.configure(state="normal")
        self.cancel_button.configure(state="disabled")

    @staticmethod
    def format_time(seconds):
        total_seconds = int(seconds)
        hours, remainder = divmod(total_seconds, 3600)
        minutes, seconds = divmod(remainder, 60)
        return "{:02d}:{:02d}:{:02d}".format(hours, minutes, seconds)

    def update_progress(self, value, text):
        self.progress.configure(value=value)
        self.progress_label.configure(text=text)

    def show_failure(self, detail):
        self.progress_label.configure(text="Gagal")
        self.write_log("Gagal menggabungkan video.")
        self.write_log(detail)
        messagebox.showerror("Gagal", "Video tidak berhasil digabungkan.\n\n" + detail)

    def show_cancelled(self):
        self.progress_label.configure(text="Dibatalkan")
        self.write_log("Proses dibatalkan. File sementara telah dibersihkan.")

    def show_success(self, output):
        self.write_log("Selesai: " + str(output))
        messagebox.showinfo("Selesai", "Video gabungan tersimpan di:\n" + str(output))


if __name__ == "__main__":
    app = Tk()
    VideoMerger(app)
    app.mainloop()
