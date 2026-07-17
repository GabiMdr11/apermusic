import os
import sys
import json
import io
import re
import shutil
import threading
import subprocess
import time
import random
import tempfile
import webbrowser
import urllib.parse
import urllib.request
import tkinter as tk
from tkinter import messagebox, simpledialog, filedialog, PhotoImage
import customtkinter as ctk

# === NOUVELLE FONCTIONNALITÉ (4.0) : import PARESSEUX de yt_dlp ===
# yt_dlp est une dépendance LOURDE (elle charge des centaines
# d'extracteurs au moment de l'import). L'importer au niveau du module
# ralentissait le démarrage de l'appli de plusieurs secondes et gonflait
# inutilement le temps d'extraction d'un build PyInstaller --onefile.
# On ne l'importe désormais qu'au moment réel du téléchargement, via
# get_yt_dlp() ci-dessous.
_yt_dlp_module = None

def get_yt_dlp():
    """Importe yt_dlp à la demande (voir commentaire ci-dessus) et met le
    module en cache pour les appels suivants."""
    global _yt_dlp_module
    if _yt_dlp_module is None:
        import yt_dlp as _mod
        _yt_dlp_module = _mod
    return _yt_dlp_module

# Mutagen : lecteur de tags générique (mp3, flac, ogg, m4a/mp4, wav...)
# utilisé par get_track_metadata pour le support multi-format.
import mutagen

# Pillow est utilisé pour décoder/redimensionner les pochettes d'album
# extraites via mutagen. C'est déjà une dépendance de customtkinter.
try:
    from PIL import Image
    PIL_DISPONIBLE = True
except ImportError:
    PIL_DISPONIBLE = False

# === NOUVELLE FONCTIONNALITÉ (3.0) : Glisser-déposer de fichiers ===
# tkinterdnd2 est une dépendance OPTIONNELLE. Si elle n'est pas installée,
# le glisser-déposer est simplement désactivé (le bouton "Importer" classique
# reste disponible) : l'appli ne plante jamais pour autant.
try:
    from tkinterdnd2 import DND_FILES, TkinterDnD
    DND_DISPONIBLE = True
except ImportError:
    DND_DISPONIBLE = False

# === NOUVELLE FONCTIONNALITÉ (3.0) : Raccourcis clavier "média" globaux ===
# Le module 'keyboard' est OPTIONNEL et permet d'intercepter les touches
# multimédia du clavier (Play/Pause, Suivant...) même quand la fenêtre
# n'a pas le focus. Sans lui, seuls les raccourcis internes (fenêtre au
# premier plan) fonctionnent - ce qui reste déjà très utile.
try:
    import keyboard as _keyboard_lib
    GLOBAL_HOTKEYS_DISPONIBLE = True
except Exception:
    GLOBAL_HOTKEYS_DISPONIBLE = False

# === NOUVELLE FONCTIONNALITÉ (4.0) : icône dans la zone de notification ===
# 'pystray' est OPTIONNEL, comme tkinterdnd2/keyboard ci-dessus. Sans lui,
# la case "Réduire dans la zone de notification" reste simplement absente
# des Paramètres et fermer la fenêtre quitte l'application normalement.
try:
    import pystray
    TRAY_DISPONIBLE = True
except Exception:
    TRAY_DISPONIBLE = False

CURRENT_VERSION = "4.0.0"

# === NOUVELLE FONCTIONNALITÉ (4.0) : support audio multi-format ===
# ffplay/ffmpeg gèrent nativement tous ces formats ; le rôle de cette
# liste est de définir ce que la BIBLIOTHÈQUE (scan, import, glisser-
# déposer, filtrage...) reconnaît comme un fichier audio.
MUSIC_EXTENSIONS = (".mp3", ".wav", ".flac", ".ogg", ".oga", ".m4a", ".aac", ".opus", ".wma")

# ================================================================
# === PALETTE "NEON EDITION" (alignée sur apermusic.netlify.app) ===
# ================================================================
# Point d'entrée unique pour les couleurs d'accent utilisées par tout
# composant de l'UI (égaliseur, paroles, barre "En cours de lecture"
# persistante...). Reprend l'identité visuelle du site officiel :
# violet électrique + cyan néon + rose fluo sur fond quasi-noir en
# mode sombre (thème par défaut de l'appli).
PALETTE = {
    "primary":        "#a855f7",                  # violet électrique (actions principales)
    "primary_hover":  "#9333ea",
    "accent":         ("#0891b2", "#22d3ee"),      # cyan néon (liens secondaires, EQ)
    "accent_hover":   ("#0e7490", "#06b6d4"),
    "pink":           ("#db2777", "#f472b6"),      # rose fluo (favoris, radio)
    "success":        "#22d3ee",                   # cyan néon (lecture active)
    "success_hover":  "#06b6d4",
    "danger":         "#f43f5e",                   # rouge-rose vif (destructif)
    "danger_hover":   "#be123c",
    "danger_soft":    ("#fee2e2", "#3a0f1f"),
    "danger_soft_hover": ("#fecdd3", "#4a1428"),
    "glow":           ("#d8b4fe", "#c084fc"),      # bordure lumineuse des éléments actifs
    "text_light":     ("#111111", "#f3e8ff"),
    "text_dim":       ("#4b5563", "#9ca3af"),
    "surface":        ("#ffffff", "#0f0d17"),      # quasi-noir en sombre, façon "carte" néon
    "bg_sidebar":     ("#f5e8ff", "#08060d"),
    "bg_content":     ("#f3e8ff", "#0a0812"),
}
NEON = PALETTE  # alias de compatibilité (ancien nom, conservé au cas où)


# URL du manifeste riche (JSON : version, changelog, liens de téléchargement).
# En cas d'échec (site pas encore mis à jour, hors ligne...), on se replie sur
# l'ancien fichier texte 'version.txt' pour rester rétro-compatible.
UPDATE_MANIFEST_URL = "https://AperMusic.netlify.app/version.json"
UPDATE_LEGACY_URL = "https://AperMusic.netlify.app/version.txt"
UPDATE_PAGE_URL = "https://AperMusic.netlify.app"


# ================================================================
# === CORRECTIF BUG : comparaison de version fiable ===
# ================================================================
def version_vers_tuple(v):
    """Convertit une chaîne de version ('2.10.1') en tuple d'entiers
    (2, 10, 1), pour permettre une comparaison NUMÉRIQUE correcte.
    Avant ce correctif, '2.9.0' était considéré comme "plus récent" que
    '2.10.0' par une simple comparaison de chaînes de caractères."""
    parties = []
    for morceau in str(v).strip().split("."):
        chiffres = "".join(c for c in morceau if c.isdigit())
        parties.append(int(chiffres) if chiffres else 0)
    return tuple(parties)


def est_version_plus_recente(distante, locale):
    """Retourne True uniquement si la version distante est numériquement
    supérieure à la version locale (et non simplement différente,
    comme le faisait le code précédent)."""
    try:
        return version_vers_tuple(distante) > version_vers_tuple(locale)
    except Exception:
        return False  # En cas de format de version inattendu, on n'alerte pas à tort

# ============================================================
# GESTION DES CHEMINS (compatible script .py ET .exe PyInstaller)
# ============================================================
def resource_path(relative_path):
    """
    Retourne le chemin absolu d'une ressource embarquée (icon.png, start.wav...),
    que le programme tourne en script normal ou compilé en .exe via PyInstaller
    (les fichiers ajoutés avec --add-data sont extraits dans sys._MEIPASS).
    """
    try:
        base_path = sys._MEIPASS
    except Exception:
        base_path = os.path.dirname(os.path.abspath(__file__))
    return os.path.join(base_path, relative_path)


def get_app_dir():
    """Dossier réel où se trouve l'exécutable (ou le script), utile pour
    chercher un dossier 'bin' portable contenant ffmpeg/ffplay à côté du .exe."""
    if getattr(sys, "frozen", False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.abspath(__file__))


def get_binary_path(name):
    """Méthode plus sécurisée pour trouver FFmpeg/FFplay.
    Ordre de recherche :
      1) dossier 'bin' à côté de l'exécutable (distribution portable)
      2) Snap (Linux)
      3) PATH système
    """
    exe_name = f"{name}.exe" if sys.platform == "win32" else name

    local_bin = os.path.join(get_app_dir(), "bin", exe_name)
    if os.path.exists(local_bin):
        return local_bin

    snap_path = os.environ.get('SNAP')
    if snap_path and os.path.exists(f"{snap_path}/usr/bin/{name}"):
        return f"{snap_path}/usr/bin/{name}"

    return shutil.which(name) or name


FFPLAY_BIN = get_binary_path("ffplay")
FFMPEG_BIN = get_binary_path("ffmpeg")


# ============================================================
# INSTALLATEUR GRAPHIQUE (affiché au premier lancement d'un .exe
# compilé en --onefile, pour rendre l'appli self-contained)
# ============================================================
def relaunch_detached(exe_path):
    """Relance exe_path dans un nouveau processus détaché, indépendant
    de l'instance actuelle."""
    env = os.environ.copy()
    env["AperMusic_RUNNING"] = "true"
    if sys.platform == "win32":
        DETACHED_PROCESS = 0x00000008
        subprocess.Popen([exe_path], env=env, creationflags=DETACHED_PROCESS, close_fds=True)
    else:
        subprocess.Popen([exe_path], env=env, start_new_session=True)


