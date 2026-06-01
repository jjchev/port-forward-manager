"""
Port Forward Manager - Self-contained app to manage SSH tunnels.
Works on Windows 11 and Linux. Minimizes to system tray on close.
Requires Python 3.8+ with tkinter (included by default).
Optional: pip install pystray pillow (for system tray icon)
"""

import tkinter as tk
from tkinter import ttk, messagebox, filedialog
import sqlite3
import subprocess
import threading
import platform
import signal
import json
import os
import re
import sys

# --- Platform detection ---
IS_WINDOWS = platform.system() == "Windows"

# --- System tray (optional) ---
try:
    import pystray
    from PIL import Image, ImageDraw
    TRAY_AVAILABLE = True
except ImportError:
    TRAY_AVAILABLE = False

# --- Paths ---
APP_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(APP_DIR, "tunnels.db")
SETTINGS_PATH = os.path.join(APP_DIR, "settings.json")


# ============================================================
# INTERNATIONALIZATION (i18n)
# ============================================================

STRINGS = {
    "en": {
        "app_title": "Port Forward Manager",
        "app_subtitle": "Manage your SSH tunnels easily",
        "btn_new": "+ New Tunnel",
        "btn_import": "Import SSH Config",
        "btn_stop_all": "Stop All",
        "btn_exit": "Exit",
        "log_ready": "Ready. Add tunnels or import your SSH config.\n",
        "log_minimized": "Minimized to system tray. Right-click the icon to show/exit.",
        "log_all_stopped": "All tunnels stopped.",
        "log_tunnel_added": "Tunnel '{}' added.",
        "log_tunnel_on": "Tunnel '{}' activated on port {}",
        "log_tunnel_off": "Tunnel '{}' stopped",
        "log_tunnel_fail": "Could not start tunnel '{}'",
        "log_imported": "Imported {} tunnel(s) from SSH config.",
        "log_start": "[START] {}",
        "log_stop": "[STOP] Tunnel {} stopped.",
        "log_kill": "[KILL] Tunnel {} force-killed.",
        "log_err_stop": "[ERROR] Stopping {}: {}",
        "log_err_ssh": "[ERROR] 'ssh' not found. Make sure OpenSSH is installed.",
        "log_err_generic": "[ERROR] {}",
        "dlg_new_title": "New Tunnel",
        "dlg_alias": "Alias (descriptive name):",
        "dlg_local_port": "Local port:",
        "dlg_remote_host": "Remote host (where the service runs):",
        "dlg_remote_port": "Remote port:",
        "dlg_ssh_host": "SSH Host (~/.ssh/config name or user@host):",
        "dlg_bind_all": "Listen on all interfaces (0.0.0.0)",
        "dlg_save": "Save",
        "dlg_missing": "Fill in at least: local port, remote port and SSH host.",
        "dlg_missing_title": "Missing data",
        "dlg_port_err": "Ports must be numbers.",
        "dlg_port_err_title": "Error",
        "dlg_import_title": "Import from SSH Config",
        "dlg_import_select": "Select hosts and configure port mapping:",
        "dlg_import_local": "Local port:",
        "dlg_import_remote": "Remote port:",
        "dlg_import_rhost": "Remote host:",
        "dlg_import_btn": "Import Selected",
        "dlg_import_none": "Select at least one host.",
        "dlg_import_none_title": "Nothing selected",
        "dlg_import_no_hosts": "No hosts found in the file.",
        "dlg_file_title": "Select SSH config file",
        "confirm_delete": "Delete this tunnel?",
        "confirm_delete_title": "Confirm",
        "empty_list": "No tunnels configured.\nUse '+ New Tunnel' or 'Import SSH Config'.",
        "tray_show": "Show",
        "tray_quit": "Quit",
        "language": "Language:",
    },
    "es": {
        "app_title": "Port Forward Manager",
        "app_subtitle": "Gestiona tus tuneles SSH facilmente",
        "btn_new": "+ Nuevo Tunel",
        "btn_import": "Importar SSH Config",
        "btn_stop_all": "Detener Todos",
        "btn_exit": "Salir",
        "log_ready": "Listo. Agrega tuneles o importa tu SSH config.\n",
        "log_minimized": "Minimizado al system tray. Click derecho en el icono para mostrar/salir.",
        "log_all_stopped": "Todos los tuneles detenidos.",
        "log_tunnel_added": "Tunel '{}' agregado.",
        "log_tunnel_on": "Tunel '{}' activado en puerto {}",
        "log_tunnel_off": "Tunel '{}' detenido",
        "log_tunnel_fail": "No se pudo iniciar tunel '{}'",
        "log_imported": "Importados {} tunel(es) desde SSH config.",
        "log_start": "[START] {}",
        "log_stop": "[STOP] Tunel {} detenido.",
        "log_kill": "[KILL] Tunel {} forzado.",
        "log_err_stop": "[ERROR] Al detener {}: {}",
        "log_err_ssh": "[ERROR] 'ssh' no encontrado. Asegurate de tener OpenSSH instalado.",
        "log_err_generic": "[ERROR] {}",
        "dlg_new_title": "Nuevo Tunel",
        "dlg_alias": "Alias (nombre descriptivo):",
        "dlg_local_port": "Puerto local:",
        "dlg_remote_host": "Host remoto (donde corre el servicio):",
        "dlg_remote_port": "Puerto remoto:",
        "dlg_ssh_host": "SSH Host (nombre del ~/.ssh/config o user@host):",
        "dlg_bind_all": "Escuchar en todas las interfaces (0.0.0.0)",
        "dlg_save": "Guardar",
        "dlg_missing": "Completa al menos: puerto local, puerto remoto y SSH host.",
        "dlg_missing_title": "Faltan datos",
        "dlg_port_err": "Los puertos deben ser numeros.",
        "dlg_port_err_title": "Error",
        "dlg_import_title": "Importar desde SSH Config",
        "dlg_import_select": "Selecciona hosts y configura el mapeo de puertos:",
        "dlg_import_local": "Puerto local:",
        "dlg_import_remote": "Puerto remoto:",
        "dlg_import_rhost": "Host remoto:",
        "dlg_import_btn": "Importar Seleccionados",
        "dlg_import_none": "Selecciona al menos un host.",
        "dlg_import_none_title": "Nada seleccionado",
        "dlg_import_no_hosts": "No se encontraron hosts en el archivo.",
        "dlg_file_title": "Seleccionar archivo SSH config",
        "confirm_delete": "Eliminar este tunel?",
        "confirm_delete_title": "Confirmar",
        "empty_list": "No hay tuneles configurados.\nUsa '+ Nuevo Tunel' o 'Importar SSH Config'.",
        "tray_show": "Mostrar",
        "tray_quit": "Salir",
        "language": "Idioma:",
    },
}


