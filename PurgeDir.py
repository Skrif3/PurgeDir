import os
import hashlib
import threading
import customtkinter as ctk
from tkinter import filedialog, messagebox
from send2trash import send2trash
from typing import Dict, List, Tuple

# --- CONFIGURATION & THEME ---
ctk.set_appearance_mode("Dark")
ctk.set_default_color_theme("blue")

# --- CONSTANTS ---
HASH_BUFFER_SIZE = 65536  # 64KB read buffer
MAX_FILE_SIZE = 2 * 1024 * 1024 * 1024  # Skip files larger than 2GB (speed/safety)
UI_UPDATE_INTERVAL = 50  # Update UI text every N files

# Critical System Folders to IGNORE
PROTECTED_FOLDERS = {
    os.environ.get("SystemRoot", "C:\\Windows").lower(),
    os.environ.get("ProgramFiles", "C:\\Program Files").lower(),
    os.environ.get("ProgramFiles(x86)", "C:\\Program Files (x86)").lower(),
}


class PurgeDirApp(ctk.CTk):
    def __init__(self):
        super().__init__()

        # Window Config
        self.title("PurgeDir v0.1")
        self.geometry("650x700")  # Increased height slightly for new button
        self.resizable(False, False)

        # Application State
        self.selected_folder: str = ""
        self.scan_results: Dict[str, List[str]] = {}
        self.is_scanning: bool = False
        self.stop_event = threading.Event()

        # Build UI
        self.create_widgets()

    def create_widgets(self):
        # 1. Header Section
        self.label_title = ctk.CTkLabel(
            self, text="PurgeDir", font=("Segoe UI", 32, "bold"), text_color="#3B8ED0"
        )
        self.label_title.pack(pady=(25, 5))

        self.label_subtitle = ctk.CTkLabel(
            self,
            text="Duplicate File Scanner & Purger",
            text_color="gray",
            font=("Segoe UI", 14),
        )
        self.label_subtitle.pack(pady=(0, 20))

        # 2. Controls Section
        self.frame_controls = ctk.CTkFrame(self, fg_color="transparent")
        self.frame_controls.pack(pady=10, padx=20, fill="x")

        self.btn_browse = ctk.CTkButton(
            self.frame_controls,
            text="Select Folder",
            command=self.browse_folder,
            width=120,
        )
        self.btn_browse.pack(side="left", padx=10)

        self.btn_desktop = ctk.CTkButton(
            self.frame_controls,
            text="Scan Desktop",
            fg_color="#333333",
            hover_color="#444444",
            command=self.select_desktop,
            width=120,
        )
        self.btn_desktop.pack(side="left", padx=10)

        self.label_path = ctk.CTkLabel(
            self.frame_controls,
            text="No folder selected",
            text_color="gray",
            anchor="w",
        )
        self.label_path.pack(side="left", padx=10, fill="x", expand=True)

        # 3. Action Section
        self.btn_scan = ctk.CTkButton(
            self,
            text="START SCAN",
            command=self.start_scan_thread,
            state="disabled",
            height=50,
            font=("Segoe UI", 16, "bold"),
            fg_color="#1f6aa5",
        )
        self.btn_scan.pack(pady=20, padx=40, fill="x")

        # 4. Progress Section
        self.progressbar = ctk.CTkProgressBar(self, height=15)
        self.progressbar.set(0)
        self.progressbar.pack(pady=10, padx=40, fill="x")

        self.label_status = ctk.CTkLabel(self, text="Ready", font=("Consolas", 12))
        self.label_status.pack()

        # 5. Log Console
        self.textbox_log = ctk.CTkTextbox(
            self, width=580, height=150, font=("Consolas", 12)
        )
        self.textbox_log.pack(pady=15)
        self.textbox_log.insert("0.0", "--- Event Logger ---\n")
        self.textbox_log.configure(state="disabled")

        # 6. Preview Button (NEW)
        self.btn_preview = ctk.CTkButton(
            self,
            text="Show Duplicate List (Preview)",
            fg_color="#4a4a4a",
            hover_color="#5a5a5a",
            command=self.show_preview,
            state="disabled",
            height=30,
        )
        self.btn_preview.pack(pady=(0, 10), padx=40, fill="x")

        # 7. Delete Button
        self.btn_delete = ctk.CTkButton(
            self,
            text="Purge Duplicates (Move to Recycle Bin)",
            fg_color="#cf3434",
            hover_color="#8a2323",
            command=self.confirm_and_delete,
            state="disabled",
            height=45,
            font=("Segoe UI", 14, "bold"),
        )
        self.btn_delete.pack(pady=(0, 20), padx=40, fill="x")

    # --- LOGIC ---

    def browse_folder(self) -> None:
        folder = filedialog.askdirectory()
        if folder:
            self.set_folder(folder)

    def select_desktop(self) -> None:
        desktop = os.path.join(os.environ["USERPROFILE"], "Desktop")
        self.set_folder(desktop)

    def set_folder(self, path: str) -> None:
        # Check if user selected a protected system folder
        if path.lower() in PROTECTED_FOLDERS or path.lower() == "c:\\":
            messagebox.showwarning(
                "Safety Warning",
                "Scanning root C: or Windows System folders is restricted for safety.",
            )
            return

        self.selected_folder = path
        # Shorten path for UI if too long
        display_path = path if len(path) < 40 else f"...{path[-35:]}"
        self.label_path.configure(text=display_path, text_color="white")

        self.reset_ui_state()
        self.log_message(f"Target selected: {path}")

    def reset_ui_state(self) -> None:
        self.btn_scan.configure(text="START SCAN", state="normal", fg_color="#1f6aa5")
        self.btn_preview.configure(state="disabled")
        self.btn_delete.configure(
            state="disabled", text="Purge Duplicates (Move to Recycle Bin)"
        )
        self.progressbar.set(0)
        self.label_status.configure(text="Ready to scan")

    def start_scan_thread(self) -> None:
        if not self.is_scanning:
            self.is_scanning = True
            self.stop_event.clear()
            self.btn_scan.configure(
                text="Scanning... (Click to STOP)",
                fg_color="#d97706",
                command=self.stop_scan,
            )
            self.progressbar.start()
            threading.Thread(target=self.run_scan_logic, daemon=True).start()

    def stop_scan(self) -> None:
        if self.is_scanning:
            self.stop_event.set()
            self.log_message("Stopping scan process...")
            self.update_status_safe("Stopping...")

    def run_scan_logic(self) -> None:
        self.update_status_safe("Initializing scan...")

        hashes = {}
        files_checked = 0
        potential_savings = 0

        for root, dirs, files in os.walk(self.selected_folder):
            if self.stop_event.is_set():
                break

            # SAFETY: Skip protected system folders
            dirs[:] = [
                d
                for d in dirs
                if os.path.join(root, d).lower() not in PROTECTED_FOLDERS
            ]

            for filename in files:
                if self.stop_event.is_set():
                    break

                filepath = os.path.join(root, filename)
                files_checked += 1

                if files_checked % UI_UPDATE_INTERVAL == 0:
                    self.update_status_safe(
                        f"Scanning... ({files_checked} files analyzed)"
                    )

                try:
                    f_size = os.path.getsize(filepath)
                    if f_size > MAX_FILE_SIZE:
                        continue

                    with open(filepath, "rb") as f:
                        file_hash = hashlib.md5(f.read(HASH_BUFFER_SIZE)).hexdigest()
                        file_hash += str(f_size)

                    if file_hash in hashes:
                        hashes[file_hash].append(filepath)
                    else:
                        hashes[file_hash] = [filepath]

                except (PermissionError, OSError):
                    continue

        self.scan_results = {k: v for k, v in hashes.items() if len(v) > 1}

        for k, v in self.scan_results.items():
            try:
                one_file_size = os.path.getsize(v[0])
                potential_savings += one_file_size * (len(v) - 1)
            except:
                pass

        self.after(0, lambda: self.scan_finished(potential_savings))

    def scan_finished(self, potential_savings_bytes) -> None:
        self.progressbar.stop()
        self.progressbar.set(1)
        self.is_scanning = False
        self.btn_scan.configure(
            text="START SCAN", fg_color="#1f6aa5", command=self.start_scan_thread
        )

        if self.stop_event.is_set():
            self.update_status_safe("Scan cancelled.")
            self.log_message("Scan aborted.")
            return

        total_dupes = sum(len(v) - 1 for v in self.scan_results.values())
        formatted_savings = self.format_bytes(potential_savings_bytes)

        if total_dupes > 0:
            self.update_status_safe(
                f"Found {total_dupes} duplicates ({formatted_savings} potential savings)."
            )
            self.log_message(f"SCAN COMPLETE: Found {total_dupes} duplicates.")

            # Enable Buttons
            self.btn_preview.configure(state="normal")
            self.btn_delete.configure(
                state="normal", text=f"Purge {total_dupes} Files ({formatted_savings})"
            )
        else:
            self.update_status_safe("System is clean. No duplicates found.")
            self.log_message("Scan complete. 0 duplicates found.")
            self.btn_preview.configure(state="disabled")
            self.btn_delete.configure(state="disabled")

    # --- NEW: PREVIEW FUNCTION ---
    def show_preview(self) -> None:
        self.log_message("\n--- PREVIEW: DUPLICATE FILES ---")
        self.log_message("(Files marked [DELETE] will be moved to Recycle Bin)")

        for i, (hash_val, paths) in enumerate(self.scan_results.items(), 1):
            # Same sorting logic as Delete function!
            paths.sort(key=lambda x: (len(os.path.basename(x)), os.path.getctime(x)))

            self.log_message(f"--- Group {i} ---")
            self.log_message(f" [KEEP]   {os.path.basename(paths[0])}")
            for p in paths[1:]:
                self.log_message(f" [DELETE] {os.path.basename(p)}")

        self.log_message("--- END OF PREVIEW ---\n")

    def confirm_and_delete(self) -> None:
        total_dupes = sum(len(v) - 1 for v in self.scan_results.values())
        confirm = messagebox.askyesno(
            "Confirm Purge",
            f"Are you sure you want to move {total_dupes} files to the Recycle Bin?\n\n"
            "Original files will be kept. Check 'Show Duplicate List' for details.",
        )
        if confirm:
            self.delete_files()

    def delete_files(self) -> None:
        deleted_count = 0
        bytes_saved = 0
        self.log_message("--- STARTING PURGE OPERATION ---")
        self.btn_delete.configure(state="disabled")
        self.btn_preview.configure(state="disabled")  # Disable preview during delete

        for _, paths in self.scan_results.items():
            # SMART SORTING ALGORITHM (Must match preview!)
            paths.sort(key=lambda x: (len(os.path.basename(x)), os.path.getctime(x)))

            duplicates = paths[1:]

            for filepath in duplicates:
                try:
                    clean_path = os.path.normpath(filepath)
                    if os.path.exists(clean_path):
                        f_size = os.path.getsize(clean_path)
                        send2trash(clean_path)

                        self.log_message(f"  [TRASHED] {os.path.basename(clean_path)}")
                        deleted_count += 1
                        bytes_saved += f_size
                    else:
                        self.log_message(
                            f"  [SKIP] File not found: {os.path.basename(clean_path)}"
                        )
                except Exception as e:
                    self.log_message(f"  [ERROR] {e}")

        final_savings = self.format_bytes(bytes_saved)
        messagebox.showinfo(
            "PurgeDir Success",
            f"Moved {deleted_count} files to Recycle Bin.\nSpace Recovered: {final_savings}",
        )

        self.scan_results = {}
        self.update_status_safe(f"Purge Complete. Freed {final_savings}.")
        self.progressbar.set(0)
        self.btn_delete.configure(text="Purge Duplicates (Move to Recycle Bin)")

    def format_bytes(self, size) -> str:
        power = 2**10
        n = 0
        power_labels = {0: "", 1: "KB", 2: "MB", 3: "GB", 4: "TB"}
        while size > power:
            size /= power
            n += 1
        return f"{size:.2f} {power_labels[n]}"

    def log_message(self, message: str) -> None:
        self.textbox_log.configure(state="normal")
        self.textbox_log.insert("end", f"> {message}\n")
        self.textbox_log.see("end")
        self.textbox_log.configure(state="disabled")

    def update_status_safe(self, text: str) -> None:
        self.after(0, lambda: self.label_status.configure(text=text))


if __name__ == "__main__":
    app = PurgeDirApp()
    app.mainloop()