def _write_shortcut(target_exe, shortcut_path):
    """Crée un raccourci Windows (.lnk) via un script VBS temporaire."""
    if sys.platform != "win32":
        return
    try:
        vbs_content = (
            'Set oWS = WScript.CreateObject("WScript.Shell")\n'
            f'sLinkFile = "{shortcut_path}"\n'
            "Set oLink = oWS.CreateShortcut(sLinkFile)\n"
            f'oLink.TargetPath = "{target_exe}"\n'
            f'oLink.WorkingDirectory = "{os.path.dirname(target_exe)}"\n'
            f'oLink.IconLocation = "{target_exe}"\n'
            "oLink.Save\n"
        )
        vbs_path = os.path.join(os.environ.get("TEMP", "."), "_apermusic_shortcut.vbs")
        with open(vbs_path, "w") as f:
            f.write(vbs_content)
        subprocess.run(["cscript", "//nologo", vbs_path], check=False,
                        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        os.remove(vbs_path)
    except Exception as e:
        print(f"Impossible de créer le raccourci ({shortcut_path}) : {e}")


def create_desktop_shortcut(target_exe):
    if sys.platform != "win32":
        return
    desktop = os.path.join(os.path.expanduser("~"), "Desktop")
    if os.path.isdir(desktop):
        _write_shortcut(target_exe, os.path.join(desktop, "AperMusic.lnk"))


def create_startup_shortcut(target_exe):
    if sys.platform != "win32":
        return
    startup_dir = os.path.join(
        os.environ.get("APPDATA", ""), "Microsoft", "Windows", "Start Menu", "Programs", "Startup"
    )
    if os.path.isdir(startup_dir):
        _write_shortcut(target_exe, os.path.join(startup_dir, "AperMusic.lnk"))


def ffmpeg_disponible():
    """Vérifie si FFmpeg est réellement accessible (portable ou système),
    utilisé par l'installateur pour prévenir l'utilisateur si le
    téléchargement YouTube / la lecture risquent de ne pas fonctionner."""
    chemin = get_binary_path("ffmpeg")
    return os.path.exists(chemin) or shutil.which("ffmpeg") is not None


def copier_avec_progression(src, dst, callback=None, taille_bloc=1024 * 1024):
    """Copie un fichier par blocs de 1 Mo en rapportant une progression
    RÉELLE (basée sur les octets copiés), contrairement à une simple
    barre qui saute artificiellement à des pourcentages fixes."""
    taille_totale = os.path.getsize(src)
    copie = 0
    with open(src, "rb") as f_src, open(dst, "wb") as f_dst:
        while True:
            bloc = f_src.read(taille_bloc)
            if not bloc:
                break
            f_dst.write(bloc)
            copie += len(bloc)
            if callback and taille_totale:
                callback(copie / taille_totale)
    try:
        shutil.copystat(src, dst)
    except Exception:
        pass  # Pas grave si les métadonnées (dates...) ne peuvent pas être copiées


def est_installation_geree():
    """
    Vérifie que l'exécutable actuel tourne depuis un dossier d'installation
    généré par AperMusic (.../AperMusic/app/AperMusic.exe) et non en mode
    portable depuis un dossier quelconque de l'utilisateur (Bureau,
    Téléchargements...). Sert de garde-fou de sécurité avant toute
    désinstallation automatique, pour ne JAMAIS supprimer un dossier qui
    n'a pas été créé par l'installateur lui-même.
    """
    if not getattr(sys, "frozen", False):
        return False
    exe = os.path.abspath(sys.executable)
    parent = os.path.basename(os.path.dirname(exe))
    grandparent = os.path.basename(os.path.dirname(os.path.dirname(exe)))
    return parent == "app" and grandparent == "AperMusic"


def lancer_desinstallation_differee(install_dir):
    """Planifie la suppression du dossier d'installation APRÈS la fermeture
    de l'application (on ne peut pas supprimer son propre .exe en cours
    d'exécution). Utilise un petit script système détaché qui patiente
    quelques secondes puis nettoie le dossier et les raccourcis.
    IMPORTANT : ne touche jamais aux dossiers Musics/Playlists de
    l'utilisateur, qui vivent ailleurs (dans son dossier personnel)."""
    try:
        if sys.platform == "win32":
            bat_path = os.path.join(tempfile.gettempdir(), "_apermusic_uninstall.bat")
            desktop_lnk = os.path.join(os.path.expanduser("~"), "Desktop", "AperMusic.lnk")
            startup_lnk = os.path.join(
                os.environ.get("APPDATA", ""), "Microsoft", "Windows", "Start Menu", "Programs", "Startup", "AperMusic.lnk"
            )
            contenu = (
                "@echo off\r\n"
                "timeout /t 2 /nobreak > NUL\r\n"
                f'rmdir /s /q "{install_dir}"\r\n'
                f'del "{desktop_lnk}" 2>NUL\r\n'
                f'del "{startup_lnk}" 2>NUL\r\n'
                f'del "%~f0"\r\n'
            )
            with open(bat_path, "w") as f:
                f.write(contenu)
            subprocess.Popen(["cmd", "/c", "start", "/min", "", bat_path],
                              creationflags=subprocess.CREATE_NO_WINDOW, close_fds=True)
        else:
            sh_path = os.path.join(tempfile.gettempdir(), "_apermusic_uninstall.sh")
            contenu = f'#!/bin/bash\nsleep 2\nrm -rf "{install_dir}"\nrm -- "$0"\n'
            with open(sh_path, "w") as f:
                f.write(contenu)
            os.chmod(sh_path, 0o755)
            subprocess.Popen(["bash", sh_path], start_new_session=True,
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except Exception as e:
        print(f"Désinstallation différée impossible : {e}")


class InstallerWindow(ctk.CTk):
    """Assistant d'installation graphique CTk affiché au tout premier
    lancement du .exe. Permet de choisir le dossier d'installation, de
    créer un raccourci Bureau / démarrage automatique, ou de lancer
    AperMusic directement en mode portable sans rien installer."""

    def __init__(self, current_exe, default_install_root):
        super().__init__()
        self.current_exe = current_exe
        self.result = None            # "installed" / "portable" / None (annulé)
        self.installed_exe_path = None

        self.title("Installation - AperMusic")
        self.geometry("540x510")
        self.resizable(False, False)
        ctk.set_appearance_mode("System")

        try:
            icon_path = resource_path("icon.png")
            if os.path.exists(icon_path):
                self._icon_img = PhotoImage(file=icon_path)
                self.iconphoto(True, self._icon_img)
        except Exception:
            pass

        self.protocol("WM_DELETE_WINDOW", self.on_cancel)

        ctk.CTkLabel(self, text="🎵 AperMusic", font=("Segoe UI", 28, "bold"),
                     text_color=("#9333ea", "#d8b4fe")).pack(pady=(30, 4))
        ctk.CTkLabel(self, text="Assistant d'installation", font=("Segoe UI", 14),
                     text_color=("#4b5563", "#9ca3af")).pack(pady=(0, 15))

        # === NOUVELLE FONCTIONNALITÉ : détection FFmpeg dans l'installateur ===
        # Prévient l'utilisateur si FFmpeg est introuvable, AVANT qu'il ne
        # découvre plus tard que le téléchargement YouTube ne fonctionne pas.
        if ffmpeg_disponible():
            statut_ffmpeg, couleur_ffmpeg = "✅ FFmpeg détecté sur ce système", ("#06b6d4", "#22d3ee")
        else:
            statut_ffmpeg = "⚠️ FFmpeg introuvable : le téléchargement YouTube et la lecture audio pourraient ne pas fonctionner."
            couleur_ffmpeg = ("#b45309", "#fbbf24")
        ctk.CTkLabel(self, text=statut_ffmpeg, font=("Segoe UI", 11), text_color=couleur_ffmpeg,
                     wraplength=460, justify="left").pack(padx=45, pady=(0, 15))

        ctk.CTkLabel(self, text="Dossier d'installation :", font=("Segoe UI", 13, "bold")).pack(anchor="w", padx=45)
        path_frame = ctk.CTkFrame(self, fg_color="transparent")
        path_frame.pack(fill="x", padx=45, pady=(6, 18))
        self.ent_path = ctk.CTkEntry(path_frame, height=38, corner_radius=8)
        self.ent_path.insert(0, os.path.join(default_install_root, "app"))
        self.ent_path.pack(side="left", fill="x", expand=True, padx=(0, 8))
        ctk.CTkButton(path_frame, text="Parcourir", width=90, height=38, corner_radius=8,
                      fg_color=("#e4e4e7", "#17141f"), text_color=("#111111", "#ffffff"),
                      hover_color=("#d4d4d8", "#221f2e"), command=self.browse).pack(side="left")

        self.var_shortcut = tk.BooleanVar(value=True)
        ctk.CTkCheckBox(self, text="Créer un raccourci sur le Bureau",
                        variable=self.var_shortcut, font=("Segoe UI", 12)).pack(anchor="w", padx=45, pady=(0, 10))

        self.var_autostart = tk.BooleanVar(value=False)
        ctk.CTkCheckBox(self, text="Lancer AperMusic au démarrage de Windows",
                        variable=self.var_autostart, font=("Segoe UI", 12)).pack(anchor="w", padx=45, pady=(0, 25))

        self.progress = ctk.CTkProgressBar(self, height=14, progress_color="#a855f7")
        self.progress.set(0)
        self.progress.pack(fill="x", padx=45, pady=(0, 8))
        self.lbl_status = ctk.CTkLabel(self, text="", font=("Segoe UI", 11),
                                        text_color=("#4b5563", "#9ca3af"))
        self.lbl_status.pack()

        btn_frame = ctk.CTkFrame(self, fg_color="transparent")
        btn_frame.pack(pady=28)
        self.btn_install = ctk.CTkButton(
            btn_frame, text="Installer", width=160, height=44, font=("Segoe UI", 14, "bold"),
            fg_color="#a855f7", hover_color="#9333ea", corner_radius=10, command=self.start_install
        )
        self.btn_install.grid(row=0, column=0, padx=8)
        ctk.CTkButton(
            btn_frame, text="Essayer sans installer", width=180, height=44, corner_radius=10,
            fg_color=("#e4e4e7", "#17141f"), text_color=("#111111", "#ffffff"),
            hover_color=("#d4d4d8", "#221f2e"), command=self.on_portable
        ).grid(row=0, column=1, padx=8)

    def browse(self):
        d = filedialog.askdirectory(title="Choisir le dossier d'installation", parent=self)
        if d:
            self.ent_path.delete(0, "end")
            self.ent_path.insert(0, os.path.join(d, "AperMusic"))

    def on_cancel(self):
        self.result = None
        self.destroy()

    def on_portable(self):
        self.result = "portable"
        self.destroy()

    def start_install(self):
        install_dir = self.ent_path.get().strip()
        if not install_dir:
            messagebox.showerror("Erreur", "Veuillez choisir un dossier d'installation.", parent=self)
            return
        self.btn_install.configure(state="disabled", text="Installation...")
        threading.Thread(target=self._do_install, args=(install_dir,), daemon=True).start()

    def _do_install(self, install_dir):
        try:
            self.after(0, lambda: self.lbl_status.configure(text="Copie de l'application..."))
            os.makedirs(install_dir, exist_ok=True)

            installed_exe = os.path.join(install_dir, os.path.basename(self.current_exe))

            # === NOUVELLE FONCTIONNALITÉ : progression réelle (octets copiés) ===
            # La copie du .exe (potentiellement volumineux) occupe 10% -> 70%
            # de la barre globale, avec un pourcentage fidèle à l'avancement réel.
            def progres_copie(ratio):
                self.after(0, lambda: self.progress.set(0.10 + ratio * 0.60))

            self.after(0, lambda: self.progress.set(0.10))
            copier_avec_progression(self.current_exe, installed_exe, progres_copie)
            self.after(0, lambda: self.progress.set(0.75))

            # Copie aussi un éventuel dossier "bin" (ffmpeg/ffplay portables)
            # présent à côté du .exe d'origine, pour rester 100% autonome.
            src_bin = os.path.join(os.path.dirname(self.current_exe), "bin")
            if os.path.isdir(src_bin):
                self.after(0, lambda: self.lbl_status.configure(text="Copie de FFmpeg..."))
                shutil.copytree(src_bin, os.path.join(install_dir, "bin"), dirs_exist_ok=True)
            self.after(0, lambda: self.progress.set(0.85))

            if self.var_shortcut.get():
                self.after(0, lambda: self.lbl_status.configure(text="Création du raccourci Bureau..."))
                create_desktop_shortcut(installed_exe)
            self.after(0, lambda: self.progress.set(0.92))

            if self.var_autostart.get():
                self.after(0, lambda: self.lbl_status.configure(text="Configuration du démarrage automatique..."))
                create_startup_shortcut(installed_exe)

            self.after(0, lambda: self.progress.set(1.0))
            self.after(0, lambda: self.lbl_status.configure(text="Installation terminée !"))
            self.installed_exe_path = installed_exe
            time.sleep(0.6)
            self.result = "installed"
            self.after(0, self.destroy)
        except Exception as e:
            err = str(e)
            self.after(0, lambda: messagebox.showerror("Erreur d'installation", f"Impossible d'installer :\n{err}", parent=self))
            self.after(0, lambda: self.btn_install.configure(state="normal", text="Installer"))


def ensure_installed():
    """
    Sur un build PyInstaller --onefile, garantit que l'application tourne
    depuis un dossier d'installation stable, via un petit assistant
    graphique CTk affiché au tout premier lancement.

    - Si l'appli tourne déjà depuis son dossier d'installation : rien à faire.
    - Si elle est déjà installée mais que ce .exe est plus récent : mise à
      jour silencieuse, puis relance depuis le dossier d'installation.
    - Sinon (premier lancement) : affiche l'assistant graphique. L'utilisateur
      choisit d'installer (copie vers un dossier stable + raccourcis) ou de
      lancer l'appli directement en mode portable.
    """
    if not getattr(sys, "frozen", False):
        return  # Mode script classique (python AperMusic.py) : rien à faire

    current_exe = os.path.abspath(sys.executable)
    exe_name = os.path.basename(current_exe)

    if sys.platform == "win32":
        default_install_root = os.path.join(os.environ.get("LOCALAPPDATA", os.path.expanduser("~")), "AperMusic")
    elif sys.platform == "darwin":
        default_install_root = os.path.join(os.path.expanduser("~"), "Library", "Application Support", "AperMusic")
    else:
        default_install_root = os.path.join(os.path.expanduser("~"), ".local", "share", "AperMusic")

    default_installed_exe = os.path.join(default_install_root, "app", exe_name)

    # Cas 1 : on tourne déjà depuis le dossier d'installation par défaut
    if os.path.normcase(current_exe) == os.path.normcase(default_installed_exe):
        return

    # Cas 2 : déjà installé auparavant -> mise à jour silencieuse si besoin, puis relance
    if os.path.exists(default_installed_exe):
        try:
            if os.path.getmtime(current_exe) > os.path.getmtime(default_installed_exe):
                shutil.copy2(current_exe, default_installed_exe)
            relaunch_detached(default_installed_exe)
            sys.exit(0)
        except Exception as e:
            print(f"Redirection vers l'installation existante impossible : {e}")
            return  # on continue en mode portable avec l'exe actuel

    # Cas 3 : premier lancement -> assistant d'installation graphique
    try:
        installer = InstallerWindow(current_exe, default_install_root)
        installer.mainloop()
    except Exception as e:
        print(f"Assistant d'installation indisponible, lancement en mode portable : {e}")
        return

    if installer.result == "installed" and installer.installed_exe_path:
        try:
            relaunch_detached(installer.installed_exe_path)
        except Exception as e:
            print(f"Relance après installation impossible : {e}")
        sys.exit(0)
    elif installer.result == "portable":
        return  # l'utilisateur a choisi de continuer sans installer
    else:
        sys.exit(0)  # fenêtre fermée / installation annulée -> on quitte


# ============================================================
# === NOUVELLE FONCTIONNALITÉ : Extraction des métadonnées ID3 ===
# ============================================================
def _extraire_pochette(path, audio_brut):
    """Récupère la pochette d'album (bytes JPEG/PNG) quel que soit le
    format, chaque conteneur ayant sa propre convention de tag :
    MP3 (APIC), FLAC/OGG (pictures), MP4/M4A (covr)."""
    try:
        if path.lower().endswith(".mp3") and audio_brut.tags:
            for cle in audio_brut.tags.keys():
                if cle.startswith("APIC"):
                    return audio_brut.tags[cle].data
        elif path.lower().endswith(".flac") and getattr(audio_brut, "pictures", None):
            return audio_brut.pictures[0].data
        elif path.lower().endswith((".ogg", ".oga")) and audio_brut.tags:
            # Vorbis stocke la pochette encodée en base64 dans un champ texte
            import base64
            from mutagen.flac import Picture
            for champ in ("metadata_block_picture", "coverart"):
                valeurs = audio_brut.tags.get(champ)
                if valeurs:
                    return Picture(base64.b64decode(valeurs[0])).data
        elif path.lower().endswith((".m4a", ".aac")) and audio_brut.tags:
            covr = audio_brut.tags.get("covr")
            if covr:
                return bytes(covr[0])
    except Exception:
        pass
    return None


def get_track_metadata(path):
    """
    === NOUVELLE FONCTIONNALITÉ (4.0) : lecture multi-format ===
    Extrait les métadonnées (titre, artiste, album, durée, pochette)
    d'un fichier audio via l'API générique 'easy' de mutagen, qui
    normalise les noms de tags entre formats (mp3, flac, ogg, m4a...).

    === CORRECTIF BUG : durée WAV toujours à 0 ===
    L'ancien code forçait tout fichier non-MP3 (donc les WAV) à travers
    le décodeur mutagen.mp3.MP3, qui ne sait lire QUE des MP3 : sur un
    WAV cela levait systématiquement une exception silencieuse et la
    durée retombait à 0.0 (barre de progression et minuteur faussés).
    mutagen.File() détecte désormais le VRAI format et sait lire la
    durée d'un WAV (via son en-tête RIFF) comme de n'importe quel autre
    format supporté.

    Retourne toujours un dictionnaire complet (avec des valeurs par
    défaut) afin de ne jamais faire planter l'interface, même en cas de
    fichier corrompu ou de tags manquants.
    """
    meta = {
        "title": os.path.splitext(os.path.basename(path))[0],
        "artist": "",
        "album": "",
        "duration": 0.0,
        "cover": None,  # bytes bruts de l'image (JPEG/PNG) ou None
    }
    try:
        audio_easy = mutagen.File(path, easy=True)
        if audio_easy is not None:
            if audio_easy.info is not None:
                meta["duration"] = float(getattr(audio_easy.info, "length", 0.0) or 0.0)
            if audio_easy.tags:
                if audio_easy.tags.get("title"):
                    meta["title"] = str(audio_easy.tags["title"][0])
                if audio_easy.tags.get("artist"):
                    meta["artist"] = str(audio_easy.tags["artist"][0])
                if audio_easy.tags.get("album"):
                    meta["album"] = str(audio_easy.tags["album"][0])
        # La pochette n'est pas exposée par l'API 'easy' : on relit le
        # fichier en mode complet (rapide, mutagen ne redécode pas
        # l'audio) uniquement pour ce champ.
        audio_brut = mutagen.File(path)
        if audio_brut is not None:
            meta["cover"] = _extraire_pochette(path, audio_brut)
    except Exception as e:
        print(f"Erreur lecture métadonnées ({path}) : {e}")
    return meta


# ============================================================
# === NOUVELLE FONCTIONNALITÉ (3.0) : Normalisation du volume ===
# ============================================================
def analyser_volume_moyen(path):
    """
    Analyse le volume moyen (en dB) d'un fichier audio via le filtre
    'volumedetect' de FFmpeg (aucune dépendance Python supplémentaire).
    Retourne le mean_volume en dB (négatif, ex: -18.4) ou None en cas
    d'échec. Le résultat est destiné à être mis en cache sur disque,
    l'analyse étant relativement coûteuse (elle décode tout le fichier).
    """
    try:
        commande = [FFMPEG_BIN, "-i", path, "-af", "volumedetect", "-f", "null", os.devnull if sys.platform != "win32" else "NUL"]
        creationflags = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
        resultat = subprocess.run(
            commande, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
            timeout=60, creationflags=creationflags
        )
        sortie = resultat.stderr.decode("utf-8", errors="ignore")
        m = re.search(r"mean_volume:\s*(-?\d+(?:\.\d+)?)\s*dB", sortie)
        if m:
            return float(m.group(1))
    except Exception as e:
        print(f"Erreur analyse volume ({path}) : {e}")
    return None


def construire_filtres_audio(eq_bands=None, normalisation_gain_db=0.0, fade_in_s=0.0,
                              fade_out_s=0.0, duree_totale=0.0, start_sec=0.0):
    """
    === NOUVELLE FONCTIONNALITÉ (3.0) : Égaliseur + Fade in/out + Normalisation ===
    Construit la chaîne de filtres audio FFmpeg (-af) passée à ffplay, en
    combinant :
      - un égaliseur graphique 5 bandes (eq_bands = [g60, g230, g910, g3600, g14000] en dB)
      - un gain de normalisation de volume (ReplayGain simplifié)
      - un fondu d'entrée / de sortie, calculé pour tomber pile en fin de
        morceau (utile pour l'enchaînement en fondu-croisé entre pistes)

    ffplay accepte nativement '-af', ce qui permet d'obtenir ces effets
    SANS dépendance audio supplémentaire (pas de pydub/vlc requis).
    Les fades sont "statiques" (calculés une fois à partir de la durée
    connue du morceau) car ffplay ne permet pas de modifier un filtre en
    cours de lecture ; pour ajuster l'EQ en direct, on relance ffplay à
    la même position (voir redemarrer_a_la_position_courante).
    """
    filtres = []

    if eq_bands and any(abs(g) > 0.01 for g in eq_bands):
        frequences = [60, 230, 910, 3600, 14000]
        for freq, gain in zip(frequences, eq_bands):
            if abs(gain) > 0.01:
                filtres.append(f"equalizer=f={freq}:width_type=o:width=2:g={gain:.1f}")

    if abs(normalisation_gain_db) > 0.01:
        filtres.append(f"volume={normalisation_gain_db:.1f}dB")

    if fade_in_s and fade_in_s > 0:
        # Le fade-in démarre au tout début de la LECTURE (donc seulement
        # pertinent si on repart de start_sec == 0).
        if start_sec <= 0.01:
            filtres.append(f"afade=t=in:st=0:d={fade_in_s:.1f}")

    if fade_out_s and fade_out_s > 0 and duree_totale > fade_out_s:
        debut_fade = max(0.0, duree_totale - fade_out_s)
        filtres.append(f"afade=t=out:st={debut_fade:.1f}:d={fade_out_s:.1f}")

    return ",".join(filtres) if filtres else None


# ============================================================
# === NOUVELLE FONCTIONNALITÉ (3.0) : Paroles synchronisées (LRC) ===
# ============================================================
def parser_lrc(texte_lrc):
    """Transforme un texte au format .lrc ('[mm:ss.xx] parole') en une
    liste triée de tuples (timestamp_secondes, ligne). Ignore les lignes
    de métadonnées ([ar:...], [ti:...], etc.)."""
    lignes = []
    motif = re.compile(r"\[(\d{1,2}):(\d{2})(?:\.(\d{1,2}))?\]")
    for ligne in texte_lrc.splitlines():
        correspondances = list(motif.finditer(ligne))
        if not correspondances:
            continue
        texte = motif.sub("", ligne).strip()
        for m in correspondances:
            minutes, secondes = int(m.group(1)), int(m.group(2))
            centiemes = int(m.group(3) or 0)
            timestamp = minutes * 60 + secondes + centiemes / 100.0
            lignes.append((timestamp, texte))
    lignes.sort(key=lambda x: x[0])
    return lignes


def telecharger_paroles(artiste, titre, duree=0):
    """
    Récupère des paroles synchronisées via l'API publique et gratuite
    lrclib.net (aucune clé requise). Retourne une liste (timestamp, ligne)
    si des paroles synchronisées existent, sinon None.
    Échoue silencieusement (pas de connexion, morceau introuvable...) :
    les paroles sont une fonctionnalité "bonus", jamais bloquante.
    """
    try:
        params = urllib.parse.urlencode({"track_name": titre, "artist_name": artiste})
        url = f"https://lrclib.net/api/search?{params}"
        req = urllib.request.Request(url, headers={"User-Agent": "AperMusic/3.0"})
        with urllib.request.urlopen(req, timeout=6) as resp:
            resultats = json.loads(resp.read().decode("utf-8"))
        if not resultats:
            return None
        # On privilégie le résultat dont la durée colle le mieux au morceau
        meilleur = resultats[0]
        if duree:
            meilleur = min(resultats, key=lambda r: abs(r.get("duration", 0) - duree))
        synced = meilleur.get("syncedLyrics")
        if synced:
            return parser_lrc(synced)
        plain = meilleur.get("plainLyrics")
        if plain:
            return [(0.0, l) for l in plain.splitlines() if l.strip()]
    except Exception as e:
        print(f"Paroles indisponibles ({artiste} - {titre}) : {e}")
    return None


LANGUAGES = {
    "Français": {
        "player": "Lecteur", "search": "Télécharger", "lib": "Bibliothèque", "playlists": "Playlists", "settings": "Paramètres",
        "theme": "Mode d'apparence", "lang": "Langue", "vol": "Volume par défaut", "cache": "Vider le cache",
        "scan": "Scan complet Home", "add_p": "Ajouter à la Playlist", "title_none": "Aucun titre sélectionné",
        "create_p": "Nouveau dossier", "refresh": "Actualiser", "copy_success": "Fichier copié dans le dossier !",
        "fav_success": "Ajouté aux Favoris !", "fav_del": "Retiré des Favoris !", "fav_err": "Aucun titre en cours de lecture.",
        "update_title": "Mise à jour disponible", "update_msg": "Une nouvelle version ({}) est disponible !",
        "search_holder": "Rechercher dans votre bibliothèque...", "confirm_del": "Voulez-vous vraiment supprimer ce morceau ?",
        "mini_mode": "Mode Mini",
        "queue": "File d'attente", "add_queue": "Ajouter à la file", "clear_queue": "Vider la file",
        "queue_empty": "La file d'attente est vide.", "added_queue_msg": "Ajouté à la file d'attente !",
        "update_download": "Télécharger et installer", "update_open_page": "Ouvrir la page de téléchargement",
        "update_later": "Plus tard", "update_skip": "Ignorer cette version",
        "up_to_date_msg": "AperMusic est à jour (v{}).", "check_update": "Vérifier les mises à jour",
        "confirm_uninstall": "Voulez-vous vraiment désinstaller AperMusic ? Vos musiques et playlists ne seront pas supprimées.",
        "uninstall_btn": "Désinstaller AperMusic", "uninstall_msg": "AperMusic va se fermer et se désinstaller.",
        "sort_label": "Trier par", "sort_name": "Nom", "sort_artist": "Artiste", "sort_album": "Album",
        "sort_duration": "Durée", "sort_date": "Date d'ajout",
        "sleep_timer": "Minuteur de veille", "sleep_off": "Désactivé", "sleep_end_track": "Fin du morceau",
        "sleep_active_msg": "Lecture arrêtée automatiquement (minuteur de veille).",
        "confirm_del_playlist": "Supprimer cette playlist et toutes ses musiques ?", "songs_count": "{} morceau(x)",
        "history": "Historique", "stats_total_plays": "Lectures totales", "stats_total_time": "Temps d'écoute",
        "stats_unique": "Morceaux distincts", "stats_top": "Top 5 des plus écoutés",
        "clear_history": "Effacer l'historique", "history_empty": "Aucun historique pour le moment.",
        "equalizer": "Égaliseur", "eq_reset": "Réinitialiser",
        "crossfade": "Fondu-enchaîné (secondes)", "fade_inout": "Fondu entrée/sortie (secondes)",
        "normalize_vol": "Normaliser le volume entre les morceaux",
        "lyrics": "Paroles", "lyrics_loading": "Recherche des paroles...", "lyrics_none": "Aucune parole trouvée pour ce morceau.",
        "import_files": "Importer des fichiers", "drop_hint": "Glissez des fichiers MP3/WAV ici pour les importer",
        "shortcuts_title": "Raccourcis clavier", "shortcuts_hint": "Espace : Lecture/Pause · ← →: Reculer/Avancer 5s · ↑ ↓ : Volume · N/P : Suivant/Précédent · F : Favori · M : Muet · Ctrl+F : Rechercher",
        "sort_asc": "Croissant", "sort_desc": "Décroissant"
    },
    "English": {
        "player": "Player", "search": "Download", "lib": "Library", "playlists": "Playlists", "settings": "Settings",
        "theme": "Appearance Mode", "lang": "Language", "vol": "Default Volume", "cache": "Clear Cache",
        "scan": "Deep Scan Home", "add_p": "Add to Playlist", "title_none": "No track selected",
        "create_p": "New Folder", "refresh": "Refresh", "copy_success": "File copied to folder!",
        "fav_success": "Added to Favorites!", "fav_del": "Removed from Favorites!", "fav_err": "No track is playing.",
        "update_title": "Update Available", "update_msg": "A new version ({}) is available!",
        "search_holder": "Search in library...", "confirm_del": "Permanently delete this song?",
        "mini_mode": "Mini Mode",
        "queue": "Queue", "add_queue": "Add to queue", "clear_queue": "Clear queue",
        "queue_empty": "The queue is empty.", "added_queue_msg": "Added to queue!",
        "update_download": "Download and install", "update_open_page": "Open download page",
        "update_later": "Later", "update_skip": "Skip this version",
        "up_to_date_msg": "AperMusic is up to date (v{}).", "check_update": "Check for updates",
        "confirm_uninstall": "Really uninstall AperMusic? Your music and playlists will not be deleted.",
        "uninstall_btn": "Uninstall AperMusic", "uninstall_msg": "AperMusic will now close and uninstall.",
        "sort_label": "Sort by", "sort_name": "Name", "sort_artist": "Artist", "sort_album": "Album",
        "sort_duration": "Duration", "sort_date": "Date added",
        "sleep_timer": "Sleep Timer", "sleep_off": "Off", "sleep_end_track": "End of track",
        "sleep_active_msg": "Playback stopped automatically (sleep timer).",
        "confirm_del_playlist": "Delete this playlist and all its songs?", "songs_count": "{} song(s)",
        "history": "History", "stats_total_plays": "Total plays", "stats_total_time": "Listening time",
        "stats_unique": "Unique tracks", "stats_top": "Top 5 most played",
        "clear_history": "Clear history", "history_empty": "No listening history yet.",
        "equalizer": "Equalizer", "eq_reset": "Reset",
        "crossfade": "Crossfade (seconds)", "fade_inout": "Fade in/out (seconds)",
        "normalize_vol": "Normalize volume between tracks",
        "lyrics": "Lyrics", "lyrics_loading": "Looking up lyrics...", "lyrics_none": "No lyrics found for this track.",
        "import_files": "Import files", "drop_hint": "Drop MP3/WAV files here to import them",
        "shortcuts_title": "Keyboard shortcuts", "shortcuts_hint": "Space: Play/Pause · ← →: Seek 5s · ↑ ↓: Volume · N/P: Next/Prev · F: Favorite · M: Mute · Ctrl+F: Search",
        "sort_asc": "Ascending", "sort_desc": "Descending"
    },
    "Español": {
        "player": "Reproductor", "search": "Descargar", "lib": "Biblioteca", "playlists": "Listas", "settings": "Ajustes",
        "theme": "Tema", "lang": "Idioma", "vol": "Volumen", "cache": "Borrar Caché", "scan": "Escanear Inicio",
        "add_p": "Añadir a Lista", "title_none": "Ningún título", "create_p": "Nueva Lista", "refresh": "Actualizar",
        "copy_success": "¡Archivo copiado!", "fav_success": "¡A Favoritos!", "fav_del": "¡Eliminado de Favoritos!",
        "fav_err": "Ninguna pista sonando.", "update_title": "Actualización", "update_msg": "¡Nueva versión ({}) disponible!",
        "search_holder": "Buscar...", "confirm_del": "¿Eliminar esta canción?",
        "mini_mode": "Modo Mini",
        "queue": "Cola", "add_queue": "Añadir a la cola", "clear_queue": "Vaciar cola",
        "queue_empty": "La cola está vacía.", "added_queue_msg": "¡Añadido a la cola!"
    },
    "Italiano": {
        "player": "Lettore", "search": "Scarica", "lib": "Libreria", "playlists": "Playlist", "settings": "Impostazioni",
        "theme": "Tema", "lang": "Lingua", "vol": "Volume", "cache": "Svuota Cache", "scan": "Scansiona Home",
        "add_p": "Aggiungi a Playlist", "title_none": "Nessun brano", "create_p": "Nuova Playlist", "refresh": "Aggiorna",
        "copy_success": "Copiato!", "fav_success": "Nei Preferiti!", "fav_del": "Rimosso dai Preferiti!",
        "fav_err": "Nessun brano in riproduzione.", "update_title": "Aggiornamento", "update_msg": "Nuova versione ({}) disponible!",
        "search_holder": "Cerca...", "confirm_del": "Eliminare questo brano?",
        "mini_mode": "Modalità Mini",
        "queue": "Coda", "add_queue": "Aggiungi alla coda", "clear_queue": "Svuota coda",
        "queue_empty": "La coda è vuota.", "added_queue_msg": "Aggiunto alla coda!"
    },
    "Deutsch": {
        "player": "Spieler", "search": "Herunterladen", "lib": "Bibliothek", "playlists": "Listen", "settings": "Einstellungen",
        "theme": "Thema", "lang": "Sprache", "vol": "Lautstärke", "cache": "Cache leeren", "scan": "Home Scannen",
        "add_p": "Zur Playlist", "title_none": "Kein Titel", "create_p": "Neue Playlist", "refresh": "Aktualisieren",
        "copy_success": "Kopiert!", "fav_success": "Zu Favoriten!", "fav_del": "Aus Favoriten entfernt!",
        "fav_err": "Kein Titel wird abgespielt.", "update_title": "Update", "update_msg": "Neue Version ({}) verfügbar!",
        "search_holder": "Suchen...", "confirm_del": "Diesen Song löschen?",
        "mini_mode": "Mini-Modus",
        "queue": "Warteschlange", "add_queue": "Zur Warteschlange", "clear_queue": "Warteschlange leeren",
        "queue_empty": "Die Warteschlange ist leer.", "added_queue_msg": "Zur Warteschlange hinzugefügt!"
    },
    "Português": {
        "player": "Reprodutor", "search": "Baixar", "lib": "Biblioteca", "playlists": "Listas", "settings": "Configurações",
        "theme": "Tema", "lang": "Idioma", "vol": "Volume", "cache": "Limpar Cache", "scan": "Escanear Home",
        "add_p": "Adicionar", "title_none": "Nenhuma faixa", "create_p": "Nova Lista", "refresh": "Atualizar",
        "copy_success": "Arquivo copiado!", "fav_success": "Aos Favoritos!", "fav_del": "Removido dos Favoritos!",
        "fav_err": "Nenhuma faixa em reprodução.", "update_title": "Atualização", "update_msg": "Nova versão ({}) disponível!",
        "search_holder": "Buscar...", "confirm_del": "Excluir esta música?",
        "mini_mode": "Modo Mini",
        "queue": "Fila", "add_queue": "Adicionar à fila", "clear_queue": "Limpar fila",
        "queue_empty": "A fila está vazia.", "added_queue_msg": "Adicionado à fila!"
    },
    "Nederlands": {
        "player": "Speler", "search": "Downloaden", "lib": "Bibliotheek", "playlists": "Lijsten", "settings": "Instellingen",
        "theme": "Thema", "lang": "Taal", "vol": "Volume", "cache": "Cache wissen", "scan": "Scan Home",
        "add_p": "Aan lijst toevoegen", "title_none": "Geen titel", "create_p": "Nieuwe lijst", "refresh": "Vernieuwen",
        "copy_success": "Gekopieerd!", "fav_success": "Bij Favorieten!", "fav_del": "Uit Favorieten verwijderd!",
        "fav_err": "Geen nummer speelt.", "update_title": "Update", "update_msg": "Nieuwe versie ({}) beschikbaar!",
        "search_holder": "Zoeken...", "confirm_del": "Dit nummer verwijderen?",
        "mini_mode": "Mini-modus",
        "queue": "Wachtrij", "add_queue": "Aan wachtrij toevoegen", "clear_queue": "Wachtrij leegmaken",
        "queue_empty": "De wachtrij is leeg.", "added_queue_msg": "Toegevoegd aan wachtrij!"
    }
}


# ================================================================
# === CORRECTIF BUG : accès sécurisé aux traductions (T_dict) ===
# ================================================================
def T_dict(lang_name):
    """
    Retourne le dictionnaire de traductions pour la langue demandée, en
    complétant automatiquement toute clé manquante avec la version
    anglaise. Sans cette protection, l'ajout d'un nouveau texte
    (ex: file d'attente) dans une seule langue suffirait à faire planter
    l'appli (KeyError) dès qu'un utilisateur d'une AUTRE langue ouvrirait
    l'écran concerné. C'est un filet de sécurité, pas un remplacement du
    travail de traduction : on continue de renseigner toutes les langues.
    """
    base = dict(LANGUAGES.get("English", {}))
    base.update(LANGUAGES.get(lang_name, {}))
    return base


# === NOUVELLE FONCTIONNALITÉ (3.0) : classe de base conditionnelle pour le drag & drop ===
# customtkinter (ctk.CTk) et tkinterdnd2 (TkinterDnD.Tk) sont tous deux des
# remplacements de tk.Tk. Ce mixin permet de bénéficier des DEUX quand
# tkinterdnd2 est installé, sans jamais faire planter l'appli s'il ne l'est pas.
if DND_DISPONIBLE:
    class _BaseFenetre(ctk.CTk, TkinterDnD.DnDWrapper):
        def __init__(self, *args, **kwargs):
            ctk.CTk.__init__(self, *args, **kwargs)
            self.TkdndVersion = TkinterDnD._require(self)
else:
    _BaseFenetre = ctk.CTk


class AperMusic(_BaseFenetre):
    def __init__(self, override_dir=None):
        super().__init__()
        self.title("AperMusic")
        self.geometry("1150x760")

        # Icône de fenêtre (fonctionne aussi bien en script qu'en .exe compilé)
        try:
            icon_path = resource_path("icon.png")
            if os.path.exists(icon_path):
                self._icon_img = PhotoImage(file=icon_path)  # garder une référence !
                self.iconphoto(True, self._icon_img)
        except Exception as e:
            print(f"Impossible de charger l'icône : {e}")

        self.base_dir = override_dir if override_dir else os.path.dirname(os.path.abspath(__file__))
        self.path_settings = os.path.join(self.base_dir, "Settings.json")
        self.path_musics = os.path.join(self.base_dir, "Musics")
        self.path_playlists = os.path.join(self.base_dir, "Playlists")
        self.path_favorites = os.path.join(self.path_playlists, "Favorites")
        # === NOUVELLE FONCTIONNALITÉ (4.0) : historique / stats / paroles / cache ===
        self.path_history = os.path.join(self.base_dir, "History.json")
        self.path_stats = os.path.join(self.base_dir, "Stats.json")
        self.path_volume_cache = os.path.join(self.base_dir, "VolumeCache.json")
        self.path_lyrics_cache = os.path.join(self.base_dir, "LyricsCache")

        for d in [self.path_musics, self.path_playlists, self.path_favorites, self.path_lyrics_cache]:
            os.makedirs(d, exist_ok=True)
        self.load_config()
        self.process_ffplay = None
        self.temps_debut_lecture = 0
        self.temps_cumule = 0
        self.position_reelle = 0
        self.duree_totale = 0
        self.mode_temps_restant = False
        self.shuffle_actif = False
        self.repeat_mode = 0
        self.mini_window = None  # Référence vers la fenêtre secondaire popup

        # === NOUVELLE FONCTIONNALITÉ : Métadonnées ID3 ===
        self.metadata_cache = {}   # {chemin_fichier: dict metadata}, évite de relire le disque à chaque fois
        self.pochette_img_ref = None  # garde une référence CTkImage active (évite le garbage collector)

        # === NOUVELLE FONCTIONNALITÉ : File d'attente (Queue) ===
        self.queue = []  # Liste de chemins de fichiers en attente de lecture
        # === CORRECTIF BUG : lecture "hors contexte" (voir chemin_courant) ===
        self.chemin_hors_contexte = None

        # === NOUVELLE FONCTIONNALITÉ (4.0) : normalisation de volume (cache disque) ===
        # Analyser le volume moyen d'un morceau (filtre FFmpeg volumedetect)
        # décode tout le fichier : c'est trop lent pour le faire à chaque
        # lecture. Le résultat est mis en cache sur disque, indexé par
        # taille+date de modification du fichier (détecte un remplacement).
        self._volume_cache = {}
        self._normalizing_in_progress = set()
        if os.path.exists(self.path_volume_cache):
            try:
                with open(self.path_volume_cache, "r") as f:
                    self._volume_cache = json.load(f)
            except Exception:
                self._volume_cache = {}

        # === NOUVELLE FONCTIONNALITÉ (4.0) : redémarrage audio différé ===
        # ffplay ne permet pas de changer un filtre -af une fois lancé :
        # tout réglage modifié EN COURS DE LECTURE (volume, égaliseur,
        # normalisation...) redémarre le flux à la même position. On
        # regroupe (debounce) les changements rapprochés pour éviter de
        # redémarrer à chaque pixel glissé sur un curseur.
        self._redemarrage_job = None
        self._crossfade_declenche = False

        # === NOUVELLE FONCTIONNALITÉ (4.0) : minuteur de veille ===
        self.sleep_timer_job = None
        self.sleep_timer_end_ts = None
        self.sleep_timer_mode = None  # None / minutes (int) / "end_track"

        # === NOUVELLE FONCTIONNALITÉ (4.0) : paroles synchronisées ===
        self.lyrics_actuelles = None      # liste (timestamp, ligne) du morceau en cours
        self.lyrics_chemin_charge = None  # chemin pour lequel lyrics_actuelles est valide
        self.lyrics_visible = False

        # === NOUVELLE FONCTIONNALITÉ (4.0) : historique + statistiques d'écoute ===
        self.historique = []
        if os.path.exists(self.path_history):
            try:
                with open(self.path_history, "r", encoding="utf-8") as f:
                    self.historique = json.load(f)
            except Exception:
                self.historique = []
        self.stats = {"plays": {}, "total_seconds": 0.0}
        if os.path.exists(self.path_stats):
            try:
                with open(self.path_stats, "r", encoding="utf-8") as f:
                    self.stats = json.load(f)
                self.stats.setdefault("plays", {})
                self.stats.setdefault("total_seconds", 0.0)
            except Exception:
                self.stats = {"plays": {}, "total_seconds": 0.0}
        self._temps_ecoute_comptabilise = 0.0  # position à partir de laquelle comptabiliser le temps d'écoute

        # === NOUVELLE FONCTIONNALITÉ (4.0) : mode radio (lecture infinie) ===
        self.radio_mode_actif = False

        # === NOUVELLE FONCTIONNALITÉ (4.0) : icône dans la zone de notification ===
        self._tray_icon = None
        self._tray_thread = None

        start_wav = resource_path('start.wav')
        if os.path.exists(start_wav):
            self.execution_ffplay(start_wav)

        self.playlist_full = []
        self.playlist_display = []
        self.index_actuel = -1
        self.en_lecture = False
        self.setup_ui()

        # === CORRECTIF BUG (fonctionnalité manquante) : glisser-déposer ===
        # tkinterdnd2 était importé (DND_FILES) et le mixin _BaseFenetre
        # préparait bien la fenêtre pour le drag & drop, mais aucun widget
        # n'était jamais réellement enregistré comme cible de dépôt : la
        # fonctionnalité "glisser-déposer" annoncée (voir 'drop_hint' dans
        # les traductions) n'avait jamais été branchée et ne faisait rien.
        if DND_DISPONIBLE:
            try:
                self.drop_target_register(DND_FILES)
                self.dnd_bind("<<Drop>>", self._on_files_dropped)
            except Exception as e:
                print(f"Glisser-déposer indisponible : {e}")

        self.apply_config_to_ui()
        self.rafraichir_bibliotheque()
        self.restaurer_session()  # === NOUVELLE FONCTIONNALITÉ (4.0) : reprise de session ===
        self.boucle_maj()
        self._demarrer_hotkeys_globales_si_actif()  # === NOUVELLE FONCTIONNALITÉ (4.0) ===
        self.verifier_mise_a_jour_async()

        # Interception propre du protocole de fermeture
        self.protocol("WM_DELETE_WINDOW", self.on_close_button)

    def load_config(self):
        default_lang = "English"
        # === NOUVELLE FONCTIONNALITÉ (3.0) : nouveaux réglages persistants ===
        default = {
            "language": default_lang, "theme": "Dark", "volume": 0.7,
            "eq_bands": [0.0, 0.0, 0.0, 0.0, 0.0],   # gains en dB : 60/230/910/3600/14000 Hz
            "eq_preset": "Flat",
            "crossfade_seconds": 0.0,                 # 0 = désactivé
            "fade_seconds": 0.0,                       # fondu entrée/sortie, 0 = désactivé
            "normalize_volume": False,                 # normalisation de volume entre morceaux
            "normalize_target_db": -16.0,               # niveau cible (dB) de la normalisation
            "sort_mode": "name",                       # name / artist / album / duration / date
            "sort_desc": False,
            "shortcuts_enabled": True,
            # === NOUVELLE FONCTIONNALITÉ (4.0) ===
            "global_hotkeys_enabled": False,            # touches média même fenêtre en arrière-plan (module 'keyboard')
            "minimize_to_tray": False,                  # réduire dans la zone de notification (module 'pystray')
            "offline_mode": False,                      # coupe tous les appels réseau (MAJ, YouTube, paroles en ligne)
            "resume_last_track": True,                  # restaure le dernier morceau (en pause) au démarrage
            "last_track_path": "",
            "last_track_position": 0.0,
        }
        if os.path.exists(self.path_settings):
            try:
                with open(self.path_settings, "r") as f:
                    self.config = json.load(f)
                if self.config["language"] not in LANGUAGES:
                    self.config["language"] = default_lang
                # CORRECTIF (compat. ascendante) : complète les réglages
                # manquants pour les configs sauvegardées par une version <3.0.
                for cle, valeur in default.items():
                    self.config.setdefault(cle, valeur)
            except Exception:
                self.config = default
        else:
            self.config = default
            self.save_config()
        ctk.set_appearance_mode(self.config["theme"])

    def save_config(self):
        with open(self.path_settings, "w") as f:
            json.dump(self.config, f, indent=4)

    # ========================================================
    # === NOUVELLE FONCTIONNALITÉ : Métadonnées ID3 (cache) ===
    # ========================================================
    def get_cached_metadata(self, path):
        """
        Retourne les métadonnées ID3 d'un fichier en les mettant en cache
        (dictionnaire en mémoire), pour éviter de relire/parser le fichier
        à chaque changement de piste ou tri de bibliothèque.
        """
        if path not in self.metadata_cache:
            self.metadata_cache[path] = get_track_metadata(path)
        return self.metadata_cache[path]

    def afficher_pochette(self, cover_bytes):
        """Affiche la pochette d'album dans le lecteur (ou un symbole par
        défaut si aucune image n'est disponible ou si Pillow est absent)."""
        if cover_bytes and PIL_DISPONIBLE:
            try:
                img = Image.open(io.BytesIO(cover_bytes)).convert("RGB")
                img = img.resize((120, 120))
                self.pochette_img_ref = ctk.CTkImage(light_image=img, dark_image=img, size=(120, 120))
                self.lbl_pochette.configure(image=self.pochette_img_ref, text="")
                return
            except Exception as e:
                print(f"Erreur affichage pochette : {e}")
        # Pas de pochette disponible : icône par défaut
        self.pochette_img_ref = None
        self.lbl_pochette.configure(image=None, text="🎵")

    def execution_ffplay(self, chemin_fichier, start_sec=0):
        # === CORRECTIF BUG : égaliseur / fondu / normalisation / crossfade ===
        # Ces réglages existaient déjà dans la configuration et
        # construire_filtres_audio() savait les combiner, mais rien
        # n'appelait jamais cette fonction : les curseurs de l'égaliseur
        # ou la normalisation n'avaient donc AUCUN effet sur le son.
        self.stop_ffplay()
        vol_ffplay = str(int(self.config["volume"] * 100))
        # Le fondu entrée/sortie et le crossfade partagent le même
        # mécanisme (voir construire_filtres_audio) : le crossfade est
        # un fondu-enchaîné où le morceau sortant se termine en fondu ET
        # où le morceau entrant démarre en fondu, sans chevauchement réel
        # (ffplay ne permet pas de mixer deux flux) mais avec un
        # déclenchement anticipé (voir boucle_maj) qui rend la
        # transition perceptiblement plus douce qu'une coupure sèche.
        duree_fondu = max(self.config.get("fade_seconds", 0.0), self.config.get("crossfade_seconds", 0.0))
        filtres = construire_filtres_audio(
            eq_bands=self.config.get("eq_bands"),
            normalisation_gain_db=self.get_normalisation_gain(chemin_fichier),
            fade_in_s=duree_fondu, fade_out_s=duree_fondu,
            duree_totale=self.duree_totale, start_sec=start_sec,
        )
        commande = [FFPLAY_BIN, "-nodisp", "-autoexit", "-ss", str(start_sec), "-volume", vol_ffplay]
        if filtres:
            commande += ["-af", filtres]
        commande.append(chemin_fichier)
        try:
            creationflags = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
            self.process_ffplay = subprocess.Popen(
                commande, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                creationflags=creationflags
            )
            self.temps_debut_lecture = time.time()
            self.temps_cumule = start_sec
            self.position_reelle = start_sec
            self._temps_ecoute_comptabilise = start_sec
            self.en_lecture = True
            self._crossfade_declenche = False
            self.after(100, self.maj_ui_coeur)
        except Exception as e:
            print(f"Erreur FFplay : {e}")

    def redemarrer_a_la_position_courante(self):
        """
        === NOUVELLE FONCTIONNALITÉ (4.0) ===
        Redémarre ffplay sur le morceau en cours à LA MÊME POSITION avec
        la chaîne de filtres audio recalculée. ffplay ne pouvant pas
        changer ses filtres une fois lancé, c'est le seul moyen
        d'appliquer un changement d'égaliseur/normalisation/volume en
        cours de lecture. Provoque un micro-silence (redémarrage de
        processus, habituellement < 150ms) - voir _programmer_redemarrage
        pour le regroupement (debounce) des appels rapprochés.
        """
        if not self.en_lecture:
            return
        chemin = self.chemin_courant()
        if chemin:
            self.execution_ffplay(chemin, start_sec=self.position_reelle)

    def _programmer_redemarrage(self, delai_ms=350):
        """Regroupe (debounce) les redémarrages audio déclenchés par un
        curseur qu'on fait glisser (volume, égaliseur...) : on attend une
        courte accalmie avant d'appliquer le changement, plutôt que de
        redémarrer ffplay à chaque pixel de déplacement."""
        if self._redemarrage_job is not None:
            try:
                self.after_cancel(self._redemarrage_job)
            except Exception:
                pass
        self._redemarrage_job = self.after(delai_ms, self._executer_redemarrage_differe)

    def _executer_redemarrage_differe(self):
        self._redemarrage_job = None
        self.redemarrer_a_la_position_courante()

    # ========================================================
    # === NOUVELLE FONCTIONNALITÉ (4.0) : normalisation du volume ===
    # ========================================================
    def get_normalisation_gain(self, chemin_fichier):
        """Retourne le gain (dB) à appliquer pour ramener ce morceau au
        niveau cible configuré. Le calcul (coûteux : décode tout le
        fichier) est mis en cache sur disque et effectué en ARRIÈRE-PLAN
        pour ne jamais retarder le démarrage de la lecture ; tant que le
        résultat n'est pas connu, on renvoie 0.0 (pas d'ajustement), puis
        on redémarre automatiquement à la même position dès que l'analyse
        se termine (voir _analyser_volume_arriere_plan)."""
        if not self.config.get("normalize_volume"):
            return 0.0
        signature = self._signature_fichier(chemin_fichier)
        entree = self._volume_cache.get(chemin_fichier)
        if entree and signature and entree.get("signature") == signature:
            cible = self.config.get("normalize_target_db", -16.0)
            return max(-12.0, min(12.0, cible - entree.get("gain_db", cible)))
        if signature and chemin_fichier not in self._normalizing_in_progress:
            self._normalizing_in_progress.add(chemin_fichier)
            threading.Thread(
                target=self._analyser_volume_arriere_plan, args=(chemin_fichier, signature), daemon=True
            ).start()
        return 0.0

    @staticmethod
    def _signature_fichier(chemin_fichier):
        try:
            info = os.stat(chemin_fichier)
            return f"{info.st_size}:{int(info.st_mtime)}"
        except Exception:
            return None

    def _analyser_volume_arriere_plan(self, chemin_fichier, signature):
        mesure_db = analyser_volume_moyen(chemin_fichier)
        self._normalizing_in_progress.discard(chemin_fichier)
        if mesure_db is None:
            return
        self._volume_cache[chemin_fichier] = {"signature": signature, "gain_db": mesure_db}
        try:
            with open(self.path_volume_cache, "w", encoding="utf-8") as f:
                json.dump(self._volume_cache, f)
        except Exception as e:
            print(f"Cache de normalisation non sauvegardé : {e}")
        # Si ce morceau est toujours celui en cours de lecture, on
        # applique le gain fraîchement mesuré sans attendre le suivant.
        if self.en_lecture and self.chemin_courant() == chemin_fichier:
            self.after(0, self.redemarrer_a_la_position_courante)

    def stop_ffplay(self):
        if self.process_ffplay:
            try:
                self.process_ffplay.terminate()
                self.process_ffplay.wait(timeout=1)
            except Exception:
                try:
                    self.process_ffplay.kill()
                except Exception:
                    pass
            self.process_ffplay = None
        self.en_lecture = False

    # ========================================================
    # === CORRECTIF (logo) : icône réelle au lieu de la note "♫" fixe ===
    # ========================================================
    def _charger_logo_topbar(self):
        """Cherche AperMusic.png, puis logo.png, puis icon.png parmi les
        ressources embarquées (dans cet ordre) et retourne un CTkImage
        prêt à afficher dans la barre du haut. Retourne None si aucun de
        ces fichiers n'existe (dans ce cas, aucune icône n'est affichée
        - juste le nom "AperMusic")."""
        if not PIL_DISPONIBLE:
            return None
        for nom in ("AperMusic.png", "logo.png", "icon.png"):
            chemin = resource_path(nom)
            if os.path.exists(chemin):
                try:
                    img = Image.open(chemin)
                    return ctk.CTkImage(light_image=img, dark_image=img, size=(32, 32))
                except Exception as e:
                    print(f"Logo introuvable/invalide ({nom}) : {e}")
        return None

    def setup_ui(self):
        # === REFONTE (nouvelle disposition) ===
        # L'ancienne barre latérale verticale ("Menu" + liste d'onglets
        # empilés à gauche) est remplacée par une barre d'onglets
        # horizontale façon "pilules" en haut de la fenêtre, plus proche
        # de l'identité du site officiel. Une nouvelle barre de lecture
        # persistante apparaît maintenant tout en bas (row=2), visible
        # depuis n'importe quel onglet - voir plus bas.
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)

        self.sidebar = ctk.CTkFrame(self, height=76, corner_radius=0, fg_color=("#f5e8ff", "#08060d"))
        self.sidebar.grid(row=0, column=0, sticky="nsew")
        self.sidebar.pack_propagate(False)

        topbar_inner = ctk.CTkFrame(self.sidebar, fg_color="transparent")
        topbar_inner.pack(fill="both", expand=True, padx=25)

        # === CORRECTIF (logo) : la note "♫" fixe est remplacée par le
        # logo réel (AperMusic.png / logo.png / icon.png) si l'un de ces
        # fichiers est trouvé ; sinon, aucune icône n'est affichée.
        logo_frame = ctk.CTkFrame(topbar_inner, fg_color="transparent")
        logo_frame.pack(side="left", padx=(0, 30))
        self._logo_img = self._charger_logo_topbar()  # garder une référence !
        if self._logo_img is not None:
            ctk.CTkLabel(logo_frame, image=self._logo_img, text="").pack(side="left", padx=(0, 8))
        ctk.CTkLabel(logo_frame, text="AperMusic", font=("Segoe UI", 20, "bold"),
                     text_color=("#9333ea", "#d8b4fe")).pack(side="left")

        tabs_frame = ctk.CTkFrame(topbar_inner, fg_color="transparent")
        tabs_frame.pack(side="left", expand=True)

        self.nav_btns = {}
        # === NOUVELLE FONCTIONNALITÉ : File d'attente (Queue) === ajout de l'onglet "queue"
        NAV_ICONS = {"player": "🎵", "search": "📥", "lib": "📚", "playlists": "🎧", "queue": "🗂", "settings": "⚙️"}
        for key in ["player", "search", "lib", "playlists", "queue", "settings"]:
            btn = ctk.CTkButton(
                tabs_frame, text=f"{NAV_ICONS.get(key, '')} {key}", font=("Segoe UI", 13, "bold"),
                fg_color="transparent", text_color=("#4b5563", "#9ca3af"),
                hover_color=("#f0e0ff", "#0f0d17"), width=118, height=42, corner_radius=21,
                command=lambda k=key: self.select_frame(k)
            )
            btn.pack(side="left", padx=4)
            self.nav_btns[key] = btn

        # Bouton Mode Mini déplacé en haut à droite (icône seule, plus discret)
        self.btn_mini_mode = ctk.CTkButton(
            topbar_inner, text="📱", font=("Segoe UI", 16), width=42, height=42, corner_radius=21,
            fg_color="transparent", text_color=("#a855f7", "#d8b4fe"),
            hover_color=("#f0e0ff", "#0f0d17"), command=self.ouvrir_mode_mini
        )
        self.btn_mini_mode.pack(side="right")

        self.content_card = ctk.CTkFrame(self, fg_color=("#f3e8ff", "#0a0812"), corner_radius=20)
        self.content_card.grid(row=1, column=0, sticky="nsew", padx=20, pady=(15, 10))
        self.content_card.grid_columnconfigure(0, weight=1)
        self.content_card.grid_rowconfigure(0, weight=1)
        self.frames = {k: ctk.CTkFrame(self.content_card, fg_color="transparent") for k in ["player", "search", "lib", "playlists", "queue", "settings"]}
        # 1. PLAYER
        f_p = self.frames["player"]
        self.track_card = ctk.CTkFrame(f_p, fg_color=("#ffffff", "#0f0d17"), corner_radius=16, height=180)
        self.track_card.pack(fill="x", padx=60, pady=(80, 20))
        self.track_card.pack_propagate(False)

        # === NOUVELLE FONCTIONNALITÉ : Métadonnées ID3 (pochette + titre + album) ===
        track_content = ctk.CTkFrame(self.track_card, fg_color="transparent")
        track_content.pack(expand=True, fill="both", padx=25, pady=20)

        # Pochette d'album (ou icône par défaut si absente)
        self.lbl_pochette = ctk.CTkLabel(
            track_content, text="🎵", font=("Segoe UI", 40), width=120, height=120,
            fg_color=("#f3f4f6", "#17141f"), corner_radius=12
        )
        self.lbl_pochette.pack(side="left", padx=(0, 20))

        info_block = ctk.CTkFrame(track_content, fg_color="transparent")
        info_block.pack(side="left", fill="both", expand=True)

        # CORRECTIF BUG (affichage) : ce sous-conteneur intermédiaire, packé avec
        # expand=True et sans "side", est automatiquement centré verticalement
        # par Tkinter. Sans lui, le titre/artiste/album restait collé en haut
        # du bloc alors que la pochette à gauche est centrée sur toute la hauteur.
        texte_centre = ctk.CTkFrame(info_block, fg_color="transparent")
        texte_centre.pack(expand=True, fill="x")

        self.lbl_track = ctk.CTkLabel(texte_centre, text="...", font=("Segoe UI", 22, "bold"),
                                       wraplength=380, anchor="w", justify="left")
        self.lbl_track.pack(fill="x", anchor="w")

        # Sous-titre affichant l'album (issu des tags ID3)
        self.lbl_album = ctk.CTkLabel(texte_centre, text="", font=("Segoe UI", 14),
                                       text_color=("#4b5563", "#9ca3af"), anchor="w", justify="left")
        self.lbl_album.pack(fill="x", anchor="w", pady=(6, 0))

        self.sld_prog = ctk.CTkSlider(f_p, from_=0, to=100, height=16, progress_color="#a855f7", command=self.seek)
        self.sld_prog.pack(fill="x", padx=60, pady=10)

        self.lbl_time = ctk.CTkLabel(f_p, text="00:00 / 00:00", font=("Segoe UI", 13), cursor="hand2", text_color=("#4b5563", "#9ca3af"))
        self.lbl_time.pack(pady=5)
        self.lbl_time.bind("<Button-1>", lambda e: self.toggle_time_mode())

        ctrl = ctk.CTkFrame(f_p, fg_color="transparent")
        ctrl.pack(pady=30)

        self.btn_shuffle = ctk.CTkButton(ctrl, text="🔀", width=46, height=46, corner_radius=23, font=("Segoe UI", 14), fg_color=("#e4e4e7", "#17141f"), text_color=("#111111", "#ffffff"), hover_color=("#d4d4d8", "#221f2e"), command=self.toggle_shuffle)
        self.btn_shuffle.grid(row=0, column=0, padx=8)

        ctk.CTkButton(ctrl, text="⏮", width=52, height=46, corner_radius=12, font=("Segoe UI", 16), fg_color=("#e4e4e7", "#17141f"), text_color=("#111111", "#ffffff"), hover_color=("#d4d4d8", "#221f2e"), command=self.prev).grid(row=0, column=1, padx=8)
        self.btn_play_ui = ctk.CTkButton(ctrl, text="▶", width=110, height=56, corner_radius=28, font=("Segoe UI", 20, "bold"), fg_color="#a855f7", hover_color="#9333ea", command=self.toggle)
        self.btn_play_ui.grid(row=0, column=2, padx=12)
        ctk.CTkButton(ctrl, text="⏭", width=52, height=46, corner_radius=12, font=("Segoe UI", 16), fg_color=("#e4e4e7", "#17141f"), text_color=("#111111", "#ffffff"), hover_color=("#d4d4d8", "#221f2e"), command=self.next).grid(row=0, column=3, padx=8)

        self.btn_repeat = ctk.CTkButton(ctrl, text="🔁 Off", width=80, height=46, corner_radius=12, font=("Segoe UI", 13), fg_color=("#e4e4e7", "#17141f"), text_color=("#111111", "#ffffff"), hover_color=("#d4d4d8", "#221f2e"), command=self.cycle_repeat)
        self.btn_repeat.grid(row=0, column=4, padx=8)

        action_frame = ctk.CTkFrame(f_p, fg_color="transparent")
        action_frame.pack(pady=10)
        self.btn_add_p = ctk.CTkButton(action_frame, text="+ Playlist", font=("Segoe UI", 13), width=130, height=38, corner_radius=10, fg_color=("#e4e4e7", "#17141f"), text_color=("#111111", "#ffffff"), hover_color=("#d4d4d8", "#221f2e"), command=self.add_to_playlist_folder)
        self.btn_add_p.pack(side="left", padx=6)

        self.btn_fav = ctk.CTkButton(action_frame, text="❤️", width=50, height=38, corner_radius=10, font=("Segoe UI", 14), fg_color=NEON["danger_soft"], text_color="#f43f5e", hover_color=NEON["danger_soft_hover"], command=self.toggle_favorites)
        self.btn_fav.pack(side="left", padx=6)

        # === NOUVELLE FONCTIONNALITÉ : File d'attente (Queue) ===
        self.btn_add_queue = ctk.CTkButton(
            action_frame, text="+ Queue", font=("Segoe UI", 13), width=110, height=38, corner_radius=10,
            fg_color=("#e4e4e7", "#17141f"), text_color=("#111111", "#ffffff"), hover_color=("#d4d4d8", "#221f2e"),
            command=self.ajouter_lecture_courante_a_la_queue
        )
        self.btn_add_queue.pack(side="left", padx=6)
        # 2. BIBLIOTHÈQUE
        f_l = self.frames["lib"]
        lib_top = ctk.CTkFrame(f_l, fg_color="transparent")
        lib_top.pack(fill="x", padx=40, pady=(30, 15))

        self.ent_filter = ctk.CTkEntry(lib_top, placeholder_text="Filtrer...", height=40, corner_radius=8)
        self.ent_filter.pack(side="left", fill="x", expand=True, padx=(0, 15))
        self.ent_filter.bind("<KeyRelease>", lambda e: self.filtrer_bibliotheque())

        self.btn_scan = ctk.CTkButton(lib_top, text="Scan", width=110, height=40, corner_radius=8, font=("Segoe UI", 13, "bold"), fg_color="#a855f7", hover_color="#9333ea", command=self.scan_home)
        self.btn_scan.pack(side="right")

        # === NOUVELLE FONCTIONNALITÉ : bouton d'import manuel ===
        self.btn_import = ctk.CTkButton(
            lib_top, text="📥 Importer", width=120, height=40, corner_radius=8, font=("Segoe UI", 13, "bold"),
            fg_color=("#e4e4e7", "#17141f"), text_color=("#111111", "#ffffff"), hover_color=("#d4d4d8", "#221f2e"),
            command=self.importer_fichiers_dialogue
        )
        self.btn_import.pack(side="right", padx=(0, 8))

        self.scroll_lib = ctk.CTkScrollableFrame(f_l, fg_color=("#ffffff", "#0f0d17"), corner_radius=12)
        self.scroll_lib.pack(expand=True, fill="both", padx=40, pady=(0, 35))
        if DND_DISPONIBLE:
            # Petit rappel discret : le glisser-déposer marche sur toute la
            # fenêtre, pas seulement sur la liste, mais l'afficher ici est
            # le plus intuitif pour l'utilisateur.
            self.lbl_drop_hint = ctk.CTkLabel(
                f_l, text="⬇ Glissez des fichiers audio ici pour les importer", font=("Segoe UI", 11),
                text_color=("#6b7280", "#9ca3af")
            )
            self.lbl_drop_hint.pack(pady=(0, 10))
        # 3. PLAYLISTS
        f_pl = self.frames["playlists"]
        p_ctrl = ctk.CTkFrame(f_pl, fg_color="transparent")
        p_ctrl.pack(fill="x", padx=40, pady=(30, 15))
        self.btn_new_p = ctk.CTkButton(p_ctrl, text="+ New", height=40, corner_radius=8, font=("Segoe UI", 13, "bold"), fg_color="#a855f7", hover_color="#9333ea", command=self.create_p_folder)
        self.btn_new_p.pack(side="left")

        self.scroll_playlists = ctk.CTkScrollableFrame(f_pl, fg_color=("#ffffff", "#0f0d17"), corner_radius=12)
        self.scroll_playlists.pack(expand=True, fill="both", padx=40, pady=(0, 35))

        # === NOUVELLE FONCTIONNALITÉ : File d'attente (Queue) ===
        f_q = self.frames["queue"]
        q_ctrl = ctk.CTkFrame(f_q, fg_color="transparent")
        q_ctrl.pack(fill="x", padx=40, pady=(30, 15))
        self.lbl_queue_title = ctk.CTkLabel(q_ctrl, text="File d'attente", font=("Segoe UI", 18, "bold"))
        self.lbl_queue_title.pack(side="left")
        self.btn_clear_queue = ctk.CTkButton(
            q_ctrl, text="Vider la file", height=40, corner_radius=8, font=("Segoe UI", 13, "bold"),
            fg_color="#f43f5e", hover_color="#be123c", command=self.vider_la_queue
        )
        self.btn_clear_queue.pack(side="right")

        self.scroll_queue = ctk.CTkScrollableFrame(f_q, fg_color=("#ffffff", "#0f0d17"), corner_radius=12)
        self.scroll_queue.pack(expand=True, fill="both", padx=40, pady=(0, 35))
        # 4. PARAMÈTRES
        f_s = self.frames["settings"]
        settings_container = ctk.CTkScrollableFrame(f_s, fg_color="transparent")
        settings_container.pack(fill="both", expand=True, padx=80, pady=40)
        self.set_lbl_lang = ctk.CTkLabel(settings_container, text="Language", font=("Segoe UI", 14, "bold"))
        self.set_lbl_lang.pack(anchor="w", pady=(15, 5))
        self.lang_opt = ctk.CTkOptionMenu(settings_container, values=list(LANGUAGES.keys()), height=38, corner_radius=8, command=self.change_lang)
        self.lang_opt.pack(fill="x", pady=(0, 15))

        self.set_lbl_theme = ctk.CTkLabel(settings_container, text="Theme", font=("Segoe UI", 14, "bold"))
        self.set_lbl_theme.pack(anchor="w", pady=(15, 5))
        self.theme_opt = ctk.CTkOptionMenu(settings_container, values=["System", "Dark", "Light"], height=38, corner_radius=8, command=self.change_theme)
        self.theme_opt.pack(fill="x", pady=(0, 15))

        self.set_lbl_vol = ctk.CTkLabel(settings_container, text="Volume", font=("Segoe UI", 14, "bold"))
        self.set_lbl_vol.pack(anchor="w", pady=(15, 5))
        self.vol_sld = ctk.CTkSlider(settings_container, from_=0, to=1, progress_color="#a855f7", command=self.change_vol)
        self.vol_sld.pack(fill="x", pady=(5, 25))

        # === NOUVELLE FONCTIONNALITÉ : raccourcis clavier "média" globaux ===
        # Case à cocher visible seulement si le module optionnel 'keyboard'
        # est installé (sinon la fonctionnalité est simplement absente).
        if GLOBAL_HOTKEYS_DISPONIBLE:
            self.var_global_hotkeys = tk.BooleanVar(value=self.config.get("global_hotkeys_enabled", False))
            self.chk_global_hotkeys = ctk.CTkCheckBox(
                settings_container, text="Raccourcis clavier média globaux (Play/Pause, Suivant, Précédent)",
                variable=self.var_global_hotkeys, font=("Segoe UI", 12), command=self.on_toggle_global_hotkeys
            )
            self.chk_global_hotkeys.pack(anchor="w", pady=(0, 20))

        # === CORRECTIF BUG (fonctionnalité manquante) : réduire dans la zone
        # de notification. pystray était importé et self._tray_icon existait
        # déjà, mais rien ne créait jamais réellement l'icône ni ne proposait
        # ce réglage à l'utilisateur : l'option décrite dans les commentaires
        # n'a jamais été accessible.
        if TRAY_DISPONIBLE:
            self.var_minimize_to_tray = tk.BooleanVar(value=self.config.get("minimize_to_tray", False))
            self.chk_minimize_to_tray = ctk.CTkCheckBox(
                settings_container, text="Réduire dans la zone de notification en fermant la fenêtre",
                variable=self.var_minimize_to_tray, font=("Segoe UI", 12), command=self.on_toggle_minimize_to_tray
            )
            self.chk_minimize_to_tray.pack(anchor="w", pady=(0, 20))

        self.btn_clear = ctk.CTkButton(settings_container, text="Clear Cache", font=("Segoe UI", 13, "bold"), fg_color="#f43f5e", hover_color="#be123c", height=42, corner_radius=10, command=self.clear_cache)
        self.btn_clear.pack(fill="x", pady=20)

        # === NOUVELLE FONCTIONNALITÉ : vérification manuelle des mises à jour ===
        self.lbl_version_info = ctk.CTkLabel(settings_container, text=f"AperMusic v{CURRENT_VERSION}",
                                              font=("Segoe UI", 12), text_color=("#6b7280", "#9ca3af"))
        self.lbl_version_info.pack(anchor="w", pady=(10, 4))
        self.btn_check_update = ctk.CTkButton(
            settings_container, text="Vérifier les mises à jour", height=40, corner_radius=8, font=("Segoe UI", 13),
            fg_color=("#e4e4e7", "#17141f"), text_color=("#111111", "#ffffff"), hover_color=("#d4d4d8", "#221f2e"),
            command=lambda: self.verifier_mise_a_jour_async(manuel=True)
        )
        self.btn_check_update.pack(fill="x", pady=(0, 15))

        # === NOUVELLE FONCTIONNALITÉ : désinstallation (uniquement si installation gérée) ===
        self.btn_uninstall = None
        if est_installation_geree():
            self.btn_uninstall = ctk.CTkButton(
                settings_container, text="Désinstaller AperMusic", font=("Segoe UI", 13, "bold"),
                fg_color="#881337", hover_color="#9f1239", height=42, corner_radius=10,
                command=self.confirmer_desinstallation
            )
            self.btn_uninstall.pack(fill="x", pady=(0, 20))

        # 5. YOUTUBE
        f_dl = self.frames["search"]
        search_card = ctk.CTkFrame(f_dl, fg_color=("#ffffff", "#0f0d17"), corner_radius=16)
        search_card.pack(fill="x", padx=60, pady=100, ipady=30)
        self.ent_dl = ctk.CTkEntry(search_card, placeholder_text="YouTube URL ou recherche...", height=46, corner_radius=8)
        self.ent_dl.pack(fill="x", padx=40, pady=(40, 20))
        self.btn_dl_start = ctk.CTkButton(search_card, text="Download", font=("Segoe UI", 14, "bold"), height=46, corner_radius=10, fg_color="#a855f7", hover_color="#9333ea", command=self.download_yt)
        self.btn_dl_start.pack(fill="x", padx=40)

        # ====================================================
        # === CORRECTIF BUG (fonctionnalité manquante) : barre "En cours
        # de lecture" persistante ===
        # La ligne 2 de la grille principale était déjà réservée pour elle
        # (voir grid_rowconfigure en tête de méthode) et _charger_et_jouer()
        # / boucle_maj() mettaient déjà à jour self.bottombar_lbl_track,
        # self.bottombar_sld_prog, self.bottombar_lbl_time et
        # self.bottombar_btn_play - mais ces widgets n'étaient en réalité
        # jamais créés nulle part : AttributeError dès la toute première
        # lecture d'un morceau. On la construit ici, visible depuis
        # n'importe quel onglet.
        self.bottombar = ctk.CTkFrame(self, height=64, corner_radius=0, fg_color=("#ffffff", "#0f0d17"))
        self.bottombar.grid(row=2, column=0, sticky="nsew")
        self.bottombar.grid_propagate(False)
        self.bottombar.grid_columnconfigure(0, weight=1)

        self.bottombar_lbl_track = ctk.CTkLabel(
            self.bottombar, text="...", font=("Segoe UI", 13, "bold"), anchor="w", justify="left"
        )
        self.bottombar_lbl_track.grid(row=0, column=0, sticky="ew", padx=(20, 10), pady=(10, 0))

        self.bottombar_sld_prog = ctk.CTkSlider(
            self.bottombar, from_=0, to=100, height=10, progress_color="#a855f7", command=self.seek
        )
        self.bottombar_sld_prog.grid(row=1, column=0, sticky="ew", padx=20, pady=(4, 10))

        self.bottombar_lbl_time = ctk.CTkLabel(
            self.bottombar, text="00:00 / 00:00", font=("Segoe UI", 11), text_color=("#4b5563", "#9ca3af")
        )
        self.bottombar_lbl_time.grid(row=0, column=1, rowspan=2, padx=(0, 10))

        self.bottombar_btn_play = ctk.CTkButton(
            self.bottombar, text="▶", width=44, height=44, corner_radius=22, font=("Segoe UI", 15, "bold"),
            fg_color="#a855f7", hover_color="#9333ea", command=self.toggle
        )
        self.bottombar_btn_play.grid(row=0, column=2, rowspan=2, padx=(0, 20))

        self.select_frame("player")
    # ========================================================
    # GESTION POPUP MODE MINI (STYLE YOUTUBE)
    # ========================================================
    def ouvrir_mode_mini(self):
        if self.mini_window is not None:
            return

        # Cache proprement la grande fenêtre principale sans interrompre l'audio
        self.withdraw()

        # Création de la fenêtre popup secondaire
        self.mini_window = ctk.CTkToplevel(self)
        self.mini_window.title("Mini Player")
        self.mini_window.attributes("-topmost", True)  # Reste au premier plan

        # Placement automatique en bas à droite de l'écran principal
        mini_w, mini_h = 360, 185
        screen_w = self.mini_window.winfo_screenwidth()
        screen_h = self.mini_window.winfo_screenheight()
        pos_x = screen_w - mini_w - 40
        pos_y = screen_h - mini_h - 70
        self.mini_window.geometry(f"{mini_w}x{mini_h}+{pos_x}+{pos_y}")
        self.mini_window.resizable(False, False)
        # Conteneur de l'UI
        main_frame = ctk.CTkFrame(self.mini_window, fg_color="transparent")
        main_frame.pack(fill="both", expand=True, padx=15, pady=10)
        self.mini_lbl_track = ctk.CTkLabel(main_frame, text=self.lbl_track.cget("text"), font=("Segoe UI", 13, "bold"), wraplength=320)
        self.mini_lbl_track.pack(pady=(5, 5))
        self.mini_sld_prog = ctk.CTkSlider(main_frame, from_=0, to=self.sld_prog.cget("to"), height=14, progress_color="#a855f7", command=self.seek)
        self.mini_sld_prog.set(self.sld_prog.get())
        self.mini_sld_prog.pack(fill="x", pady=4)
        self.mini_lbl_time = ctk.CTkLabel(main_frame, text=self.lbl_time.cget("text"), font=("Segoe UI", 11), text_color=("#4b5563", "#9ca3af"))
        self.mini_lbl_time.pack()
        # Bloc contrôles restreints
        ctrl_m = ctk.CTkFrame(main_frame, fg_color="transparent")
        ctrl_m.pack(pady=5)
        ctk.CTkButton(ctrl_m, text="⏮", width=40, height=34, corner_radius=8, font=("Segoe UI", 13), fg_color=("#e4e4e7", "#17141f"), text_color=("#111111", "#ffffff"), command=self.prev).grid(row=0, column=0, padx=5)

        self.mini_btn_play = ctk.CTkButton(ctrl_m, text=self.btn_play_ui.cget("text"), width=80, height=34, corner_radius=17, font=("Segoe UI", 13, "bold"), fg_color=self.btn_play_ui.cget("fg_color"), text_color="white" if self.en_lecture else ("#111111", "#ffffff"), command=self.toggle)
        self.mini_btn_play.grid(row=0, column=1, padx=8)

        ctk.CTkButton(ctrl_m, text="⏭", width=40, height=34, corner_radius=8, font=("Segoe UI", 13), fg_color=("#e4e4e7", "#17141f"), text_color=("#111111", "#ffffff"), command=self.next).grid(row=0, column=2, padx=5)
        # Bouton de restauration Mode Large
        ctk.CTkButton(main_frame, text="⏹ Mode Large", font=("Segoe UI", 11, "bold"), height=25, fg_color="transparent", text_color=("#a855f7", "#d8b4fe"), command=self.fermer_mode_mini).pack(side="bottom", pady=2)
        # Si l'utilisateur clique sur la croix "X" de la popup, on gère la fermeture proprement
        self.mini_window.protocol("WM_DELETE_WINDOW", self.fermer_mode_mini)

    def fermer_mode_mini(self):
        if self.mini_window:
            self.mini_window.destroy()
            self.mini_window = None
        self.deiconify()  # Fait réapparaître l'application principale exactement là où elle en était
    # ========================================================

    def apply_config_to_ui(self):
        self.lang_opt.set(self.config["language"])
        self.theme_opt.set(self.config["theme"])
        self.vol_sld.set(self.config["volume"])
        self.update_ui_texts()

    def update_ui_texts(self):
        if self.config["language"] not in LANGUAGES:
            self.config["language"] = "Français"
        T = T_dict(self.config["language"])
        for k in self.nav_btns:
            self.nav_btns[k].configure(text=T[k])
        self.set_lbl_lang.configure(text=T["lang"])
        self.set_lbl_theme.configure(text=T["theme"])
        self.set_lbl_vol.configure(text=T["vol"])
        self.btn_clear.configure(text=T["cache"])
        self.btn_scan.configure(text=T["scan"])
        self.btn_import.configure(text="📥 " + T.get("import_files", "Importer des fichiers"))
        if hasattr(self, "lbl_drop_hint"):
            self.lbl_drop_hint.configure(text="⬇ " + T.get("drop_hint", "Glissez des fichiers audio ici pour les importer"))
        self.btn_dl_start.configure(text=T["search"])
        self.btn_add_p.configure(text=T["add_p"])
        self.btn_new_p.configure(text=T["create_p"])
        self.ent_filter.configure(placeholder_text=T["search_holder"])
        if "mini_mode" in T:
            self.btn_mini_mode.configure(text=T["mini_mode"] + " 📱")
        # CORRECTIF BUG : avec l'introduction de la lecture "hors contexte"
        # (file d'attente), index_actuel == -1 ne veut plus forcément dire
        # "rien ne joue" — utiliser chemin_courant() pour ne réinitialiser le
        # titre que quand rien n'est réellement chargé.
        if not self.chemin_courant():
            self.lbl_track.configure(text=T["title_none"])
            self.lbl_album.configure(text="")

        # === NOUVELLE FONCTIONNALITÉ : File d'attente (textes traduits) ===
        if "add_queue" in T:
            self.btn_add_queue.configure(text="+ " + T["add_queue"])
        if "clear_queue" in T:
            self.btn_clear_queue.configure(text=T["clear_queue"])
        self.rafraichir_queue_ui()

        # === NOUVELLE FONCTIONNALITÉ : mise à jour / désinstallation (textes traduits) ===
        if "check_update" in T:
            self.btn_check_update.configure(text=T["check_update"])
        if self.btn_uninstall is not None and "uninstall_btn" in T:
            self.btn_uninstall.configure(text=T["uninstall_btn"])

        self.update_repeat_button_ui()

    def change_lang(self, v):
        self.config["language"] = v
        self.save_config()
        self.update_ui_texts()

    def change_theme(self, v):
        self.config["theme"] = v
        self.save_config()
        ctk.set_appearance_mode(v)

    def change_vol(self, v):
        self.config["volume"] = float(v)
        self.save_config()
        # === CORRECTIF BUG : le volume ne s'appliquait qu'au morceau
        # suivant. On redémarre désormais ffplay à la même position avec
        # le nouveau volume (voir _programmer_redemarrage / debounce).
        self._programmer_redemarrage()

    # ========================================================
    # === CORRECTIF BUG CRITIQUE : méthode manquante ===
    # ========================================================
    # self._demarrer_hotkeys_globales_si_actif() était appelée depuis
    # __init__ (voir plus haut) mais n'avait JAMAIS été définie nulle
    # part dans le fichier : l'appli plantait avec un AttributeError à
    # CHAQUE lancement, avant même d'afficher la fenêtre. On l'implémente
    # ici, avec son pendant pour arrêter proprement l'écoute des touches.
    def _demarrer_hotkeys_globales_si_actif(self):
        self._hotkeys_actifs = False
        if not GLOBAL_HOTKEYS_DISPONIBLE:
            return
        if not self.config.get("global_hotkeys_enabled", False):
            return
        try:
            _keyboard_lib.add_hotkey("play/pause media", lambda: self.after(0, self.toggle))
            _keyboard_lib.add_hotkey("next track", lambda: self.after(0, self.next))
            _keyboard_lib.add_hotkey("previous track", lambda: self.after(0, self.prev))
            self._hotkeys_actifs = True
        except Exception as e:
            print(f"Raccourcis clavier globaux indisponibles : {e}")

    def _arreter_hotkeys_globales(self):
        if GLOBAL_HOTKEYS_DISPONIBLE and getattr(self, "_hotkeys_actifs", False):
            try:
                _keyboard_lib.remove_hotkey("play/pause media")
                _keyboard_lib.remove_hotkey("next track")
                _keyboard_lib.remove_hotkey("previous track")
            except Exception:
                pass
            self._hotkeys_actifs = False

    def on_toggle_global_hotkeys(self):
        actif = self.var_global_hotkeys.get()
        self.config["global_hotkeys_enabled"] = actif
        self.save_config()
        if actif:
            self._demarrer_hotkeys_globales_si_actif()
        else:
            self._arreter_hotkeys_globales()

    # ========================================================
    # === CORRECTIF BUG (fonctionnalité manquante) : icône dans la
    # zone de notification (system tray) ===
    # ========================================================
    def on_toggle_minimize_to_tray(self):
        self.config["minimize_to_tray"] = self.var_minimize_to_tray.get()
        self.save_config()

    def on_close_button(self):
        """Gère le bouton de fermeture (X) de la fenêtre principale : réduit
        dans la zone de notification si l'option est activée et disponible,
        sinon quitte normalement (comportement d'origine)."""
        if TRAY_DISPONIBLE and self.config.get("minimize_to_tray", False):
            self.withdraw()
            self._demarrer_tray_icon()
        else:
            self.quitter_app()

    def _demarrer_tray_icon(self):
        if not TRAY_DISPONIBLE or self._tray_icon is not None:
            return
        try:
            icon_path = resource_path("icon.png")
            if PIL_DISPONIBLE and os.path.exists(icon_path):
                image = Image.open(icon_path)
            elif PIL_DISPONIBLE:
                # Pas d'icon.png embarquée : on génère un simple disque
                # violet pastel plutôt que de renoncer à la fonctionnalité.
                from PIL import ImageDraw
                image = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
                ImageDraw.Draw(image).ellipse((4, 4, 60, 60), fill=(167, 139, 250, 255))
            else:
                return
            menu = pystray.Menu(
                pystray.MenuItem("Afficher AperMusic", self._restaurer_depuis_tray, default=True),
                pystray.MenuItem("Quitter", self._quitter_depuis_tray),
            )
            self._tray_icon = pystray.Icon("AperMusic", image, "AperMusic", menu)
            self._tray_thread = threading.Thread(target=self._tray_icon.run, daemon=True)
            self._tray_thread.start()
        except Exception as e:
            print(f"Icône de la zone de notification indisponible : {e}")
            self._tray_icon = None

    def _arreter_tray_icon(self):
        if self._tray_icon is not None:
            try:
                self._tray_icon.stop()
            except Exception:
                pass
            self._tray_icon = None

    def _restaurer_depuis_tray(self, icon=None, item=None):
        # Callback pystray : s'exécute dans le thread de l'icône, donc on
        # repasse par self.after(0, ...) pour toucher l'UI Tk en sécurité.
        self.after(0, lambda: (self.deiconify(), self.lift(), self.focus_force()))
        self._arreter_tray_icon()

    def _quitter_depuis_tray(self, icon=None, item=None):
        self._arreter_tray_icon()
        self.after(0, self.quitter_app)

    def toggle_time_mode(self):
        self.mode_temps_restant = not self.mode_temps_restant

    def toggle_shuffle(self):
        self.shuffle_actif = not self.shuffle_actif
        if self.shuffle_actif:
            self.btn_shuffle.configure(fg_color="#a855f7", text_color="white", hover_color="#9333ea")
        else:
            self.btn_shuffle.configure(fg_color=("#e4e4e7", "#17141f"), text_color=("#111111", "#ffffff"), hover_color=("#d4d4d8", "#221f2e"))

    def cycle_repeat(self):
        self.repeat_mode = (self.repeat_mode + 1) % 3
        self.update_repeat_button_ui()

    def update_repeat_button_ui(self):
        if self.repeat_mode == 0:
            self.btn_repeat.configure(text="🔁 Off", fg_color=("#e4e4e7", "#17141f"), text_color=("#111111", "#ffffff"))
        elif self.repeat_mode == 1:
            self.btn_repeat.configure(text="🔁 All", fg_color="#a855f7", text_color="white")
        elif self.repeat_mode == 2:
            self.btn_repeat.configure(text="🔂 One", fg_color="#22d3ee", text_color="white")

    def verifier_mise_a_jour_async(self, manuel=False):
        """
        === NOUVELLE FONCTIONNALITÉ : détection de version enrichie ===
        Vérifie en tâche de fond si une nouvelle version d'AperMusic est
        disponible. Essaie d'abord un manifeste JSON riche (version,
        notes de version, liens de téléchargement directs par plateforme),
        et se replie sur l'ancien fichier texte 'version.txt' si besoin
        (site pas encore mis à jour, ou hors ligne).

        manuel=True : appelée depuis le bouton "Vérifier les mises à jour"
        des Paramètres -> affiche aussi un message si l'app est déjà à
        jour. Au démarrage (manuel=False), on reste silencieux dans ce cas.
        """
        def t():
            infos = None
            try:
                with urllib.request.urlopen(UPDATE_MANIFEST_URL, timeout=5) as resp:
                    infos = json.loads(resp.read().decode("utf-8"))
            except Exception:
                try:
                    with urllib.request.urlopen(UPDATE_LEGACY_URL, timeout=5) as resp:
                        version_distante = resp.read().decode("utf-8").strip()
                    if version_distante:
                        infos = {"version": version_distante}
                except Exception:
                    infos = None

            if infos and infos.get("version") and est_version_plus_recente(infos["version"], CURRENT_VERSION):
                self.after(0, lambda: self.afficher_alerte_maj(infos))
                return
            if manuel:
                self.after(0, self.afficher_a_jour)

        threading.Thread(target=t, daemon=True).start()

    def afficher_a_jour(self):
        """Message affiché uniquement lors d'une vérification manuelle
        quand aucune mise à jour n'est disponible."""
        T = T_dict(self.config["language"])
        messagebox.showinfo(T.get("update_title", "Mise à jour"),
                             T.get("up_to_date_msg", "AperMusic est à jour (v{}).").format(CURRENT_VERSION))

    def afficher_alerte_maj(self, infos):
        """
        Affiche une fenêtre de mise à jour plus riche qu'une simple
        messagebox : version disponible, notes de version (si fournies
        par le manifeste), et actions (télécharger/installer ou ouvrir
        la page, plus tard, ignorer cette version précise).
        """
        T = T_dict(self.config["language"])
        nv = infos.get("version", "?")

        # L'utilisateur peut ignorer définitivement UNE version précise
        if self.config.get("skip_update_version") == nv:
            return

        fenetre = ctk.CTkToplevel(self)
        fenetre.title(T.get("update_title", "Mise à jour"))
        fenetre.geometry("420x380")
        fenetre.resizable(False, False)
        fenetre.attributes("-topmost", True)
        fenetre.grab_set()  # Modal : évite les clics multiples pendant la mise à jour

        ctk.CTkLabel(fenetre, text="🎵 AperMusic", font=("Segoe UI", 20, "bold"),
                     text_color=("#9333ea", "#d8b4fe")).pack(pady=(25, 5))
        ctk.CTkLabel(fenetre, text=T.get("update_msg", "Une nouvelle version ({}) est disponible !").format(nv),
                     font=("Segoe UI", 14), wraplength=360).pack(pady=(0, 15))

        changelog = infos.get("changelog")
        if changelog:
            box = ctk.CTkTextbox(fenetre, height=110, corner_radius=8, wrap="word")
            box.pack(fill="x", padx=25, pady=(0, 15))
            box.insert("1.0", changelog)
            box.configure(state="disabled")

        if sys.platform == "win32":
            url_directe = infos.get("url_windows")
        elif sys.platform == "darwin":
            url_directe = infos.get("url_macos")
        else:
            url_directe = infos.get("url_linux")
        peut_auto_update = bool(getattr(sys, "frozen", False) and url_directe)

        lbl_statut = ctk.CTkLabel(fenetre, text="", font=("Segoe UI", 11), text_color=("#4b5563", "#9ca3af"))
        barre = ctk.CTkProgressBar(fenetre, height=10, progress_color="#a855f7")
        barre.set(0)

        def lancer_auto_update():
            barre.pack(fill="x", padx=25, pady=(5, 5))
            lbl_statut.pack()
            btn_dl.configure(state="disabled")
            threading.Thread(
                target=self._telecharger_et_installer_maj,
                args=(url_directe, barre, lbl_statut, fenetre), daemon=True
            ).start()

        def ouvrir_page():
            webbrowser.open(infos.get("page_url", UPDATE_PAGE_URL))

        def ignorer_version():
            self.config["skip_update_version"] = nv
            self.save_config()
            fenetre.destroy()

        btns = ctk.CTkFrame(fenetre, fg_color="transparent")
        btns.pack(pady=(10, 5))
        if peut_auto_update:
            btn_dl = ctk.CTkButton(btns, text=T.get("update_download", "Télécharger et installer"),
                                    fg_color="#a855f7", hover_color="#9333ea", height=40, corner_radius=10,
                                    command=lancer_auto_update)
        else:
            btn_dl = ctk.CTkButton(btns, text=T.get("update_open_page", "Ouvrir la page de téléchargement"),
                                    fg_color="#a855f7", hover_color="#9333ea", height=40, corner_radius=10,
                                    command=ouvrir_page)
        btn_dl.grid(row=0, column=0, padx=6)

        ctk.CTkButton(btns, text=T.get("update_later", "Plus tard"), fg_color=("#e4e4e7", "#17141f"),
                      text_color=("#111111", "#ffffff"), hover_color=("#d4d4d8", "#221f2e"), height=40, corner_radius=10,
                      command=fenetre.destroy).grid(row=0, column=1, padx=6)

        ctk.CTkButton(fenetre, text=T.get("update_skip", "Ignorer cette version"), fg_color="transparent",
                      text_color=("#6b7280", "#9ca3af"), hover_color=("#f3f4f6", "#17141f"), height=30,
                      command=ignorer_version).pack(pady=(5, 10))

    def _telecharger_et_installer_maj(self, url, barre, lbl_statut, fenetre):
        """
        === NOUVELLE FONCTIONNALITÉ : mise à jour automatique ===
        Télécharge le nouvel exécutable avec suivi de progression RÉEL,
        puis remplace l'exécutable installé et relance l'application.

        Sécurité : le téléchargement se fait dans un fichier TEMPORAIRE.
        Si quoi que ce soit échoue avant la toute dernière étape,
        l'installation existante n'est jamais touchée. Le remplacement de
        l'exe en cours d'exécution utilise la technique du renommage
        (fonctionne sur Windows et POSIX, contrairement à un remplacement
        direct qui échoue souvent sur un fichier verrouillé/en cours
        d'exécution).
        """
        tmp_path = None
        try:
            self.after(0, lambda: lbl_statut.configure(text="Téléchargement..."))
            tmp_path = os.path.join(tempfile.gettempdir(), f"AperMusic_update_{int(time.time())}.tmp")

            def rapport(bloc_num, taille_bloc, taille_totale):
                if taille_totale > 0:
                    ratio = min(1.0, (bloc_num * taille_bloc) / taille_totale)
                    self.after(0, lambda: barre.set(ratio))

            urllib.request.urlretrieve(url, tmp_path, reporthook=rapport)

            if not os.path.exists(tmp_path) or os.path.getsize(tmp_path) < 1024:
                raise IOError("Fichier téléchargé invalide ou trop petit.")

            self.after(0, lambda: lbl_statut.configure(text="Installation..."))
            exe_actuel = os.path.abspath(sys.executable)
            exe_backup = exe_actuel + ".bak"

            # Renommage de l'exe en cours d'exécution vers une sauvegarde,
            # puis copie du nouveau fichier à sa place : cette technique
            # fonctionne même si l'exécutable est activement utilisé.
            try:
                if os.path.exists(exe_backup):
                    os.remove(exe_backup)
                os.rename(exe_actuel, exe_backup)
            except Exception:
                exe_backup = None  # Repli : on tentera quand même la copie directe

            shutil.copy2(tmp_path, exe_actuel)
            os.remove(tmp_path)
            if exe_backup and os.path.exists(exe_backup):
                try:
                    os.remove(exe_backup)
                except Exception:
                    pass  # Sera nettoyé plus tard, pas grave

            self.after(0, lambda: lbl_statut.configure(text="Redémarrage..."))
            self.after(400, lambda: self._relancer_apres_maj(exe_actuel, fenetre))
        except Exception as e:
            err = str(e)
            if tmp_path and os.path.exists(tmp_path):
                try:
                    os.remove(tmp_path)
                except Exception:
                    pass
            self.after(0, lambda: messagebox.showerror(
                "Mise à jour",
                f"Échec de la mise à jour automatique :\n{err}\n\nMerci de télécharger la nouvelle version manuellement.",
                parent=fenetre
            ))
            self.after(0, lambda: lbl_statut.configure(text=""))

    def _relancer_apres_maj(self, exe_path, fenetre):
        fenetre.destroy()
        relaunch_detached(exe_path)
        self.quitter_app()

    def clear_cache(self):
        for f in os.listdir(self.path_musics):
            if f.endswith(".part"):
                os.remove(os.path.join(self.path_musics, f))
        messagebox.showinfo("Cache", "Cleaned!")

    def confirmer_desinstallation(self):
        """
        === NOUVELLE FONCTIONNALITÉ : désinstallation ===
        Ne fait rien (bouton non affiché) si l'application ne tourne pas
        depuis une installation gérée par AperMusic (voir
        est_installation_geree) — sécurité contre la suppression d'un
        dossier utilisateur en mode portable.
        """
        T = T_dict(self.config["language"])
        if not messagebox.askyesno("AperMusic", T.get(
            "confirm_uninstall",
            "Voulez-vous vraiment désinstaller AperMusic ? Vos musiques et playlists ne seront pas supprimées."
        )):
            return
        install_dir = os.path.dirname(os.path.abspath(sys.executable))  # dossier "app" contenant l'exécutable
        lancer_desinstallation_differee(install_dir)
        messagebox.showinfo("AperMusic", T.get("uninstall_msg", "AperMusic va se fermer et se désinstaller."))
        self.quitter_app()

    def create_p_folder(self):
        name = simpledialog.askstring("Playlist", "Folder Name:")
        if name:
            os.makedirs(os.path.join(self.path_playlists, name), exist_ok=True)
            self.load_p_list()

    def load_p_list(self):
        for widget in self.scroll_playlists.winfo_children():
            widget.destroy()
        for d in os.listdir(self.path_playlists):
            if os.path.isdir(os.path.join(self.path_playlists, d)):
                btn = ctk.CTkButton(
                    self.scroll_playlists, text=f"📁 {d}", font=("Segoe UI", 13),
                    anchor="w", fg_color="transparent", text_color=("#111111", "#ffffff"),
                    hover_color=("#f3f4f6", "#17141f"), height=38, corner_radius=6,
                    command=lambda folder_name=d: self.open_p_folder(folder_name)
                )
                btn.pack(fill="x", pady=2)

    def open_p_folder(self, name):
        path = os.path.join(self.path_playlists, name)
        musics = [os.path.join(path, m) for m in os.listdir(path) if m.lower().endswith(MUSIC_EXTENSIONS)]
        if musics:
            self.playlist_display = musics
            self.play(0)
            self.select_frame("player")

    # ========================================================
    # === NOUVELLE FONCTIONNALITÉ : File d'attente (Queue) ===
    # ========================================================
    def ajouter_a_la_queue(self, path):
        """Ajoute un chemin de fichier à la fin de la file d'attente."""
        self.queue.append(path)
        self.rafraichir_queue_ui()  # Redessine la liste ET met à jour le titre "File d'attente (n)"

    def ajouter_lecture_courante_a_la_queue(self):
        """Ajoute la piste en cours de lecture à la file d'attente."""
        chemin = self.chemin_courant()
        if chemin:
            self.ajouter_a_la_queue(chemin)

    def retirer_de_la_queue(self, index):
        """Retire un élément de la file d'attente par son index."""
        if 0 <= index < len(self.queue):
            self.queue.pop(index)
            self.rafraichir_queue_ui()

    def vider_la_queue(self):
        """Vide entièrement la file d'attente."""
        self.queue = []
        self.rafraichir_queue_ui()

    def jouer_depuis_la_queue(self, index):
        """Lance immédiatement la lecture d'un morceau choisi dans la file
        d'attente (et le retire de la file, comme s'il venait d'être joué)."""
        if 0 <= index < len(self.queue):
            chemin = self.queue.pop(index)
            self.rafraichir_queue_ui()
            self._lire_chemin_prioritaire(chemin)

    def _lire_chemin_prioritaire(self, chemin):
        """Joue un chemin de fichier donné, qu'il fasse partie ou non de la
        playlist actuellement affichée (utilisé par la file d'attente)."""
        if chemin in self.playlist_display:
            self.play(self.playlist_display.index(chemin))
        else:
            self.jouer_chemin_direct(chemin)

    def rafraichir_queue_ui(self):
        """Redessine la liste visuelle de la file d'attente dans l'onglet Queue."""
        T = T_dict(self.config["language"])
        # === CORRECTIF BUG : purge défensive des morceaux supprimés entre-temps ===
        # Sans cela, un morceau supprimé du disque restait cliquable dans la file
        # d'attente et provoquait un échec silencieux de lecture.
        self.queue = [c for c in self.queue if os.path.exists(c)]
        self.lbl_queue_title.configure(text=f"{T.get('queue', 'Queue')} ({len(self.queue)})")
        for widget in self.scroll_queue.winfo_children():
            widget.destroy()

        if not self.queue:
            ctk.CTkLabel(self.scroll_queue, text=T.get("queue_empty", "La file d'attente est vide."),
                         font=("Segoe UI", 13), text_color=("#4b5563", "#9ca3af")).pack(pady=20)
            return

        for i, chemin in enumerate(self.queue):
            meta = self.get_cached_metadata(chemin)
            nom_affiche = meta["title"] if meta["title"] else os.path.basename(chemin)
            if meta["artist"]:
                nom_affiche = f'{nom_affiche} — {meta["artist"]}'

            item_frame = ctk.CTkFrame(self.scroll_queue, fg_color="transparent")
            item_frame.pack(fill="x", pady=2)
            btn_track = ctk.CTkButton(
                item_frame, text=f"{i + 1}. {nom_affiche}", font=("Segoe UI", 13), anchor="w",
                fg_color="transparent", text_color=("#111111", "#ffffff"), hover_color=("#f3f4f6", "#17141f"),
                height=38, corner_radius=6, command=lambda idx=i: self.jouer_depuis_la_queue(idx)
            )
            btn_track.pack(side="left", fill="x", expand=True)
            btn_del = ctk.CTkButton(
                item_frame, text="✖", width=38, height=34, corner_radius=6,
                fg_color=NEON["danger_soft"], text_color="#f43f5e", hover_color=NEON["danger_soft_hover"],
                command=lambda idx=i: self.retirer_de_la_queue(idx)
            )
            btn_del.pack(side="right", padx=5)

    def toggle_favorites(self):
        T = T_dict(self.config["language"])
        src = self.chemin_courant()
        if not src:
            messagebox.showwarning("Favorites", T["fav_err"])
            return
        destination = os.path.join(self.path_favorites, os.path.basename(src))
        if os.path.exists(destination):
            try:
                os.remove(destination)
                messagebox.showinfo("Favorites", T["fav_del"])
                self.maj_ui_coeur()
            except Exception as e:
                messagebox.showerror("Error", f"Impossible de supprimer : {e}")
        else:
            try:
                os.makedirs(self.path_favorites, exist_ok=True)
                shutil.copy2(src, destination)
                messagebox.showinfo("Favorites", T["fav_success"])
                self.maj_ui_coeur()
            except Exception as e:
                messagebox.showerror("Error", f"Impossible de copier : {e}")

    def maj_ui_coeur(self):
        # === CORRECTIF BUG : reflète aussi le statut Favori d'un morceau hors contexte ===
        src = self.chemin_courant()
        if not src:
            self.btn_fav.configure(text="❤️", fg_color=NEON["danger_soft"], text_color="#f43f5e")
            return
        destination = os.path.join(self.path_favorites, os.path.basename(src))
        if os.path.exists(destination):
            self.btn_fav.configure(text="💔", fg_color="#f43f5e", text_color="#ffffff")
        else:
            self.btn_fav.configure(text="❤️", fg_color=NEON["danger_soft"], text_color="#f43f5e")

    def add_to_playlist_folder(self):
        # === CORRECTIF BUG : fonctionne aussi pour un morceau lu hors contexte ===
        src = self.chemin_courant()
        if not src:
            return
        folders = [d for d in os.listdir(self.path_playlists) if os.path.isdir(os.path.join(self.path_playlists, d))]
        if not folders:
            return
        target = simpledialog.askstring("Copy", f"Target Folder ({', '.join(folders)}):")
        if target in folders:
            shutil.copy2(src, os.path.join(self.path_playlists, target, os.path.basename(src)))
            messagebox.showinfo("OK", T_dict(self.config["language"])["copy_success"])

    def select_frame(self, name):
        for f in self.frames.values():
            f.grid_forget()
        self.frames[name].grid(row=0, column=0, sticky="nsew", padx=15, pady=15)
        for k, b in self.nav_btns.items():
            if k == name:
                b.configure(fg_color=("#a855f7", "#a855f7"), text_color="white")
            else:
                b.configure(fg_color="transparent", text_color=("#4b5563", "#9ca3af"))
        if name == "playlists":
            self.load_p_list()

    def play(self, index, start=0):
        """Joue le morceau à l'index donné dans la playlist actuellement
        affichée (bibliothèque, playlist ou résultats de recherche)."""
        if 0 <= index < len(self.playlist_display):
            self.index_actuel = index
            self.chemin_hors_contexte = None
            self._charger_et_jouer(self.playlist_display[index], start)

    def jouer_chemin_direct(self, chemin, start=0):
        """
        === CORRECTIF BUG : la file d'attente polluait la playlist ===
        Avant ce correctif, jouer un morceau de la file d'attente qui
        n'appartenait pas à la playlist actuellement affichée l'ajoutait
        DÉFINITIVEMENT à self.playlist_display, ce qui faussait ensuite
        la navigation Suivant/Précédent (le morceau restait "collé" à la
        playlist en cours même après avoir changé de contexte).
        Désormais il est joué "hors contexte" (index_actuel=-1,
        chemin_hors_contexte=chemin) sans modifier la playlist affichée.
        """
        if not os.path.exists(chemin):
            return
        self.index_actuel = -1
        self.chemin_hors_contexte = chemin
        self._charger_et_jouer(chemin, start)

    def chemin_courant(self):
        """Retourne le chemin du morceau actuellement chargé (qu'il
        appartienne à la playlist affichée ou qu'il soit lu hors contexte
        via la file d'attente), ou None si rien n'est chargé. À utiliser
        à la place de playlist_display[index_actuel], qui se comportait
        mal dès qu'un morceau était joué hors contexte."""
        if 0 <= self.index_actuel < len(self.playlist_display):
            return self.playlist_display[self.index_actuel]
        return self.chemin_hors_contexte

    def _charger_et_jouer(self, path, start=0, demarrer=True):
        """Cœur commun de lecture (métadonnées + mise à jour de
        l'affichage + lancement de ffplay), partagé par play() et
        jouer_chemin_direct().

        demarrer=False : n'affiche que les infos (titre/pochette/durée)
        SANS lancer la lecture - utilisé uniquement par la reprise de
        session au démarrage (voir restaurer_session), pour ne jamais
        surprendre l'utilisateur avec une lecture audio inattendue."""
        meta = self.get_cached_metadata(path)
        self.duree_totale = meta["duration"] if meta["duration"] else 180

        # Texte principal : "Titre — Artiste" si l'artiste est connu, sinon juste le titre
        texte_titre = meta["title"] if meta["title"] else os.path.basename(path)
        if meta["artist"]:
            texte_titre = f'{texte_titre} — {meta["artist"]}'

        # Sync grande fenêtre + popup mini + barre persistante
        self.lbl_track.configure(text=texte_titre)
        self.lbl_album.configure(text=meta["album"] if meta["album"] else "")
        self.afficher_pochette(meta["cover"])
        self.sld_prog.configure(to=self.duree_totale)
        self.bottombar_lbl_track.configure(text=texte_titre)
        self.bottombar_sld_prog.configure(to=self.duree_totale)
        if self.mini_window:
            self.mini_lbl_track.configure(text=texte_titre)
            self.mini_sld_prog.configure(to=self.duree_totale)

        # === NOUVELLE FONCTIONNALITÉ (4.0) : paroles synchronisées ===
        self.lyrics_actuelles = None
        self.lyrics_chemin_charge = None
        self._rafraichir_panneau_paroles()
        if self.lyrics_visible:
            self._lancer_recherche_paroles(path, meta.get("artist", ""), texte_titre, self.duree_totale)

        if demarrer:
            self.btn_play_ui.configure(text="⏸", fg_color="#22d3ee", hover_color="#06b6d4")
            self.bottombar_btn_play.configure(text="⏸")
            if self.mini_window:
                self.mini_btn_play.configure(text="⏸", fg_color="#22d3ee")
            self.execution_ffplay(path, start_sec=start)
            self._enregistrer_lecture(path, texte_titre)
        else:
            self.temps_cumule = start
            self.position_reelle = start
            self._temps_ecoute_comptabilise = start
            self.en_lecture = False
            self.sld_prog.set(start)
            self.bottombar_sld_prog.set(start)
            self.btn_play_ui.configure(text="▶", fg_color="#a855f7", hover_color="#9333ea")
            self.bottombar_btn_play.configure(text="▶")

    # ========================================================
    # === CORRECTIF BUG : méthodes manquantes du panneau de paroles ===
    # ========================================================
    # _charger_et_jouer() (ci-dessus) et boucle_maj() (plus bas) appelaient
    # ces trois méthodes à chaque changement de morceau / chaque tick de
    # lecture, mais elles n'étaient jamais définies nulle part dans la
    # classe : AttributeError immédiat dès qu'un morceau se chargeait
    # (notamment via restaurer_session() au démarrage), d'où le plantage
    # au lancement. Aucun panneau de paroles n'étant construit dans
    # setup_ui(), ces méthodes restent volontairement défensives
    # (hasattr) pour ne rien casser si l'UI ne les affiche pas encore,
    # tout en rendant la fonctionnalité réellement utilisable dès qu'un
    # tel panneau sera ajouté.
    def _rafraichir_panneau_paroles(self):
        """Met à jour l'affichage du panneau de paroles avec le contenu
        actuel de self.lyrics_actuelles (ou un message d'attente/absence)."""
        if not hasattr(self, "txt_lyrics"):
            return  # pas de panneau de paroles dans cette version de l'UI
        T = T_dict(self.config["language"])
        try:
            self.txt_lyrics.configure(state="normal")
            self.txt_lyrics.delete("1.0", "end")
            if self.lyrics_actuelles:
                self.txt_lyrics.insert("1.0", "\n".join(l for _, l in self.lyrics_actuelles))
            else:
                self.txt_lyrics.insert("1.0", T.get("lyrics_none", ""))
            self.txt_lyrics.configure(state="disabled")
        except Exception as e:
            print(f"Paroles (affichage) : {e}")

    def _lancer_recherche_paroles(self, path, artiste, titre, duree):
        """Recherche les paroles synchronisées de path en arrière-plan
        (réseau) et met à jour lyrics_actuelles sans jamais bloquer la
        lecture ni planter si la recherche échoue ou si le morceau a
        changé entre-temps."""
        def t():
            resultat = telecharger_paroles(artiste, titre, duree)
            def appliquer():
                # Le morceau a pu changer pendant la recherche réseau :
                # on n'applique le résultat que s'il correspond toujours
                # au morceau actuellement chargé.
                if self.chemin_courant() != path:
                    return
                self.lyrics_actuelles = resultat
                self.lyrics_chemin_charge = path
                self._rafraichir_panneau_paroles()
            self.after(0, appliquer)
        threading.Thread(target=t, daemon=True).start()

    def _maj_ligne_paroles(self):
        """Appelée à chaque tick de boucle_maj pendant la lecture : met
        en évidence la ligne de paroles correspondant à la position
        actuelle, si un panneau de paroles existe."""
        if not hasattr(self, "txt_lyrics") or not self.lyrics_actuelles:
            return
        try:
            ligne_active = 0
            for i, (ts, _) in enumerate(self.lyrics_actuelles):
                if ts <= self.position_reelle:
                    ligne_active = i
                else:
                    break
            self.txt_lyrics.tag_remove("active", "1.0", "end")
            self.txt_lyrics.tag_add("active", f"{ligne_active + 1}.0", f"{ligne_active + 1}.end")
            self.txt_lyrics.see(f"{ligne_active + 1}.0")
        except Exception as e:
            print(f"Paroles (synchronisation) : {e}")

    def toggle(self):
        if self.en_lecture:
            self.temps_cumule = self.position_reelle
            self.stop_ffplay()
            self.btn_play_ui.configure(text="▶", fg_color="#a855f7", hover_color="#9333ea")
            self.bottombar_btn_play.configure(text="▶")
            if self.mini_window:
                self.mini_btn_play.configure(text="▶", fg_color="#a855f7")
        else:
            # === CORRECTIF BUG : reprise correcte même pour un morceau hors contexte ===
            # Avant : la reprise après pause utilisait playlist_display[index_actuel],
            # ce qui échouait si le morceau en pause avait été lu depuis la file
            # d'attente (index_actuel == -1).
            chemin = self.chemin_courant()
            if chemin:
                self.execution_ffplay(chemin, start_sec=self.temps_cumule)
                self.btn_play_ui.configure(text="⏸", fg_color="#22d3ee", hover_color="#06b6d4")
                self.bottombar_btn_play.configure(text="⏸")
                if self.mini_window:
                    self.mini_btn_play.configure(text="⏸", fg_color="#22d3ee")
            else:
                if self.playlist_full:
                    self.playlist_display = self.playlist_full
                    self.play(0)

    def seek(self, v):
        # === CORRECTIF BUG : le curseur ne fonctionnait pas pour un morceau hors contexte ===
        chemin = self.chemin_courant()
        if chemin:
            cible = float(v)
            self.temps_cumule = cible
            self.temps_debut_lecture = time.time()
            self.execution_ffplay(chemin, start_sec=cible)

    def next(self):
        # === NOUVELLE FONCTIONNALITÉ : File d'attente (priorité sur la lecture normale) ===
        if self.queue:
            chemin_suivant = self.queue.pop(0)
            self.rafraichir_queue_ui()
            self._lire_chemin_prioritaire(chemin_suivant)
            return
        # CORRECTIF BUG : ne pas sortir prématurément si un morceau hors contexte
        # est en cours (playlist_display peut être vide dans ce cas, mais le mode
        # "Répéter un titre" doit quand même pouvoir le relancer, voir plus bas).
        if not self.playlist_display and not self.chemin_hors_contexte:
            return
        if self.repeat_mode == 2:
            # CORRECTIF BUG : self.play(self.index_actuel) échouait silencieusement
            # (index -1 invalide) quand le morceau en cours provenait de la file
            # d'attente. On utilise désormais chemin_courant() pour couvrir les deux cas.
            if self.index_actuel != -1:
                self.play(self.index_actuel)
            elif self.chemin_hors_contexte:
                self.jouer_chemin_direct(self.chemin_hors_contexte)
            return
        if not self.playlist_display:
            return
        if self.shuffle_actif and len(self.playlist_display) > 1:
            prochain_index = random.randint(0, len(self.playlist_display) - 1)
            while prochain_index == self.index_actuel:
                prochain_index = random.randint(0, len(self.playlist_display) - 1)
            self.play(prochain_index)
            return
        prochain_index = self.index_actuel + 1
        if prochain_index >= len(self.playlist_display):
            if self.repeat_mode == 1:
                self.play(0)
            else:
                self.stop_ffplay()
                self.btn_play_ui.configure(text="▶", fg_color="#a855f7", hover_color="#9333ea")
                self.bottombar_btn_play.configure(text="▶")
                if self.mini_window:
                    self.mini_btn_play.configure(text="▶", fg_color="#a855f7")
        else:
            self.play(prochain_index)

    def prev(self):
        if not self.playlist_display:
            return
        if self.index_actuel > 0:
            self.play(self.index_actuel - 1)
        elif self.repeat_mode == 1:
            self.play(len(self.playlist_display) - 1)

    def play_from_lib_path(self, target_path):
        for i, p in enumerate(self.playlist_full):
            if p == target_path:
                self.playlist_display = self.playlist_full
                self.play(i)
                self.select_frame("player")
                break

    def rafraichir_bibliotheque(self):
        self.playlist_full = []
        if os.path.exists(self.path_musics):
            for f in os.listdir(self.path_musics):
                if f.lower().endswith(MUSIC_EXTENSIONS):
                    self.playlist_full.append(os.path.join(self.path_musics, f))
        self.filtrer_bibliotheque()

    # ========================================================
    # === NOUVELLE FONCTIONNALITÉ : import manuel + glisser-déposer ===
    # ========================================================
    def importer_fichiers_dialogue(self):
        """Ouvre un sélecteur de fichiers pour importer manuellement des
        morceaux dans la Bibliothèque (utile quand tkinterdnd2 n'est pas
        installé, ou simplement en complément du glisser-déposer)."""
        chemins = filedialog.askopenfilenames(
            title="Importer des fichiers audio",
            filetypes=[("Fichiers audio", " ".join(f"*{ext}" for ext in MUSIC_EXTENSIONS)),
                       ("Tous les fichiers", "*.*")]
        )
        if chemins:
            self._importer_fichiers(list(chemins))

    def _on_files_dropped(self, event):
        """Callback tkinterdnd2 : filtre les fichiers audio parmi ceux
        déposés (le drop peut aussi contenir des dossiers ou d'autres
        types de fichiers, qui sont simplement ignorés)."""
        try:
            chemins = self.tk.splitlist(event.data)
        except Exception:
            chemins = [event.data]
        fichiers_audio = [c for c in chemins if os.path.isfile(c) and c.lower().endswith(MUSIC_EXTENSIONS)]
        if fichiers_audio:
            self._importer_fichiers(fichiers_audio)

    def _importer_fichiers(self, chemins):
        """Copie chaque fichier dans le dossier Musics (en arrière-plan,
        pour ne pas geler l'UI sur de gros fichiers ou plusieurs
        morceaux), puis rafraîchit la Bibliothèque une fois terminé."""
        def t():
            erreurs = []
            for src in chemins:
                try:
                    dst = os.path.join(self.path_musics, os.path.basename(src))
                    if os.path.abspath(src) != os.path.abspath(dst):
                        shutil.copy2(src, dst)
                except Exception as e:
                    erreurs.append(f"{os.path.basename(src)} : {e}")
            self.after(0, self.rafraichir_bibliotheque)
            if erreurs:
                msg = "\n".join(erreurs)
                self.after(0, lambda: messagebox.showerror("AperMusic", f"Certains fichiers n'ont pas pu être importés :\n{msg}"))
        threading.Thread(target=t, daemon=True).start()

    def filtrer_bibliotheque(self):
        mot_cle = self.ent_filter.get().lower().strip()
        for widget in self.scroll_lib.winfo_children():
            widget.destroy()

        for p in self.playlist_full:
            nom = os.path.basename(p)
            if not mot_cle or mot_cle in nom.lower():
                item_frame = ctk.CTkFrame(self.scroll_lib, fg_color="transparent")
                item_frame.pack(fill="x", pady=2)
                btn_track = ctk.CTkButton(
                    item_frame, text=f"🎵 {nom}", font=("Segoe UI", 13), anchor="w", fg_color="transparent",
                    text_color=("#111111", "#ffffff"), hover_color=("#f3f4f6", "#17141f"), height=38, corner_radius=6,
                    command=lambda track_path=p: self.play_from_lib_path(track_path)
                )
                btn_track.pack(side="left", fill="x", expand=True)
                # CORRECTIF BUG (affichage) : le bouton Supprimer doit être packé
                # EN PREMIER parmi les widgets côté droit pour rester à l'extrême
                # bord droit (sa position d'origine, avant l'ajout du bouton Queue).
                btn_del = ctk.CTkButton(
                    item_frame, text="🗑️", width=38, height=34, corner_radius=6,
                    fg_color=NEON["danger_soft"], text_color="#f43f5e", hover_color=NEON["danger_soft_hover"],
                    command=lambda path_to_del=p: self.supprimer_chanson(path_to_del)
                )
                btn_del.pack(side="right", padx=5)
                # === NOUVELLE FONCTIONNALITÉ : File d'attente (Queue) : ajout rapide depuis la bibliothèque ===
                btn_queue = ctk.CTkButton(
                    item_frame, text="➕", width=38, height=34, corner_radius=6,
                    fg_color=("#e4e4e7", "#17141f"), text_color=("#111111", "#ffffff"), hover_color=("#d4d4d8", "#221f2e"),
                    command=lambda path_to_add=p: self.ajouter_a_la_queue(path_to_add)
                )
                btn_queue.pack(side="right", padx=(0, 5))

    def supprimer_chanson(self, chemin_fichier):
        T = T_dict(self.config["language"])
        if messagebox.askyesno("AperMusic", T["confirm_del"]):
            # === CORRECTIF BUG (affichage) : chemin_courant() couvre aussi le cas
            # où le morceau supprimé est lu "hors contexte" (depuis la file
            # d'attente), ce que l'ancienne condition ne détectait pas.
            if self.chemin_courant() == chemin_fichier:
                self.stop_ffplay()
                self.index_actuel = -1
                self.chemin_hors_contexte = None
                self.lbl_track.configure(text=T["title_none"])
                # CORRECTIF BUG (affichage) : avant, l'album et la pochette du
                # morceau supprimé restaient affichés malgré le titre "Aucun titre".
                self.lbl_album.configure(text="")
                self.afficher_pochette(None)
                if self.mini_window:
                    self.mini_lbl_track.configure(text=T["title_none"])

            # CORRECTIF BUG : retire aussi ce morceau d'une file d'attente en
            # cours, pour éviter une entrée fantôme menant à un fichier supprimé.
            if chemin_fichier in self.queue:
                self.queue = [c for c in self.queue if c != chemin_fichier]
                self.rafraichir_queue_ui()
            # CORRECTIF (nettoyage mémoire) : purge le cache de métadonnées associé
            self.metadata_cache.pop(chemin_fichier, None)

            try:
                if os.path.exists(chemin_fichier):
                    os.remove(chemin_fichier)
                fav_check = os.path.join(self.path_favorites, os.path.basename(chemin_fichier))
                if os.path.exists(fav_check):
                    os.remove(fav_check)
                self.rafraichir_bibliotheque()
            except Exception as e:
                messagebox.showerror("Error", f"Impossible de supprimer le fichier : {e}")

    def scan_home(self):
        def t():
            home = os.path.expanduser("~")
            self.playlist_full = []
            self.after(0, lambda: [w.destroy() for w in self.scroll_lib.winfo_children()])
            for root, _, files in os.walk(home):
                for f in files:
                    if f.lower().endswith(MUSIC_EXTENSIONS):
                        full_path = os.path.join(root, f)
                        self.playlist_full.append(full_path)
                        self.after(0, lambda n=f, path=full_path: self.ajouter_item_scan_ui(n, path))
        threading.Thread(target=t, daemon=True).start()

    def ajouter_item_scan_ui(self, nom, path):
        item_frame = ctk.CTkFrame(self.scroll_lib, fg_color="transparent")
        item_frame.pack(fill="x", pady=2)
        btn_track = ctk.CTkButton(
            item_frame, text=f"🔍 {nom}", font=("Segoe UI", 13), anchor="w", fg_color="transparent",
            text_color=("#111111", "#ffffff"), hover_color=("#f3f4f6", "#17141f"), height=38, corner_radius=6,
            command=lambda tp=path: self.play_from_lib_path(tp)
        )
        btn_track.pack(side="left", fill="x", expand=True)
        # CORRECTIF BUG (affichage) : Supprimer packé en premier pour rester à
        # l'extrême bord droit (cohérent avec la liste de la Bibliothèque).
        btn_del = ctk.CTkButton(
            item_frame, text="🗑️", width=38, height=34, corner_radius=6, fg_color=NEON["danger_soft"], text_color="#f43f5e",
            hover_color=NEON["danger_soft_hover"], command=lambda tp=path: self.supprimer_chanson(tp)
        )
        btn_del.pack(side="right", padx=5)
        # === NOUVELLE FONCTIONNALITÉ : File d'attente (Queue) : ajout rapide depuis le scan Home ===
        btn_queue = ctk.CTkButton(
            item_frame, text="➕", width=38, height=34, corner_radius=6,
            fg_color=("#e4e4e7", "#17141f"), text_color=("#111111", "#ffffff"), hover_color=("#d4d4d8", "#221f2e"),
            command=lambda tp=path: self.ajouter_a_la_queue(tp)
        )
        btn_queue.pack(side="right", padx=(0, 5))

    def download_yt(self):
        q = self.ent_dl.get()
        if q:
            def t():
                opts = {
                    'ffmpeg_location': FFMPEG_BIN, 'format': 'bestaudio/best',
                    'outtmpl': f'{self.path_musics}/%(title)s.%(ext)s',
                    'postprocessors': [{'key': 'FFmpegExtractAudio', 'preferredcodec': 'mp3', 'preferredquality': '192'}]
                }
                try:
                    # CORRECTIF BUG : 'yt_dlp' n'était jamais importé ni lié dans
                    # cette portée (le module est chargé PARESSEUSEMENT via
                    # get_yt_dlp(), voir le commentaire en tête de fichier) :
                    # chaque tentative de téléchargement levait un NameError
                    # silencieusement avalé par le except ci-dessous, donc le
                    # bouton "Download" ne faisait jamais rien.
                    yt_dlp = get_yt_dlp()
                    with yt_dlp.YoutubeDL(opts) as ydl:
                        ydl.download([q if "http" in q else f"ytsearch1:{q}"])
                    self.after(0, self.rafraichir_bibliotheque)
                except Exception as e:
                    print(f"Erreur DL : {e}")
                    self.after(0, lambda err=e: messagebox.showerror("AperMusic", f"Téléchargement impossible :\n{err}"))
            threading.Thread(target=t, daemon=True).start()

    # ========================================================
    # === CORRECTIF BUG : méthode manquante du minuteur de veille ===
    # ========================================================
    def _declencher_fin_minuteur(self):
        """Appelée par boucle_maj quand le minuteur de veille est réglé
        sur "fin du morceau" et que le morceau en cours se termine :
        coupe la lecture et réinitialise le minuteur. Cette méthode était
        appelée mais jamais définie (AttributeError dès que le minuteur
        de veille se déclenchait)."""
        if self.en_lecture:
            self.toggle()
        self.sleep_timer_mode = None
        self.sleep_timer_end_ts = None
        if self.sleep_timer_job:
            try:
                self.after_cancel(self.sleep_timer_job)
            except Exception:
                pass
            self.sleep_timer_job = None
        T = T_dict(self.config["language"])
        try:
            messagebox.showinfo("AperMusic", T.get("sleep_active_msg", ""))
        except Exception as e:
            print(f"Minuteur de veille (notification) : {e}")

    def boucle_maj(self):
        if self.en_lecture and self.process_ffplay:
            if self.process_ffplay.poll() is not None:
                self.process_ffplay = None
                self.en_lecture = False
                self.next()
            else:
                self.position_reelle = self.temps_cumule + (time.time() - self.temps_debut_lecture)
                if self.position_reelle > self.duree_totale:
                    self.position_reelle = self.duree_totale

                self._comptabiliser_temps_ecoute()

                # === NOUVELLE FONCTIONNALITÉ (4.0) : crossfade ===
                # Déclenche le morceau suivant un peu AVANT la fin
                # naturelle du morceau courant (qui se termine déjà en
                # fondu de sortie, voir execution_ffplay), pour que le
                # fondu d'entrée du morceau suivant démarre presque
                # immédiatement après plutôt qu'après un silence complet.
                crossfade_s = self.config.get("crossfade_seconds", 0.0)
                if (crossfade_s > 0 and not self._crossfade_declenche and self.duree_totale > 0
                        and self.repeat_mode != 2
                        and (self.duree_totale - self.position_reelle) <= min(crossfade_s, self.duree_totale)):
                    self._crossfade_declenche = True
                    self.next()
                    self.after(400, self.boucle_maj)
                    return

                self._maj_ligne_paroles()
                self._synchroniser_widgets_lecture()

                # === NOUVELLE FONCTIONNALITÉ (4.0) : minuteur de veille ===
                if self.sleep_timer_mode == "end_track" and self.position_reelle >= self.duree_totale - 0.5:
                    self._declencher_fin_minuteur()
        self.after(400, self.boucle_maj)

    def _synchroniser_widgets_lecture(self):
        """Met à jour en une seule fois les TROIS affichages "en cours de
        lecture" possibles : fenêtre principale, popup Mode Mini, et
        barre "En cours de lecture" persistante (voir setup_ui)."""
        self.sld_prog.set(self.position_reelle)
        self.bottombar_sld_prog.set(self.position_reelle)
        if self.mini_window:
            self.mini_sld_prog.set(self.position_reelle)
        m_c, s_c = divmod(int(self.position_reelle), 60)
        m_t, s_t = divmod(int(self.duree_totale), 60)
        if self.mode_temps_restant:
            restant = max(0, int(self.duree_totale - self.position_reelle))
            m_r, s_r = divmod(restant, 60)
            txt_time = f"-{m_r:02d}:{s_r:02d} / {m_t:02d}:{s_t:02d}"
        else:
            txt_time = f"{m_c:02d}:{s_c:02d} / {m_t:02d}:{s_t:02d}"
        self.lbl_time.configure(text=txt_time)
        self.bottombar_lbl_time.configure(text=txt_time)
        if self.mini_window:
            self.mini_lbl_time.configure(text=txt_time)

    def _comptabiliser_temps_ecoute(self):
        """=== NOUVELLE FONCTIONNALITÉ (4.0) : statistiques d'écoute ===
        Additionne le temps RÉELLEMENT écouté (et non le temps de pause)
        depuis le dernier passage de la boucle. Les sauts de position
        (recherche, changement de morceau) sont ignorés pour ne pas
        fausser le compteur."""
        delta = self.position_reelle - self._temps_ecoute_comptabilise
        if 0 < delta < 2.0:
            self.stats["total_seconds"] = self.stats.get("total_seconds", 0.0) + delta
        self._temps_ecoute_comptabilise = self.position_reelle

    # ========================================================
    # === NOUVELLE FONCTIONNALITÉ (4.0) : historique + statistiques ===
    # ========================================================
    def _enregistrer_lecture(self, chemin, titre_affiche):
        """Ajoute une entrée d'historique et incrémente le compteur de
        lectures de ce morceau. Appelé UNE FOIS par démarrage effectif
        de lecture (pas pour le simple affichage de reprise de session)."""
        self.historique.insert(0, {"path": chemin, "title": titre_affiche, "ts": time.time()})
        del self.historique[200:]  # ne garde qu'un historique raisonnable
        self.stats.setdefault("plays", {})
        self.stats["plays"][chemin] = self.stats["plays"].get(chemin, 0) + 1
        self._sauvegarder_historique()
        self._sauvegarder_stats()
        if hasattr(self, "rafraichir_historique_ui"):
            self.rafraichir_historique_ui()

    def _sauvegarder_historique(self):
        try:
            with open(self.path_history, "w", encoding="utf-8") as f:
                json.dump(self.historique, f)
        except Exception as e:
            print(f"Historique non sauvegardé : {e}")

    def _sauvegarder_stats(self):
        try:
            with open(self.path_stats, "w", encoding="utf-8") as f:
                json.dump(self.stats, f)
        except Exception as e:
            print(f"Statistiques non sauvegardées : {e}")

    # ========================================================
    # === NOUVELLE FONCTIONNALITÉ (4.0) : reprise de session ===
    # ========================================================
    def sauvegarder_session(self):
        """Mémorise le morceau en cours et sa position pour les restaurer
        (en pause, SANS relancer la lecture) au prochain lancement."""
        chemin = self.chemin_courant()
        self.config["last_track_path"] = chemin or ""
        self.config["last_track_position"] = self.position_reelle if chemin else 0.0
        self.save_config()
        self._sauvegarder_historique()
        self._sauvegarder_stats()

    def restaurer_session(self):
        if not self.config.get("resume_last_track", True):
            return
        chemin = self.config.get("last_track_path") or ""
        if not chemin or not os.path.exists(chemin):
            return
        position = float(self.config.get("last_track_position", 0.0) or 0.0)
        if chemin in self.playlist_full:
            self.playlist_display = self.playlist_full
            self.index_actuel = self.playlist_full.index(chemin)
            self.chemin_hors_contexte = None
        else:
            self.index_actuel = -1
            self.chemin_hors_contexte = chemin
        self._charger_et_jouer(chemin, start=position, demarrer=False)

    def quitter_app(self):
        print("Fermeture de l'application...")
        # === CORRECTIF (session) : mémorise la position pour la reprise ===
        self.sauvegarder_session()
        self._arreter_hotkeys_globales()
        self.stop_ffplay()
        # CORRECTIF BUG (sécurité) : on ne tue plus tous les processus
        # 'ffplay' du système - stop_ffplay() a déjà terminé PROPREMENT
        # le seul processus géré par AperMusic (voir commentaire ci-dessus).
        if self._tray_icon is not None:
            try:
                self._tray_icon.stop()
            except Exception:
                pass
        self.destroy()
        sys.exit(0)


def launch_gui(installation_dir):
    app = AperMusic(override_dir=installation_dir)
    app.mainloop()


if __name__ == "__main__":
    ensure_installed()  # Auto-installation self-contained (build --onefile uniquement)

    default_installation_dir = os.path.join(os.path.expanduser("~"), "AperMusic")
    global_settings_path = os.path.join(default_installation_dir, "Settings.json")
    if "AperMusic_RUNNING" in os.environ or os.path.exists(global_settings_path) or getattr(sys, "frozen", False):
        os.environ["AperMusic_RUNNING"] = "true"
        app = AperMusic(override_dir=default_installation_dir)
        app.mainloop()
    else:
        try:
            import customtkinter
        except ImportError:
            print("Installation temporaire de l'interface graphique...")
            subprocess.check_call([sys.executable, "-m", "pip", "install", "customtkinter"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        launch_gui(default_installation_dir)
