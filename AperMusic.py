import os
import sys
import json
import shutil
import subprocess
import threading
import time
import urllib.request
import random
from pathlib import Path
from tkinter import messagebox, simpledialog

# =====================================================================
# PARTIE 1 : L'INSTALLATEUR 
# =====================================================================

LOCALES = {
    "Français": {
        "title": "AperMusic — SETUP", "welcome": "Installation de AperMusic", "btn_next": "Suivant",
        "btn_browse": "Parcourir", "btn_install": "Installer l'application", "select_lang": "Sélectionnez votre langue :",
        "select_path": "Choisir le dossier de destination :", "status_init": "Initialisation...",
        "status_dir": "Création du dossier...", "status_copy": "Copie des fichiers...",
        "status_verif": "Vérification de {}...", "status_installing": "Configuration de {}...",
        "status_err": "Erreur : {}", "status_success": "Installation réussie !",
        "err_path": "Dossier invalide.", "main_err": "Erreur de lancement"
    },
    "English": {
        "title": "AperMusic — SETUP", "welcome": "AperMusic Installation", "btn_next": "Next",
        "btn_browse": "Browse", "btn_install": "Install Application", "select_lang": "Select language:",
        "select_path": "Destination folder:", "status_init": "Initializing...",
        "status_dir": "Creating folder...", "status_copy": "Copying files...",
        "status_verif": "Checking {}...", "status_installing": "Configuring {}...",
        "status_err": "Error: {}", "status_success": "Installation successful!",
        "err_path": "Invalid folder.", "main_err": "Launch error"
    },
    "Español": {
        "title": "AperMusic — SETUP", "welcome": "Instalación de AperMusic", "btn_next": "Siguiente",
        "btn_browse": "Examinar", "btn_install": "Instalar Aplicación", "select_lang": "Seleccione idioma:",
        "select_path": "Carpeta de destino:", "status_init": "Inicializando...",
        "status_dir": "Creando carpeta...", "status_copy": "Copiando archivos...",
        "status_verif": "Verificando {}...", "status_installing": "Configurando {}...",
        "status_err": "Error: {}", "status_success": "¡Instalación completada!",
        "err_path": "Carpeta inválida.", "main_err": "Error de inicio"
    },
    "Italiano": {
        "title": "AperMusic — SETUP", "welcome": "Installazione AperMusic", "btn_next": "Avanti",
        "btn_browse": "Sfoglia", "btn_install": "Installa App", "select_lang": "Seleziona lingua:",
        "select_path": "Cartella di destinazione:", "status_init": "Inizializzazione...",
        "status_dir": "Creazione cartella...", "status_copy": "Copia file...",
        "status_verif": "Verifica {}...", "status_installing": "Configurazione {}...",
        "status_err": "Errore: {}", "status_success": "Installazione riuscita!",
        "err_path": "Cartella non valida.", "main_err": "Errore di avvio"
    },
    "Deutsch": {
        "title": "AperMusic — SETUP", "welcome": "AperMusic Installation", "btn_next": "Weiter",
        "btn_browse": "Durchsuchen", "btn_install": "Installieren", "select_lang": "Sprache wählen:",
        "select_path": "Zielordner:", "status_init": "Initialisierung...",
        "status_dir": "Ordner erstellen...", "status_copy": "Dateien kopieren...",
        "status_verif": "Überprüfe {}...", "status_installing": "Konfiguriere {}...",
        "status_err": "Fehler: {}", "status_success": "Installation erfolgreich!",
        "err_path": "Ungültiger Ordner.", "main_err": "Startfehler"
    },
    "Português": {
        "title": "AperMusic — SETUP", "welcome": "Instalação AperMusic", "btn_next": "Avançar",
        "btn_browse": "Procurar", "btn_install": "Instalar", "select_lang": "Selecione o idioma:",
        "select_path": "Pasta de destino:", "status_init": "Inicializando...",
        "status_dir": "Criando pasta...", "status_copy": "Copiando arquivos...",
        "status_verif": "Verificando {}...", "status_installing": "Configurando {}...",
        "status_err": "Erro: {}", "status_success": "Instalação concluída!",
        "err_path": "Pasta inválida.", "main_err": "Erro ao iniciar"
    },
    "Nederlands": {
        "title": "AperMusic — SETUP", "welcome": "AperMusic Installatie", "btn_next": "Volgende",
        "btn_browse": "Bladeren", "btn_install": "Installeren", "select_lang": "Kies taal:",
        "select_path": "Doelmap:", "status_init": "Initialiseren...",
        "status_dir": "Map aanmaken...", "status_copy": "Bestanden kopiëren...",
        "status_verif": "Controleren {}...", "status_installing": "Configureren {}...",
        "status_err": "Fout: {}", "status_success": "Installatie succesvol!",
        "err_path": "Ongeldige map.", "main_err": "Opstartfout"
    }
}

DEPENDENCIES = ["customtkinter", "yt-dlp", "mutagen"]