def load_settings():
    if os.path.exists(SETTINGS_PATH):
        try:
            with open(SETTINGS_PATH, "r", encoding="utf-8") as f:
                return json.load(f)
        except:
            pass
    return {"language": "en"}


def save_settings(settings):
    with open(SETTINGS_PATH, "w", encoding="utf-8") as f:
        json.dump(settings, f, indent=2)


class I18n:
    """Simple internationalization helper."""

    def __init__(self):
        self.settings = load_settings()
        self.lang = self.settings.get("language", "en")

    def t(self, key):
        return STRINGS.get(self.lang, STRINGS["en"]).get(key, key)

    def set_lang(self, lang):
        self.lang = lang
        self.settings["language"] = lang
        save_settings(self.settings)



# ============================================================
# DATABASE (local SQLite)
# ============================================================

def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    conn = get_db()
    conn.execute("""
        CREATE TABLE IF NOT EXISTS tunnels (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            alias TEXT NOT NULL,
            local_port INTEGER NOT NULL,
            remote_host TEXT NOT NULL DEFAULT '127.0.0.1',
            remote_port INTEGER NOT NULL,
            ssh_host TEXT NOT NULL,
            bind_address TEXT NOT NULL DEFAULT '127.0.0.1',
            active INTEGER DEFAULT 0,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        )
    """)
    try:
        conn.execute("ALTER TABLE tunnels ADD COLUMN bind_address TEXT NOT NULL DEFAULT '127.0.0.1'")
        conn.commit()
    except sqlite3.OperationalError:
        pass
    conn.commit()
    conn.close()


# ============================================================
# SSH CONFIG PARSER
# ============================================================