def launch_gui(default_target_dir):
    import customtkinter as ctk
    from tkinter import filedialog

    ctk.set_appearance_mode("dark")
    ctk.set_default_color_theme("blue")

    root = ctk.CTk()
    root.title("AperMusic - Setup")
    root.geometry("550x380")
    root.resizable(False, False)

    available_locales = list(LOCALES.keys())
    lang_var = ctk.StringVar(value=available_locales[0])
    path_var = ctk.StringVar(value=default_target_dir)
    texts = LOCALES[available_locales[0]]

    card = ctk.CTkFrame(root, fg_color=("#f4f4f6", "#1e1e24"), corner_radius=20)
    card.pack(fill="both", expand=True, padx=25, pady=25)

    step_frame = ctk.CTkFrame(card, fg_color="transparent")
    step_frame.pack(fill="both", expand=True, padx=20, pady=20)

    def clear_frame():
        for widget in step_frame.winfo_children():
            widget.destroy()

    def show_step_1():
        clear_frame()
        lbl_title = ctk.CTkLabel(step_frame, text="AperMusic CORE", font=("Segoe UI", 24, "bold"), text_color=("#1d4ed8", "#60a5fa"))
        lbl_title.pack(pady=(20, 20))
        lbl_lang = ctk.CTkLabel(step_frame, text="Select language / Choisissez la langue :", font=("Segoe UI", 13))
        lbl_lang.pack(pady=5)
        combo_lang = ctk.CTkComboBox(step_frame, values=available_locales, variable=lang_var, width=140, height=35, corner_radius=8)
        combo_lang.pack(pady=15)
        btn_next = ctk.CTkButton(step_frame, text="Suivant →", font=("Segoe UI", 13, "bold"), height=40, width=120, corner_radius=10, command=show_step_2)
        btn_next.pack(side="bottom", pady=10)

    def show_step_2():
        nonlocal texts
        texts = LOCALES[lang_var.get()]
        clear_frame()
        lbl_title = ctk.CTkLabel(step_frame, text=texts["welcome"], font=("Segoe UI", 20, "bold"), text_color=("#1d4ed8", "#60a5fa"))
        lbl_title.pack(pady=(15, 20))
        lbl_path = ctk.CTkLabel(step_frame, text=texts["select_path"], font=("Segoe UI", 13))
        lbl_path.pack(anchor="w", padx=5, pady=5)
        path_frame = ctk.CTkFrame(step_frame, fg_color="transparent")
        path_frame.pack(fill="x", pady=5)
        entry_path = ctk.CTkEntry(path_frame, textvariable=path_var, height=40, corner_radius=8)
        entry_path.pack(side="left", fill="x", expand=True, padx=(0, 10))

        def browse_folder():
            folder = filedialog.askdirectory(initialdir=path_var.get())
            if folder: path_var.set(folder)

        btn_browse = ctk.CTkButton(path_frame, text=texts["btn_browse"], width=90, height=40, corner_radius=8, fg_color=("#e4e4e7", "#2d2d34"), text_color=("#111111", "#ffffff"), hover_color=("#d4d4d8", "#3f3f46"), command=browse_folder)
        btn_browse.pack(side="right")
        btn_install = ctk.CTkButton(step_frame, text=texts["btn_install"], font=("Segoe UI", 14, "bold"), height=45, corner_radius=10, fg_color="#2563eb", hover_color="#1d4ed8", command=show_step_3)
        btn_install.pack(side="bottom", fill="x", pady=10)

    def show_step_3():
        target_dir = path_var.get().strip()
        if not target_dir:
            messagebox.showerror("Error", texts["err_path"])
            return

        clear_frame()
        lbl_title = ctk.CTkLabel(step_frame, text=texts["title"], font=("Segoe UI", 20, "bold"), text_color=("#1d4ed8", "#60a5fa"))
        lbl_title.pack(pady=(20, 10))
        status_label = ctk.CTkLabel(step_frame, text=texts["status_init"], font=("Segoe UI", 13), text_color=("#4b5563", "#9ca3af"))
        status_label.pack(pady=5)
        progress_bar = ctk.CTkProgressBar(step_frame, height=12, corner_radius=6, progress_color="#2563eb")
        progress_bar.set(0)
        progress_bar.pack(fill="x", pady=25, padx=10)

        def thread_process():
            total_actions = 2 + len(DEPENDENCIES)
            current_action = 0

            status_label.configure(text=texts["status_dir"])
            try:
                os.makedirs(target_dir, exist_ok=True)
            except Exception as e:
                status_label.configure(text=texts["status_err"].format(e))
                return
            
            current_action += 1
            progress_bar.set(current_action / total_actions)
            root.update_idletasks()

            status_label.configure(text=texts["status_copy"])
            root.update_idletasks()
            try:
                current_file = __file__
                with open(current_file, "r", encoding="utf-8") as f:
                    content = f.read()
                
                app_code = content.split("# APP_START_MARKER")[-1]
                
                output_path = os.path.join(target_dir, "AperMusic.py")
                with open(output_path, "w", encoding="utf-8") as f:
                    f.write("#!/usr/bin/env python3\n# Code genere automatiquement\n" + app_code)

                source_dir = os.path.dirname(os.path.abspath(current_file))
                extensions_a_copier = [".wav", ".png", ".jpg", ".json", ".ico"]
                for fichier in os.listdir(source_dir):
                    if any(fichier.lower().endswith(ext) for ext in extensions_a_copier) and fichier != os.path.basename(current_file):
                        shutil.copy(os.path.join(source_dir, fichier), os.path.join(target_dir, fichier))
            except Exception as e:
                status_label.configure(text=texts["status_err"].format(e))
                return

            current_action += 1
            progress_bar.set(current_action / total_actions)
            root.update_idletasks()

            for package in DEPENDENCIES:
                clean_name = package.replace("-", "_").split('>')[0].split('=')[0].strip()
                status_label.configure(text=texts["status_verif"].format(package))
                root.update_idletasks()
                try:
                    __import__(clean_name)
                except ImportError:
                    status_label.configure(text=texts["status_installing"].format(package))
                    root.update_idletasks()
                    try:
                        subprocess.check_call([sys.executable, "-m", "pip", "install", package],
                                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                    except subprocess.CalledProcessError:
                        status_label.configure(text=texts["status_err"].format(f"pip install {package}"))
                        return
                        
                current_action += 1
                progress_bar.set(current_action / total_actions)
                root.update_idletasks()

            status_label.configure(text=texts["status_success"])
            root.after(1000, lambda: start_program(target_dir))

        def start_program(folder):
            script_path = os.path.join(folder, "AperMusic.py")
            if os.path.exists(script_path):
                try:
                    env = os.environ.copy()
                    env["AperMusic_RUNNING"] = "true"
                    subprocess.Popen([sys.executable, script_path], cwd=folder, env=env, start_new_session=True)
                except Exception as e: print(f"Erreur de lancement : {e}")
            root.destroy()

        threading.Thread(target=thread_process, daemon=True).start()

    show_step_1()
    root.mainloop()


# =====================================================================
# PARTIE 2 : L'APPLICATION PRINCIPALE 
# =====================================================================
# APP_START_MARKER

import os
import sys
import json
import shutil
import threading
import subprocess  
import time        
import random
import customtkinter as ctk
import yt_dlp
import urllib.request  
from mutagen.mp3 import MP3
from tkinter import messagebox, simpledialog

CURRENT_VERSION = "2.1.0" 

# Méthode plus sécurisée pour trouver FFmpeg
def get_binary_path(name):
    snap_path = os.environ.get('SNAP')
    if snap_path and os.path.exists(f"{snap_path}/usr/bin/{name}"):
        return f"{snap_path}/usr/bin/{name}"
    return shutil.which(name) or name

FFPLAY_BIN = get_binary_path("ffplay")
FFMPEG_BIN = get_binary_path("ffmpeg")

LANGUAGES = {
    "Français": {
        "player": "Lecteur", "search": "Télécharger", "lib": "Bibliothèque", "playlists": "Playlists", "settings": "Paramètres",
        "theme": "Mode d'apparence", "lang": "Langue", "vol": "Volume par défaut", "cache": "Vider le cache",
        "scan": "Scan complet Home", "add_p": "Ajouter à la Playlist", "title_none": "Aucun titre sélectionné",
        "create_p": "Nouveau dossier", "refresh": "Actualiser", "copy_success": "Fichier copié dans le dossier !",
        "fav_success": "Ajouté aux Favoris !", "fav_del": "Retiré des Favoris !", "fav_err": "Aucun titre en cours de lecture.",
        "update_title": "Mise à jour disponible", "update_msg": "Une nouvelle version ({}) est disponible !",
        "search_holder": "Rechercher dans votre bibliothèque...", "confirm_del": "Voulez-vous vraiment supprimer ce morceau ?"
    },
    "English": {
        "player": "Player", "search": "Download", "lib": "Library", "playlists": "Playlists", "settings": "Settings",
        "theme": "Appearance Mode", "lang": "Language", "vol": "Default Volume", "cache": "Clear Cache",
        "scan": "Deep Scan Home", "add_p": "Add to Playlist", "title_none": "No track selected",
        "create_p": "New Folder", "refresh": "Refresh", "copy_success": "File copied to folder!",
        "fav_success": "Added to Favorites!", "fav_del": "Removed from Favorites!", "fav_err": "No track is playing.",
        "update_title": "Update Available", "update_msg": "A new version ({}) is available!",
        "search_holder": "Search in library...", "confirm_del": "Permanently delete this song?"
    },
    "Español": {
        "player": "Reproductor", "search": "Descargar", "lib": "Biblioteca", "playlists": "Listas", "settings": "Ajustes",
        "theme": "Tema", "lang": "Idioma", "vol": "Volumen", "cache": "Borrar Caché", "scan": "Escanear Inicio", 
        "add_p": "Añadir a Lista", "title_none": "Ningún título", "create_p": "Nueva Lista", "refresh": "Actualizar", 
        "copy_success": "¡Archivo copiado!", "fav_success": "¡A Favoritos!", "fav_del": "¡Eliminado de Favoritos!", 
        "fav_err": "Ninguna pista sonando.", "update_title": "Actualización", "update_msg": "¡Nueva versión ({}) disponible!",
        "search_holder": "Buscar...", "confirm_del": "¿Eliminar esta canción?"
    },
    "Italiano": {
        "player": "Lettore", "search": "Scarica", "lib": "Libreria", "playlists": "Playlist", "settings": "Impostazioni",
        "theme": "Tema", "lang": "Lingua", "vol": "Volume", "cache": "Svuota Cache", "scan": "Scansiona Home", 
        "add_p": "Aggiungi a Playlist", "title_none": "Nessun brano", "create_p": "Nuova Playlist", "refresh": "Aggiorna", 
        "copy_success": "Copiato!", "fav_success": "Nei Preferiti!", "fav_del": "Rimosso dai Preferiti!", 
        "fav_err": "Nessun brano in riproduzione.", "update_title": "Aggiornamento", "update_msg": "Nuova versione ({}) disponibile!",
        "search_holder": "Cerca...", "confirm_del": "Eliminare questo brano?"
    },
    "Deutsch": {
        "player": "Spieler", "search": "Herunterladen", "lib": "Bibliothek", "playlists": "Listen", "settings": "Einstellungen",
        "theme": "Thema", "lang": "Sprache", "vol": "Lautstärke", "cache": "Cache leeren", "scan": "Home Scannen", 
        "add_p": "Zur Playlist", "title_none": "Kein Titel", "create_p": "Neue Playlist", "refresh": "Aktualisieren", 
        "copy_success": "Kopiert!", "fav_success": "Zu Favoriten!", "fav_del": "Aus Favoriten entfernt!", 
        "fav_err": "Kein Titel wird abgespielt.", "update_title": "Update", "update_msg": "Neue Version ({}) verfügbar!",
        "search_holder": "Suchen...", "confirm_del": "Diesen Song löschen?"
    },
    "Português": {
        "player": "Reprodutor", "search": "Baixar", "lib": "Biblioteca", "playlists": "Listas", "settings": "Configurações",
        "theme": "Tema", "lang": "Idioma", "vol": "Volume", "cache": "Limpar Cache", "scan": "Escanear Home", 
        "add_p": "Adicionar", "title_none": "Nenhuma faixa", "create_p": "Nova Lista", "refresh": "Atualizar", 
        "copy_success": "Arquivo copiado!", "fav_success": "Aos Favoritos!", "fav_del": "Removido dos Favoritos!", 
        "fav_err": "Nenhuma faixa em reprodução.", "update_title": "Atualização", "update_msg": "Nova versão ({}) disponível!",
        "search_holder": "Buscar...", "confirm_del": "Excluir esta música?"
    },
    "Nederlands": {
        "player": "Speler", "search": "Downloaden", "lib": "Bibliotheek", "playlists": "Lijsten", "settings": "Instellingen",
        "theme": "Thema", "lang": "Taal", "vol": "Volume", "cache": "Cache wissen", "scan": "Scan Home", 
        "add_p": "Aan lijst toevoegen", "title_none": "Geen titel", "create_p": "Nieuwe lijst", "refresh": "Vernieuwen", 
        "copy_success": "Gekopieerd!", "fav_success": "Bij Favorieten!", "fav_del": "Uit Favorieten verwijderd!", 
        "fav_err": "Geen nummer speelt.", "update_title": "Update", "update_msg": "Nieuwe versie ({}) beschikbaar!",
        "search_holder": "Zoeken...", "confirm_del": "Dit nummer verwijderen?"
    }
}

class AperMusic(ctk.CTk):
    def __init__(self, override_dir=None):
        super().__init__()
        self.title("AperMusic")
        self.geometry("1150x760")

        self.base_dir = override_dir if override_dir else os.path.dirname(os.path.abspath(__file__))
        self.path_settings = os.path.join(self.base_dir, "Settings.json")
        self.path_musics = os.path.join(self.base_dir, "Musics")
        self.path_playlists = os.path.join(self.base_dir, "Playlists")
        self.path_favorites = os.path.join(self.path_playlists, "Favorites")
        
        for d in [self.path_musics, self.path_playlists, self.path_favorites]:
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

        start_wav = os.path.join(self.base_dir, 'start.wav')
        if os.path.exists(start_wav): self.execution_ffplay(start_wav)

        self.playlist_full = []
        self.playlist_display = []
        self.index_actuel = -1
        self.en_lecture = False

        self.setup_ui()
        self.apply_config_to_ui()
        self.rafraichir_bibliotheque()
        self.boucle_maj()
        self.verifier_mise_a_jour_async()
        
        # Interception propre du protocole de fermeture
        self.protocol("WM_DELETE_WINDOW", self.quitter_app)

    def load_config(self):
        default_lang = "English"
        default = {"language": default_lang, "theme": "Light", "volume": 0.7}
        if os.path.exists(self.path_settings):
            try:
                with open(self.path_settings, "r") as f: self.config = json.load(f)
                if self.config["language"] not in LANGUAGES:
                    self.config["language"] = default_lang
            except: self.config = default
        else:
            self.config = default
            self.save_config()
        ctk.set_appearance_mode(self.config["theme"])

    def save_config(self):
        with open(self.path_settings, "w") as f: json.dump(self.config, f, indent=4)

    def execution_ffplay(self, chemin_fichier, start_sec=0):
        self.stop_ffplay()
        vol_ffplay = str(int(self.config["volume"] * 100))
        commande = [FFPLAY_BIN, "-nodisp", "-autoexit", "-ss", str(start_sec), "-volume", vol_ffplay, chemin_fichier]
        try:
            self.process_ffplay = subprocess.Popen(commande, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            self.temps_debut_lecture = time.time()
            self.temps_cumule = start_sec
            self.en_lecture = True
            self.after(100, self.maj_ui_coeur)
        except Exception as e: print(f"Erreur FFplay : {e}")

    def stop_ffplay(self):
        if self.process_ffplay:
            try:
                self.process_ffplay.terminate()
                self.process_ffplay.wait(timeout=1)
            except:
                try: self.process_ffplay.kill()
                except: pass
            self.process_ffplay = None
        self.en_lecture = False

    def setup_ui(self):
        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)

        self.sidebar = ctk.CTkFrame(self, width=220, corner_radius=0, fg_color=("#eaeaff", "#111115"))
        self.sidebar.grid(row=0, column=0, sticky="nsew")
        self.sidebar.pack_propagate(False)
        
        ctk.CTkLabel(self.sidebar, text="Menu", font=("Segoe UI", 30, "bold"), text_color=("#1d4ed8", "#3b82f6")).pack(pady=(35, 30))
        
        self.nav_btns = {}
        for key in ["player", "search", "lib", "playlists", "settings"]:
            btn = ctk.CTkButton(
                self.sidebar, text=key, font=("Segoe UI", 14), 
                fg_color="transparent", text_color=("#4b5563", "#9ca3af"),
                hover_color=("#dbdbf0", "#1e1e24"), anchor="w", height=42, corner_radius=10,
                command=lambda k=key: self.select_frame(k)
            )
            btn.pack(fill="x", padx=15, pady=4)
            self.nav_btns[key] = btn

        self.content_card = ctk.CTkFrame(self, fg_color=("#f4f4f6", "#18181c"), corner_radius=20)
        self.content_card.grid(row=0, column=1, sticky="nsew", padx=20, pady=20)
        self.content_card.grid_columnconfigure(0, weight=1)
        self.content_card.grid_rowconfigure(0, weight=1)

        self.frames = {k: ctk.CTkFrame(self.content_card, fg_color="transparent") for k in ["player", "search", "lib", "playlists", "settings"]}

        # 1. PLAYER
        f_p = self.frames["player"]
        self.track_card = ctk.CTkFrame(f_p, fg_color=("#ffffff", "#22222a"), corner_radius=16, height=180)
        self.track_card.pack(fill="x", padx=60, pady=(80, 20))
        self.track_card.pack_propagate(False)
        
        self.lbl_track = ctk.CTkLabel(self.track_card, text="...", font=("Segoe UI", 22, "bold"), wraplength=550)
        self.lbl_track.pack(expand=True, padx=20, pady=20)
        
        self.sld_prog = ctk.CTkSlider(f_p, from_=0, to=100, height=16, progress_color="#2563eb", command=self.seek)
        self.sld_prog.pack(fill="x", padx=60, pady=10)
        
        self.lbl_time = ctk.CTkLabel(f_p, text="00:00 / 00:00", font=("Segoe UI", 13), cursor="hand2", text_color=("#4b5563", "#9ca3af"))
        self.lbl_time.pack(pady=5)
        self.lbl_time.bind("<Button-1>", lambda e: self.toggle_time_mode())
        
        ctrl = ctk.CTkFrame(f_p, fg_color="transparent")
        ctrl.pack(pady=30)
        
        self.btn_shuffle = ctk.CTkButton(ctrl, text="🔀", width=46, height=46, corner_radius=23, font=("Segoe UI", 14), fg_color=("#e4e4e7", "#2d2d34"), text_color=("#111111", "#ffffff"), hover_color=("#d4d4d8", "#3f3f46"), command=self.toggle_shuffle)
        self.btn_shuffle.grid(row=0, column=0, padx=8)
        
        ctk.CTkButton(ctrl, text="⏮", width=52, height=46, corner_radius=12, font=("Segoe UI", 16), fg_color=("#e4e4e7", "#2d2d34"), text_color=("#111111", "#ffffff"), hover_color=("#d4d4d8", "#3f3f46"), command=self.prev).grid(row=0, column=1, padx=8)
        self.btn_play_ui = ctk.CTkButton(ctrl, text="▶", width=110, height=56, corner_radius=28, font=("Segoe UI", 20, "bold"), fg_color="#2563eb", hover_color="#1d4ed8", command=self.toggle)
        self.btn_play_ui.grid(row=0, column=2, padx=12)
        ctk.CTkButton(ctrl, text="⏭", width=52, height=46, corner_radius=12, font=("Segoe UI", 16), fg_color=("#e4e4e7", "#2d2d34"), text_color=("#111111", "#ffffff"), hover_color=("#d4d4d8", "#3f3f46"), command=self.next).grid(row=0, column=3, padx=8)
        
        self.btn_repeat = ctk.CTkButton(ctrl, text="🔁 Off", width=80, height=46, corner_radius=12, font=("Segoe UI", 13), fg_color=("#e4e4e7", "#2d2d34"), text_color=("#111111", "#ffffff"), hover_color=("#d4d4d8", "#3f3f46"), command=self.cycle_repeat)
        self.btn_repeat.grid(row=0, column=4, padx=8)
        
        action_frame = ctk.CTkFrame(f_p, fg_color="transparent")
        action_frame.pack(pady=10)
        self.btn_add_p = ctk.CTkButton(action_frame, text="+ Playlist", font=("Segoe UI", 13), width=130, height=38, corner_radius=10, fg_color=("#e4e4e7", "#2d2d34"), text_color=("#111111", "#ffffff"), hover_color=("#d4d4d8", "#3f3f46"), command=self.add_to_playlist_folder)
        self.btn_add_p.pack(side="left", padx=6)
        
        self.btn_fav = ctk.CTkButton(action_frame, text="❤️", width=50, height=38, corner_radius=10, font=("Segoe UI", 14), fg_color="#fee2e2", text_color="#ef4444", hover_color="#fca5a5", command=self.toggle_favorites)
        self.btn_fav.pack(side="left", padx=6)

        # 2. BIBLIOTHÈQUE
        f_l = self.frames["lib"]
        lib_top = ctk.CTkFrame(f_l, fg_color="transparent")
        lib_top.pack(fill="x", padx=40, pady=(30, 15))
        
        self.ent_filter = ctk.CTkEntry(lib_top, placeholder_text="Filtrer...", height=40, corner_radius=8)
        self.ent_filter.pack(side="left", fill="x", expand=True, padx=(0, 15))
        self.ent_filter.bind("<KeyRelease>", lambda e: self.filtrer_bibliotheque())
        
        self.btn_scan = ctk.CTkButton(lib_top, text="Scan", width=110, height=40, corner_radius=8, font=("Segoe UI", 13, "bold"), fg_color="#2563eb", hover_color="#1d4ed8", command=self.scan_home)
        self.btn_scan.pack(side="right")
        
        self.scroll_lib = ctk.CTkScrollableFrame(f_l, fg_color=("#ffffff", "#1e1e24"), corner_radius=12)
        self.scroll_lib.pack(expand=True, fill="both", padx=40, pady=(0, 35))

        # 3. PLAYLISTS
        f_pl = self.frames["playlists"]
        p_ctrl = ctk.CTkFrame(f_pl, fg_color="transparent")
        p_ctrl.pack(fill="x", padx=40, pady=(30, 15))
        self.btn_new_p = ctk.CTkButton(p_ctrl, text="+ New", height=40, corner_radius=8, font=("Segoe UI", 13, "bold"), fg_color="#2563eb", hover_color="#1d4ed8", command=self.create_p_folder)
        self.btn_new_p.pack(side="left")
        
        self.scroll_playlists = ctk.CTkScrollableFrame(f_pl, fg_color=("#ffffff", "#1e1e24"), corner_radius=12)
        self.scroll_playlists.pack(expand=True, fill="both", padx=40, pady=(0, 35))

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
        self.theme_opt = ctk.CTkOptionMenu(settings_container, values=["Dark", "Light"], height=38, corner_radius=8, command=self.change_theme)
        self.theme_opt.pack(fill="x", pady=(0, 15))
        
        self.set_lbl_vol = ctk.CTkLabel(settings_container, text="Volume", font=("Segoe UI", 14, "bold"))
        self.set_lbl_vol.pack(anchor="w", pady=(15, 5))
        self.vol_sld = ctk.CTkSlider(settings_container, from_=0, to=1, progress_color="#2563eb", command=self.change_vol)
        self.vol_sld.pack(fill="x", pady=(5, 25))
        
        self.btn_clear = ctk.CTkButton(settings_container, text="Clear Cache", font=("Segoe UI", 13, "bold"), fg_color="#ef4444", hover_color="#dc2626", height=42, corner_radius=10, command=self.clear_cache)
        self.btn_clear.pack(fill="x", pady=20)

        # 5. YOUTUBE
        f_dl = self.frames["search"]
        search_card = ctk.CTkFrame(f_dl, fg_color=("#ffffff", "#22222a"), corner_radius=16)
        search_card.pack(fill="x", padx=60, pady=100, ipady=30)

        self.ent_dl = ctk.CTkEntry(search_card, placeholder_text="YouTube URL ou recherche...", height=46, corner_radius=8)
        self.ent_dl.pack(fill="x", padx=40, pady=(40, 20))
        self.btn_dl_start = ctk.CTkButton(search_card, text="Download", font=("Segoe UI", 14, "bold"), height=46, corner_radius=10, fg_color="#2563eb", hover_color="#1d4ed8", command=self.download_yt)
        self.btn_dl_start.pack(fill="x", padx=40)

        self.select_frame("player")

    def apply_config_to_ui(self):
        self.lang_opt.set(self.config["language"])
        self.theme_opt.set(self.config["theme"])
        self.vol_sld.set(self.config["volume"])
        self.update_ui_texts()

    def update_ui_texts(self):
        if self.config["language"] not in LANGUAGES: self.config["language"] = "Français"
        T = LANGUAGES[self.config["language"]]
        for k in self.nav_btns: self.nav_btns[k].configure(text=T[k])
        self.set_lbl_lang.configure(text=T["lang"])
        self.set_lbl_theme.configure(text=T["theme"])
        self.set_lbl_vol.configure(text=T["vol"])
        self.btn_clear.configure(text=T["cache"])
        self.btn_scan.configure(text=T["scan"])
        self.btn_dl_start.configure(text=T["search"])
        self.btn_add_p.configure(text=T["add_p"])
        self.btn_new_p.configure(text=T["create_p"])
        self.ent_filter.configure(placeholder_text=T["search_holder"])
        if self.index_actuel == -1: self.lbl_track.configure(text=T["title_none"])
        self.update_repeat_button_ui()

    def change_lang(self, v): self.config["language"] = v; self.save_config(); self.update_ui_texts()
    def change_theme(self, v): self.config["theme"] = v; self.save_config(); ctk.set_appearance_mode(v)
    def change_vol(self, v): self.config["volume"] = float(v); self.save_config()
    def toggle_time_mode(self): self.mode_temps_restant = not self.mode_temps_restant
    def toggle_shuffle(self):
        self.shuffle_actif = not self.shuffle_actif
        if self.shuffle_actif:
            self.btn_shuffle.configure(fg_color="#2563eb", text_color="white", hover_color="#1d4ed8")
        else:
            self.btn_shuffle.configure(fg_color=("#e4e4e7", "#2d2d34"), text_color=("#111111", "#ffffff"), hover_color=("#d4d4d8", "#3f3f46"))

    def cycle_repeat(self):
        self.repeat_mode = (self.repeat_mode + 1) % 3
        self.update_repeat_button_ui()

    def update_repeat_button_ui(self):
        if self.repeat_mode == 0:
            self.btn_repeat.configure(text="🔁 Off", fg_color=("#e4e4e7", "#2d2d34"), text_color=("#111111", "#ffffff"))
        elif self.repeat_mode == 1:
            self.btn_repeat.configure(text="🔁 All", fg_color="#2563eb", text_color="white")
        elif self.repeat_mode == 2:
            self.btn_repeat.configure(text="🔂 One", fg_color="#10b981", text_color="white")

    def clear_cache(self):
        for f in os.listdir(self.path_musics):
            if f.endswith(".part"): os.remove(os.path.join(self.path_musics, f))
        messagebox.showinfo("Cache", "Cleaned!")

    def verifier_mise_a_jour_async(self):
        def t():
            url = "https://AperMusic.netlify.app/version.txt"
            try:
                with urllib.request.urlopen(url, timeout=5) as resp:
                    latest = resp.read().decode('utf-8').strip()
                if latest and latest != CURRENT_VERSION:
                    self.after(0, lambda: self.afficher_alerte_maj(latest))
            except: pass
        threading.Thread(target=t, daemon=True).start()

    def afficher_alerte_maj(self, nv):
        T = LANGUAGES[self.config["language"]]
        messagebox.showinfo(T["update_title"], T["update_msg"].format(nv))

    def create_p_folder(self):
        name = simpledialog.askstring("Playlist", "Folder Name:")
        if name: os.makedirs(os.path.join(self.path_playlists, name), exist_ok=True); self.load_p_list()

    def load_p_list(self):
        for widget in self.scroll_playlists.winfo_children(): widget.destroy()
        for d in os.listdir(self.path_playlists):
            if os.path.isdir(os.path.join(self.path_playlists, d)):
                btn = ctk.CTkButton(
                    self.scroll_playlists, text=f"📁  {d}", font=("Segoe UI", 13),
                    anchor="w", fg_color="transparent", text_color=("#111111", "#ffffff"),
                    hover_color=("#f3f4f6", "#2d2d34"), height=38, corner_radius=6,
                    command=lambda folder_name=d: self.open_p_folder(folder_name)
                )
                btn.pack(fill="x", pady=2)

    def open_p_folder(self, name):
        path = os.path.join(self.path_playlists, name)
        musics = [os.path.join(path, m) for m in os.listdir(path) if m.lower().endswith((".mp3", ".wav"))]
        if musics: 
            self.playlist_display = musics
            self.play(0)
            self.select_frame("player")

    def toggle_favorites(self):
        T = LANGUAGES[self.config["language"]]
        if self.index_actuel == -1:
            messagebox.showwarning("Favorites", T["fav_err"])
            return
        src = self.playlist_display[self.index_actuel]
        destination = os.path.join(self.path_favorites, os.path.basename(src))
        if os.path.exists(destination):
            try:
                os.remove(destination)
                messagebox.showinfo("Favorites", T["fav_del"])
                self.maj_ui_coeur()
            except Exception as e: messagebox.showerror("Error", f"Impossible de supprimer : {e}")
        else:
            try:
                os.makedirs(self.path_favorites, exist_ok=True)
                shutil.copy2(src, destination)
                messagebox.showinfo("Favorites", T["fav_success"])
                self.maj_ui_coeur()
            except Exception as e: messagebox.showerror("Error", f"Impossible de copier : {e}")

    def maj_ui_coeur(self):
        if self.index_actuel == -1:
            self.btn_fav.configure(text="❤️", fg_color="#fee2e2", text_color="#ef4444")
            return
        src = self.playlist_display[self.index_actuel]
        destination = os.path.join(self.path_favorites, os.path.basename(src))
        if os.path.exists(destination): self.btn_fav.configure(text="💔", fg_color="#ef4444", text_color="#ffffff")
        else: self.btn_fav.configure(text="❤️", fg_color="#fee2e2", text_color="#ef4444")

    def add_to_playlist_folder(self):
        if self.index_actuel == -1: return
        src = self.playlist_display[self.index_actuel]
        folders = [d for d in os.listdir(self.path_playlists) if os.path.isdir(os.path.join(self.path_playlists, d))]
        if not folders: return
        target = simpledialog.askstring("Copy", f"Target Folder ({', '.join(folders)}):")
        if target in folders:
            shutil.copy2(src, os.path.join(self.path_playlists, target, os.path.basename(src)))
            messagebox.showinfo("OK", LANGUAGES[self.config["language"]]["copy_success"])

    def select_frame(self, name):
        for f in self.frames.values(): f.grid_forget()
        self.frames[name].grid(row=0, column=0, sticky="nsew", padx=15, pady=15)
        for k, b in self.nav_btns.items():
            if k == name: b.configure(fg_color=("#2563eb", "#2563eb"), text_color="white")
            else: b.configure(fg_color="transparent", text_color=("#4b5563", "#9ca3af"))
        if name == "playlists": self.load_p_list()

    def play(self, index, start=0):
        if 0 <= index < len(self.playlist_display):
            self.index_actuel = index
            path = self.playlist_display[index]
            try: self.duree_totale = MP3(path).info.length
            except: self.duree_totale = 180  
            self.lbl_track.configure(text=os.path.basename(path))
            self.sld_prog.configure(to=self.duree_totale)
            self.execution_ffplay(path, start_sec=start)
            self.btn_play_ui.configure(text="⏸", fg_color="#10b981", hover_color="#059669")

    def toggle(self):
        if self.en_lecture:
            self.temps_cumule = self.position_reelle
            self.stop_ffplay()
            self.btn_play_ui.configure(text="▶", fg_color="#2563eb", hover_color="#1d4ed8")
        else:
            if self.index_actuel != -1:
                self.execution_ffplay(self.playlist_display[self.index_actuel], start_sec=self.temps_cumule)
                self.btn_play_ui.configure(text="⏸", fg_color="#10b981", hover_color="#059669")
            else: 
                if self.playlist_full:
                    self.playlist_display = self.playlist_full
                    self.play(0)

    def seek(self, v):
        if self.index_actuel != -1:
            cible = float(v)
            self.temps_cumule = cible
            self.temps_debut_lecture = time.time()
            self.execution_ffplay(self.playlist_display[self.index_actuel], start_sec=cible)

    def next(self): 
        if not self.playlist_display: return
        if self.repeat_mode == 2:
            self.play(self.index_actuel)
            return
        if self.shuffle_actif and len(self.playlist_display) > 1:
            prochain_index = random.randint(0, len(self.playlist_display) - 1)
            while prochain_index == self.index_actuel:
                prochain_index = random.randint(0, len(self.playlist_display) - 1)
            self.play(prochain_index)
            return
        prochain_index = self.index_actuel + 1
        if prochain_index >= len(self.playlist_display):
            if self.repeat_mode == 1: self.play(0)
            else:
                self.stop_ffplay()
                self.btn_play_ui.configure(text="▶", fg_color="#2563eb", hover_color="#1d4ed8")
        else:
            self.play(prochain_index)

    def prev(self): 
        if not self.playlist_display: return
        if self.index_actuel > 0: self.play(self.index_actuel - 1)
        elif self.repeat_mode == 1: self.play(len(self.playlist_display) - 1)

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
                if f.lower().endswith((".mp3", ".wav")):
                    self.playlist_full.append(os.path.join(self.path_musics, f))
        self.filtrer_bibliotheque()

    def filtrer_bibliotheque(self):
        mot_cle = self.ent_filter.get().lower().strip()
        for widget in self.scroll_lib.winfo_children(): widget.destroy()
            
        for p in self.playlist_full:
            nom = os.path.basename(p)
            if not mot_cle or mot_cle in nom.lower():
                item_frame = ctk.CTkFrame(self.scroll_lib, fg_color="transparent")
                item_frame.pack(fill="x", pady=2)
                btn_track = ctk.CTkButton(
                    item_frame, text=f"🎵  {nom}", font=("Segoe UI", 13), anchor="w", fg_color="transparent", 
                    text_color=("#111111", "#ffffff"), hover_color=("#f3f4f6", "#2d2d34"), height=38, corner_radius=6,
                    command=lambda track_path=p: self.play_from_lib_path(track_path)
                )
                btn_track.pack(side="left", fill="x", expand=True)
                btn_del = ctk.CTkButton(
                    item_frame, text="🗑️", width=38, height=34, corner_radius=6,
                    fg_color="#fee2e2", text_color="#ef4444", hover_color="#fca5a5",
                    command=lambda path_to_del=p: self.supprimer_chanson(path_to_del)
                )
                btn_del.pack(side="right", padx=5)

    def supprimer_chanson(self, chemin_fichier):
        T = LANGUAGES[self.config["language"]]
        if messagebox.askyesno("AperMusic", T["confirm_del"]):
            if self.index_actuel != -1 and self.playlist_display[self.index_actuel] == chemin_fichier:
                self.stop_ffplay()
                self.index_actuel = -1
                self.lbl_track.configure(text=T["title_none"])
            try:
                if os.path.exists(chemin_fichier): os.remove(chemin_fichier)
                fav_check = os.path.join(self.path_favorites, os.path.basename(chemin_fichier))
                if os.path.exists(fav_check): os.remove(fav_check)
                self.rafraichir_bibliotheque()
            except Exception as e: messagebox.showerror("Error", f"Impossible de supprimer le fichier : {e}")

    def scan_home(self):
        def t():
            home = os.path.expanduser("~")
            self.playlist_full = []
            self.after(0, lambda: [w.destroy() for w in self.scroll_lib.winfo_children()])
            for root, _, files in os.walk(home):
                for f in files:
                    if f.lower().endswith((".mp3", ".wav")):
                        full_path = os.path.join(root, f)
                        self.playlist_full.append(full_path)
                        self.after(0, lambda n=f, path=full_path: self.ajouter_item_scan_ui(n, path))
        threading.Thread(target=t, daemon=True).start()

    def ajouter_item_scan_ui(self, nom, path):
        item_frame = ctk.CTkFrame(self.scroll_lib, fg_color="transparent")
        item_frame.pack(fill="x", pady=2)
        btn_track = ctk.CTkButton(
            item_frame, text=f"🔍  {nom}", font=("Segoe UI", 13), anchor="w", fg_color="transparent", 
            text_color=("#111111", "#ffffff"), hover_color=("#f3f4f6", "#2d2d34"), height=38, corner_radius=6,
            command=lambda tp=path: self.play_from_lib_path(tp)
        )
        btn_track.pack(side="left", fill="x", expand=True)
        btn_del = ctk.CTkButton(
            item_frame, text="🗑️", width=38, height=34, corner_radius=6, fg_color="#fee2e2", text_color="#ef4444", 
            hover_color="#fca5a5", command=lambda tp=path: self.supprimer_chanson(tp)
        )
        btn_del.pack(side="right", padx=5)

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
                    with yt_dlp.YoutubeDL(opts) as ydl: ydl.download([q if "http" in q else f"ytsearch1:{q}"])
                    self.after(0, self.rafraichir_bibliotheque)
                except Exception as e: print(f"Erreur DL : {e}")
            threading.Thread(target=t, daemon=True).start()

    def boucle_maj(self):
        if self.en_lecture and self.process_ffplay:
            if self.process_ffplay.poll() is not None:
                self.process_ffplay = None
                self.en_lecture = False
                self.next()
            else:
                self.position_reelle = self.temps_cumule + (time.time() - self.temps_debut_lecture)
                if self.position_reelle > self.duree_totale: self.position_reelle = self.duree_totale
                self.sld_prog.set(self.position_reelle)
                m_c, s_c = divmod(int(self.position_reelle), 60)
                m_t, s_t = divmod(int(self.duree_totale), 60)
                if self.mode_temps_restant:
                    restant = max(0, int(self.duree_totale - self.position_reelle))
                    m_r, s_r = divmod(restant, 60)
                    self.lbl_time.configure(text=f"-{m_r:02d}:{s_r:02d} / {m_t:02d}:{s_t:02d}")
                else: self.lbl_time.configure(text=f"{m_c:02d}:{s_c:02d} / {m_t:02d}:{s_t:02d}")
        self.after(400, self.boucle_maj)

    def quitter_app(self):
        print("Fermeture de l'application...")
        self.stop_ffplay()
        if sys.platform.startswith("linux") or sys.platform == "darwin":
            try: subprocess.Popen(["pkill", "-f", "ffplay"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            except: pass
        self.destroy()
        sys.exit(0)

if __name__ == "__main__":
    default_installation_dir = os.path.join(os.path.expanduser("~"), "AperMusic")
    global_settings_path = os.path.join(default_installation_dir, "Settings.json")

    if "AperMusic_RUNNING" in os.environ or os.path.exists(global_settings_path):
        os.environ["AperMusic_RUNNING"] = "true"
        app = AperMusic(override_dir=default_installation_dir)
        app.mainloop()
    else:
        try: import customtkinter
        except ImportError:
            print("Installation temporaire de l'interface graphique...")
            subprocess.check_call([sys.executable, "-m", "pip", "install", "customtkinter"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        launch_gui(default_installation_dir)