def parse_ssh_config(path=None):
    if path is None:
        path = os.path.expanduser("~/.ssh/config")
    if not os.path.exists(path):
        return []
    hosts = []
    current = None
    with open(path, "r", encoding="utf-8", errors="ignore") as f:
        for raw in f:
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            m = re.match(r"^Host\s+(.+)$", line, re.IGNORECASE)
            if m:
                if current:
                    hosts.append(current)
                current = {
                    "host": m.group(1).strip(),
                    "hostname": "",
                    "user": "",
                    "port": "22",
                    "identity": [],
                    "proxyjump": "",
                }
                continue
            if current is None:
                continue
            patterns = [
                (r"^HostName\s+(.+)$", "hostname"),
                (r"^User\s+(.+)$", "user"),
                (r"^Port\s+(\d+)$", "port"),
                (r"^IdentityFile\s+(.+)$", "identity"),
                (r"^ProxyJump\s+(.+)$", "proxyjump"),
            ]
            for pat, key in patterns:
                pm = re.match(pat, line, re.IGNORECASE)
                if pm:
                    if key == "identity":
                        current[key].append(pm.group(1).strip())
                    else:
                        current[key] = pm.group(1).strip()
                    break
    if current:
        hosts.append(current)
    return [h for h in hosts if "*" not in h["host"] and "?" not in h["host"]]



# ============================================================
# SSH PROCESS MANAGER
# ============================================================

class SSHProcessManager:
    def __init__(self, i18n):
        self._processes = {}
        self._i18n = i18n

    def start_tunnel(self, tunnel_id, local_port, remote_host, remote_port, ssh_host, bind_address="127.0.0.1", on_log=None):
        if tunnel_id in self._processes:
            self.stop_tunnel(tunnel_id, on_log=on_log)

        cmd = [
            "ssh", "-N",
            "-L", f"{bind_address}:{local_port}:{remote_host}:{remote_port}",
            "-o", "ExitOnForwardFailure=yes",
            "-o", "ServerAliveInterval=30",
            "-o", "ServerAliveCountMax=3",
            "-o", "StrictHostKeyChecking=accept-new",
            ssh_host,
        ]

        if on_log:
            on_log(self._i18n.t("log_start").format(" ".join(cmd)))

        try:
            kwargs = {}
            if IS_WINDOWS:
                startupinfo = subprocess.STARTUPINFO()
                startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW
                startupinfo.wShowWindow = subprocess.SW_HIDE
                kwargs["startupinfo"] = startupinfo
                kwargs["creationflags"] = (
                    subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.CREATE_NO_WINDOW
                )

            proc = subprocess.Popen(
                cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                text=True, **kwargs,
            )
            self._processes[tunnel_id] = proc

            def _reader():
                try:
                    for line in proc.stdout:
                        if on_log:
                            on_log(f"  [{tunnel_id}] {line.rstrip()}")
                except:
                    pass

            threading.Thread(target=_reader, daemon=True).start()
            return True
        except FileNotFoundError:
            if on_log:
                on_log(self._i18n.t("log_err_ssh"))
            return False
        except Exception as e:
            if on_log:
                on_log(self._i18n.t("log_err_generic").format(e))
            return False

    def stop_tunnel(self, tunnel_id, on_log=None):
        proc = self._processes.pop(tunnel_id, None)
        if proc is None:
            return
        try:
            if IS_WINDOWS:
                proc.terminate()
            else:
                proc.send_signal(signal.SIGTERM)
            proc.wait(timeout=5)
            if on_log:
                on_log(self._i18n.t("log_stop").format(tunnel_id))
        except subprocess.TimeoutExpired:
            proc.kill()
            if on_log:
                on_log(self._i18n.t("log_kill").format(tunnel_id))
        except Exception as e:
            if on_log:
                on_log(self._i18n.t("log_err_stop").format(tunnel_id, e))

    def is_running(self, tunnel_id):
        proc = self._processes.get(tunnel_id)
        if proc is None:
            return False
        return proc.poll() is None

    def stop_all(self, on_log=None):
        for tid in list(self._processes.keys()):
            self.stop_tunnel(tid, on_log=on_log)



# ============================================================
# WIDGET: TOGGLE SWITCH
# ============================================================

class ToggleSwitch(tk.Canvas):
    def __init__(self, parent, command=None, **kwargs):
        super().__init__(parent, width=48, height=24, highlightthickness=0, bd=0, **kwargs)
        self._command = command
        self._on = False
        self.bind("<Button-1>", self._click)
        self._draw()

    def _draw(self):
        self.delete("all")
        bg = "#4CAF50" if self._on else "#cccccc"
        self.create_oval(0, 0, 24, 24, fill=bg, outline=bg)
        self.create_oval(24, 0, 48, 24, fill=bg, outline=bg)
        self.create_rectangle(12, 0, 36, 24, fill=bg, outline=bg)
        cx = 36 if self._on else 12
        self.create_oval(cx - 9, 3, cx + 9, 21, fill="white", outline="#e0e0e0")

    def _click(self, event=None):
        self._on = not self._on
        self._draw()
        if self._command:
            self._command(self._on)

    def set_state(self, val):
        self._on = bool(val)
        self._draw()

    def get_state(self):
        return self._on


# ============================================================
# WIDGET: TUNNEL ROW
# ============================================================

class TunnelRow(tk.Frame):
    def __init__(self, parent, tunnel_data, on_toggle, on_delete, **kwargs):
        super().__init__(parent, **kwargs)
        self.tunnel = tunnel_data
        self.configure(bg="#ffffff", padx=8, pady=6)

        info_frame = tk.Frame(self, bg="#ffffff")
        info_frame.pack(side="left", fill="x", expand=True)

        alias = self.tunnel["alias"] or f"Tunnel #{self.tunnel['id']}"
        tk.Label(info_frame, text=alias, font=("Segoe UI", 11, "bold"),
                 bg="#ffffff", fg="#222222", anchor="w").pack(anchor="w")

        detail = (
            f"{self.tunnel.get('bind_address', '127.0.0.1')}:{self.tunnel['local_port']} -> "
            f"{self.tunnel['remote_host']}:{self.tunnel['remote_port']} "
            f"via {self.tunnel['ssh_host']}"
        )
        tk.Label(info_frame, text=detail, font=("Segoe UI", 9),
                 bg="#ffffff", fg="#666666", anchor="w").pack(anchor="w")

        del_btn = tk.Button(self, text="X", font=("Segoe UI", 10), fg="#cc3333",
                            bg="#ffffff", bd=0, cursor="hand2",
                            command=lambda: on_delete(self.tunnel["id"]))
        del_btn.pack(side="right", padx=(8, 4))

        self.toggle = ToggleSwitch(self, command=lambda state: on_toggle(self.tunnel["id"], state), bg="#ffffff")
        self.toggle.set_state(self.tunnel["active"])
        self.toggle.pack(side="right", padx=4)



# ============================================================
# MAIN APP
# ============================================================

class PortForwardApp:
    def __init__(self):
        init_db()
        self.i18n = I18n()
        self.ssh_mgr = SSHProcessManager(self.i18n)

        self.root = tk.Tk()
        self.root.title("Port Forward Manager")
        self.root.geometry("720x620")
        self.root.minsize(500, 400)
        self.root.configure(bg="#f0f0f0")

        self.tray_icon = None
        if TRAY_AVAILABLE:
            self._setup_tray()

        self.root.protocol("WM_DELETE_WINDOW", self._on_close)

        self._build_ui()
        self._load_tunnels()
        self._restore_active()

    def _build_ui(self):
        t = self.i18n.t

        # --- Header ---
        header = tk.Frame(self.root, bg="#2d2d2d", padx=12, pady=10)
        header.pack(fill="x")

        tk.Label(header, text=t("app_title"), font=("Segoe UI", 14, "bold"),
                 bg="#2d2d2d", fg="white").pack(side="left")

        # Language selector in header
        lang_frame = tk.Frame(header, bg="#2d2d2d")
        lang_frame.pack(side="right")

        tk.Label(lang_frame, text=t("language"), font=("Segoe UI", 9),
                 bg="#2d2d2d", fg="#aaaaaa").pack(side="left", padx=(0, 4))

        self.lang_var = tk.StringVar(value=self.i18n.lang)
        lang_combo = ttk.Combobox(lang_frame, textvariable=self.lang_var,
                                  values=["en", "es"], width=4, state="readonly")
        lang_combo.pack(side="left")
        lang_combo.bind("<<ComboboxSelected>>", self._on_lang_change)

        # Subtitle
        self.subtitle_label = tk.Label(header, text=t("app_subtitle"),
                                       font=("Segoe UI", 9), bg="#2d2d2d", fg="#aaaaaa")
        self.subtitle_label.pack(anchor="w")

        # --- Action buttons ---
        self.actions = tk.Frame(self.root, bg="#f0f0f0", pady=8, padx=12)
        self.actions.pack(fill="x")

        self.btn_new = tk.Button(self.actions, text=t("btn_new"), command=self._show_add_dialog,
                  bg="#4CAF50", fg="white", font=("Segoe UI", 10, "bold"),
                  bd=0, padx=12, pady=4, cursor="hand2")
        self.btn_new.pack(side="left")

        self.btn_import = tk.Button(self.actions, text=t("btn_import"), command=self._import_ssh,
                  bg="#2196F3", fg="white", font=("Segoe UI", 10),
                  bd=0, padx=12, pady=4, cursor="hand2")
        self.btn_import.pack(side="left", padx=8)

        self.btn_exit = tk.Button(self.actions, text=t("btn_exit"), command=self._quit_app,
                  bg="#333333", fg="white", font=("Segoe UI", 10),
                  bd=0, padx=12, pady=4, cursor="hand2")
        self.btn_exit.pack(side="right")

        self.btn_stop = tk.Button(self.actions, text=t("btn_stop_all"), command=self._stop_all,
                  bg="#f44336", fg="white", font=("Segoe UI", 10),
                  bd=0, padx=12, pady=4, cursor="hand2")
        self.btn_stop.pack(side="right", padx=(0, 8))


        # --- Tunnel list (scrollable) ---
        list_container = tk.Frame(self.root, bg="#f0f0f0")
        list_container.pack(fill="both", expand=True, padx=12, pady=(0, 4))

        self.canvas = tk.Canvas(list_container, bg="#f0f0f0", highlightthickness=0)
        scrollbar = ttk.Scrollbar(list_container, orient="vertical", command=self.canvas.yview)
        self.tunnel_frame = tk.Frame(self.canvas, bg="#f0f0f0")

        self.tunnel_frame.bind("<Configure>",
            lambda e: self.canvas.configure(scrollregion=self.canvas.bbox("all")))

        self.canvas.create_window((0, 0), window=self.tunnel_frame, anchor="nw")
        self.canvas.configure(yscrollcommand=scrollbar.set)

        self.canvas.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")

        self.canvas.bind_all("<MouseWheel>",
            lambda e: self.canvas.yview_scroll(int(-1 * (e.delta / 120)), "units"))

        # --- Log ---
        log_frame = tk.LabelFrame(self.root, text=" Log ", font=("Segoe UI", 9),
                                  bg="#f0f0f0", padx=4, pady=4)
        log_frame.pack(fill="x", padx=12, pady=(0, 8))

        self.log_text = tk.Text(log_frame, height=5, font=("Consolas", 9),
                                bg="#1e1e1e", fg="#00ff00", insertbackground="white",
                                wrap="word")
        self.log_text.pack(fill="x")
        self.log_text.insert("end", self.i18n.t("log_ready"))
        self.log_text.config(state="disabled")

    # --- Language change ---
    def _on_lang_change(self, event=None):
        new_lang = self.lang_var.get()
        self.i18n.set_lang(new_lang)
        self._refresh_ui_text()

    def _refresh_ui_text(self):
        t = self.i18n.t
        self.subtitle_label.config(text=t("app_subtitle"))
        self.btn_new.config(text=t("btn_new"))
        self.btn_import.config(text=t("btn_import"))
        self.btn_stop.config(text=t("btn_stop_all"))
        self.btn_exit.config(text=t("btn_exit"))
        self._load_tunnels()


    # --- Logging ---
    def _log(self, msg):
        def _do():
            self.log_text.config(state="normal")
            self.log_text.insert("end", msg + "\n")
            self.log_text.see("end")
            self.log_text.config(state="disabled")
        self.root.after(0, _do)

    # --- Load tunnels from DB ---
    def _load_tunnels(self):
        for w in self.tunnel_frame.winfo_children():
            w.destroy()

        conn = get_db()
        rows = conn.execute("SELECT * FROM tunnels ORDER BY alias").fetchall()
        conn.close()

        if not rows:
            tk.Label(self.tunnel_frame, text=self.i18n.t("empty_list"),
                     font=("Segoe UI", 11), bg="#f0f0f0", fg="#888888",
                     justify="center").pack(pady=40)
            return

        for row in rows:
            tunnel = dict(row)
            if tunnel["active"] and not self.ssh_mgr.is_running(tunnel["id"]):
                tunnel["active"] = 0
                conn = get_db()
                conn.execute("UPDATE tunnels SET active=0 WHERE id=?", (tunnel["id"],))
                conn.commit()
                conn.close()

            tr = TunnelRow(self.tunnel_frame, tunnel,
                           on_toggle=self._on_toggle, on_delete=self._on_delete)
            tr.pack(fill="x", pady=2)

    # --- Toggle tunnel on/off ---
    def _on_toggle(self, tunnel_id, state):
        conn = get_db()
        row = conn.execute("SELECT * FROM tunnels WHERE id=?", (tunnel_id,)).fetchone()
        conn.close()
        if not row:
            return

        if state:
            ok = self.ssh_mgr.start_tunnel(
                tunnel_id=tunnel_id,
                local_port=row["local_port"],
                remote_host=row["remote_host"],
                remote_port=row["remote_port"],
                ssh_host=row["ssh_host"],
                bind_address=row["bind_address"] if "bind_address" in row.keys() else "127.0.0.1",
                on_log=self._log,
            )
            if ok:
                conn = get_db()
                conn.execute("UPDATE tunnels SET active=1 WHERE id=?", (tunnel_id,))
                conn.commit()
                conn.close()
                self._log(self.i18n.t("log_tunnel_on").format(row["alias"], row["local_port"]))
            else:
                self._log(self.i18n.t("log_tunnel_fail").format(row["alias"]))
                self.root.after(500, self._load_tunnels)
        else:
            self.ssh_mgr.stop_tunnel(tunnel_id, on_log=self._log)
            conn = get_db()
            conn.execute("UPDATE tunnels SET active=0 WHERE id=?", (tunnel_id,))
            conn.commit()
            conn.close()
            self._log(self.i18n.t("log_tunnel_off").format(row["alias"]))

    # --- Delete tunnel ---
    def _on_delete(self, tunnel_id):
        if not messagebox.askyesno(self.i18n.t("confirm_delete_title"), self.i18n.t("confirm_delete")):
            return
        self.ssh_mgr.stop_tunnel(tunnel_id, on_log=self._log)
        conn = get_db()
        conn.execute("DELETE FROM tunnels WHERE id=?", (tunnel_id,))
        conn.commit()
        conn.close()
        self._load_tunnels()

    # --- Stop all ---
    def _stop_all(self):
        self.ssh_mgr.stop_all(on_log=self._log)
        conn = get_db()
        conn.execute("UPDATE tunnels SET active=0")
        conn.commit()
        conn.close()
        self._load_tunnels()
        self._log(self.i18n.t("log_all_stopped"))


    # --- Restore active tunnels on start ---
    def _restore_active(self):
        conn = get_db()
        rows = conn.execute("SELECT * FROM tunnels WHERE active=1").fetchall()
        conn.close()
        for row in rows:
            self.ssh_mgr.start_tunnel(
                tunnel_id=row["id"],
                local_port=row["local_port"],
                remote_host=row["remote_host"],
                remote_port=row["remote_port"],
                ssh_host=row["ssh_host"],
                bind_address=row["bind_address"] if "bind_address" in row.keys() else "127.0.0.1",
                on_log=self._log,
            )

    # --- Add tunnel dialog ---
    def _show_add_dialog(self):
        t = self.i18n.t
        dlg = tk.Toplevel(self.root)
        dlg.title(t("dlg_new_title"))
        dlg.geometry("450x360")
        dlg.resizable(False, False)
        dlg.configure(bg="#f8f8f8")
        dlg.transient(self.root)
        dlg.grab_set()

        fields = tk.Frame(dlg, bg="#f8f8f8", padx=20, pady=15)
        fields.pack(fill="both", expand=True)

        entries = {}
        field_defs = [
            ("alias", t("dlg_alias"), "streamlit-ovoPC"),
            ("local_port", t("dlg_local_port"), "8501"),
            ("remote_host", t("dlg_remote_host"), "127.0.0.1"),
            ("remote_port", t("dlg_remote_port"), "8501"),
            ("ssh_host", t("dlg_ssh_host"), "ovoPC"),
        ]

        for i, (key, label, placeholder) in enumerate(field_defs):
            row = i * 2
            tk.Label(fields, text=label, font=("Segoe UI", 9), bg="#f8f8f8",
                     anchor="w").grid(row=row, column=0, sticky="w", pady=(6, 2))
            e = ttk.Entry(fields, width=45)
            e.grid(row=row + 1, column=0, sticky="ew")
            e.insert(0, placeholder)
            e.bind("<FocusIn>", lambda ev, entry=e, ph=placeholder:
                   entry.delete(0, "end") if entry.get() == ph else None)
            entries[key] = e

        fields.columnconfigure(0, weight=1)

        bind_all_var = tk.BooleanVar(value=False)
        tk.Checkbutton(fields, text=t("dlg_bind_all"),
                       variable=bind_all_var, bg="#f8f8f8", font=("Segoe UI", 9),
                       anchor="w").grid(row=len(field_defs) * 2, column=0, sticky="w", pady=(10, 0))

        def _do_add():
            alias = entries["alias"].get().strip()
            local_p = entries["local_port"].get().strip()
            rhost = entries["remote_host"].get().strip()
            remote_p = entries["remote_port"].get().strip()
            ssh_h = entries["ssh_host"].get().strip()

            if not all([local_p, remote_p, ssh_h]):
                messagebox.showwarning(t("dlg_missing_title"), t("dlg_missing"), parent=dlg)
                return
            try:
                lp = int(local_p)
                rp = int(remote_p)
            except ValueError:
                messagebox.showerror(t("dlg_port_err_title"), t("dlg_port_err"), parent=dlg)
                return

            if not rhost:
                rhost = "127.0.0.1"
            if not alias:
                alias = f"L{lp}->{rhost}:{rp}"

            bind_addr = "0.0.0.0" if bind_all_var.get() else "127.0.0.1"

            conn = get_db()
            conn.execute(
                "INSERT INTO tunnels (alias, local_port, remote_host, remote_port, ssh_host, bind_address) VALUES (?,?,?,?,?,?)",
                (alias, lp, rhost, rp, ssh_h, bind_addr)
            )
            conn.commit()
            conn.close()
            dlg.destroy()
            self._load_tunnels()
            self._log(self.i18n.t("log_tunnel_added").format(alias))

        tk.Button(dlg, text=t("dlg_save"), command=_do_add,
                  bg="#4CAF50", fg="white", font=("Segoe UI", 10, "bold"),
                  bd=0, padx=16, pady=6, cursor="hand2").pack(pady=10)


    # --- Import SSH Config ---
    def _import_ssh(self):
        t = self.i18n.t
        path = filedialog.askopenfilename(
            title=t("dlg_file_title"),
            initialdir=os.path.expanduser("~/.ssh"),
            initialfile="config",
            filetypes=[("SSH Config", "config"), ("All", "*.*")],
        )
        if not path:
            return

        hosts = parse_ssh_config(path)
        if not hosts:
            messagebox.showinfo("SSH Config", t("dlg_import_no_hosts"))
            return

        dlg = tk.Toplevel(self.root)
        dlg.title(t("dlg_import_title"))
        dlg.geometry("550x450")
        dlg.transient(self.root)
        dlg.grab_set()
        dlg.configure(bg="#f8f8f8")

        tk.Label(dlg, text=t("dlg_import_select"),
                 font=("Segoe UI", 10), bg="#f8f8f8").pack(anchor="w", padx=12, pady=8)

        list_frame = tk.Frame(dlg, bg="#f8f8f8")
        list_frame.pack(fill="both", expand=True, padx=12)

        canvas = tk.Canvas(list_frame, bg="white", highlightthickness=1, highlightbackground="#ddd")
        sb = ttk.Scrollbar(list_frame, orient="vertical", command=canvas.yview)
        inner = tk.Frame(canvas, bg="white")
        inner.bind("<Configure>", lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.create_window((0, 0), window=inner, anchor="nw")
        canvas.configure(yscrollcommand=sb.set)
        canvas.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")

        checks = []
        for h in hosts:
            var = tk.BooleanVar(value=False)
            display = f"{h['host']}"
            if h["hostname"]:
                display += f"  ({h['hostname']})"
            if h["proxyjump"]:
                display += f"  [via {h['proxyjump']}]"
            cb = tk.Checkbutton(inner, text=display, variable=var, bg="white",
                                font=("Consolas", 10), anchor="w")
            cb.pack(fill="x", padx=4, pady=1)
            checks.append((var, h))

        port_frame = tk.Frame(dlg, bg="#f8f8f8", pady=8)
        port_frame.pack(fill="x", padx=12)

        tk.Label(port_frame, text=t("dlg_import_local"), bg="#f8f8f8").pack(side="left")
        e_local = ttk.Entry(port_frame, width=8)
        e_local.pack(side="left", padx=4)
        e_local.insert(0, "8501")

        tk.Label(port_frame, text=t("dlg_import_remote"), bg="#f8f8f8").pack(side="left", padx=(12, 0))
        e_remote = ttk.Entry(port_frame, width=8)
        e_remote.pack(side="left", padx=4)
        e_remote.insert(0, "8501")

        tk.Label(port_frame, text=t("dlg_import_rhost"), bg="#f8f8f8").pack(side="left", padx=(12, 0))
        e_rhost = ttk.Entry(port_frame, width=14)
        e_rhost.pack(side="left", padx=4)
        e_rhost.insert(0, "127.0.0.1")

        def _do_import():
            selected = [(h, var.get()) for var, h in checks if var.get()]
            if not selected:
                messagebox.showwarning(t("dlg_import_none_title"), t("dlg_import_none"), parent=dlg)
                return
            try:
                lp = int(e_local.get().strip())
                rp = int(e_remote.get().strip())
            except ValueError:
                messagebox.showerror(t("dlg_port_err_title"), t("dlg_port_err"), parent=dlg)
                return
            rhost = e_rhost.get().strip() or "127.0.0.1"

            conn = get_db()
            for h, _ in selected:
                conn.execute(
                    "INSERT INTO tunnels (alias, local_port, remote_host, remote_port, ssh_host) VALUES (?,?,?,?,?)",
                    (h["host"], lp, rhost, rp, h["host"])
                )
            conn.commit()
            conn.close()
            dlg.destroy()
            self._load_tunnels()
            self._log(self.i18n.t("log_imported").format(len(selected)))

        tk.Button(dlg, text=t("dlg_import_btn"), command=_do_import,
                  bg="#2196F3", fg="white", font=("Segoe UI", 10, "bold"),
                  bd=0, padx=16, pady=6, cursor="hand2").pack(pady=10)


    # --- System Tray ---
    def _setup_tray(self):
        img = Image.new("RGB", (64, 64), (33, 150, 243))
        dc = ImageDraw.Draw(img)
        dc.rectangle((16, 16, 48, 48), fill=(76, 175, 80))
        dc.rectangle((24, 24, 40, 40), fill=(255, 255, 255))

        menu = pystray.Menu(
            pystray.MenuItem(self.i18n.t("tray_show"), self._tray_show, default=True),
            pystray.MenuItem(self.i18n.t("tray_quit"), self._tray_quit),
        )
        self.tray_icon = pystray.Icon("PortForward", img, "Port Forward Manager", menu)
        threading.Thread(target=self.tray_icon.run, daemon=True).start()

    def _tray_show(self, icon=None, item=None):
        self.root.after(0, self._show_window)

    def _show_window(self):
        self.root.deiconify()
        self.root.lift()
        self.root.focus_force()

    def _tray_quit(self, icon=None, item=None):
        self.ssh_mgr.stop_all(on_log=self._log)
        if self.tray_icon:
            self.tray_icon.stop()
        self.root.after(0, self.root.destroy)

    def _on_close(self):
        if TRAY_AVAILABLE and self.tray_icon:
            self.root.withdraw()
            self._log(self.i18n.t("log_minimized"))
        else:
            self.root.iconify()

    def _quit_app(self):
        self.ssh_mgr.stop_all(on_log=self._log)
        if self.tray_icon:
            self.tray_icon.stop()
        self.root.destroy()

    # --- Run ---
    def run(self):
        self.root.mainloop()
        self.ssh_mgr.stop_all()


# ============================================================
# ENTRY POINT
# ============================================================

if __name__ == "__main__":
    app = PortForwardApp()
    app.run()
