"""Fenetre principale : barre laterale (Accueil/Recherche/Projets/Apprentissage/Parametres)
+ zone de contenu empilee (QStackedWidget). Les pages "Analyse en cours" et
"Resultats" ne sont PAS des destinations de la barre laterale -- ce sont des
vues transitoires poussees depuis Accueil, exactement comme le flux decrit
dans le cahier des charges (l'utilisateur ne "navigue" pas vers l'analyse en
cours, il y arrive en cliquant Generer)."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QButtonGroup,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from gui import theme
from gui.branding import APP_NAME, APP_TAGLINE
from gui.controller import AppController
from gui.pages.analysis_page import AnalysisPage
from gui.pages.home_page import HomePage
from gui.pages.learning_page import LearningPage
from gui.radar.radar_page import RadarPage
from gui.pages.gta_page import GtaSecretsPage
from gui.pages.projects_page import ProjectsPage
from gui.pages.results_page import ResultsPage
from gui.pages.search_page import SearchPage
from gui.pages.settings_page import SettingsPage
from gui.voice_studio.page import VoiceStudioPage
# Banc d'essai ZeroGPU. Les TROIS lignes marquees « zerogpu » dans ce
# fichier sont sa seule empreinte ici : les retirer, avec les fichiers
# zerogpu_*, suffit a le supprimer entierement.
from gui.voice_studio.zerogpu_page import ZeroGpuPage

_NAV_ITEMS = [
    ("home", "🎬  Accueil"),
    ("search", "🔎  Recherche"),
    ("radar", "📡  Radar"),
    ("gta", "🎮  Secrets GTA 6"),
    ("voice", "🎙️  Voice Studio"),
    ("zerogpu", "⚡  Voice Studio ZeroGPU"),
    ("projects", "📁  Projets"),
    ("learning", "🧠  Apprentissage"),
    ("settings", "⚙️  Paramètres"),
]


class MainWindow(QMainWindow):
    def __init__(self, controller: AppController):
        super().__init__()
        self.controller = controller
        self.setWindowTitle(APP_NAME)
        self.resize(1180, 760)
        self.setMinimumSize(940, 620)

        central = QWidget()
        root = QHBoxLayout(central)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        root.addWidget(self._build_sidebar())

        self.stack = QStackedWidget()
        self.stack.setObjectName("ContentArea")
        root.addWidget(self.stack, stretch=1)

        self.setCentralWidget(central)

        self.pages: dict[str, QWidget] = {}
        self._build_pages()

        self.show_page("home")

    def _build_sidebar(self) -> QFrame:
        sidebar = QFrame()
        sidebar.setObjectName("Sidebar")
        sidebar.setFixedWidth(theme.SIDEBAR_WIDTH)

        layout = QVBoxLayout(sidebar)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        brand = QLabel(APP_NAME)
        brand.setObjectName("SidebarBrand")
        layout.addWidget(brand)

        tagline = QLabel(APP_TAGLINE)
        tagline.setObjectName("SidebarTagline")
        tagline.setWordWrap(True)
        layout.addWidget(tagline)

        self.nav_group = QButtonGroup(self)
        self.nav_group.setExclusive(True)
        self.nav_buttons: dict[str, QPushButton] = {}

        for key, label in _NAV_ITEMS:
            btn = QPushButton(label)
            btn.setProperty("navItem", True)
            btn.setCheckable(True)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.clicked.connect(lambda _checked, k=key: self.show_page(k))
            self.nav_group.addButton(btn)
            self.nav_buttons[key] = btn
            layout.addWidget(btn)

        layout.addStretch(1)
        return sidebar

    def _build_pages(self) -> None:
        self.pages["home"] = HomePage(self.controller)
        self.pages["analysis"] = AnalysisPage(self.controller)
        self.pages["results"] = ResultsPage(self.controller)
        self.pages["search"] = SearchPage(self.controller)
        self.pages["radar"] = RadarPage(self.controller)
        self.pages["gta"] = GtaSecretsPage(self.controller)
        self.pages["voice"] = VoiceStudioPage(self.controller)
        self.pages["zerogpu"] = ZeroGpuPage(self.controller)
        self.pages["projects"] = ProjectsPage(self.controller)
        self.pages["learning"] = LearningPage(self.controller)
        self.pages["settings"] = SettingsPage(self.controller)

        for page in self.pages.values():
            self.stack.addWidget(page)

        # Navigation pilotee par le controller (ex: Accueil -> Analyse -> Resultats)
        self.controller.navigate_requested.connect(self.show_page)
        self.controller.analysis_failed.connect(self._show_analysis_error)
        self.controller.analysis_cancelled.connect(self._show_analysis_cancelled)
        self.controller.search_failed.connect(self._show_search_error)
        self.controller.open_in_voice_studio.connect(self._open_in_voice_studio)
        self.pages["zerogpu"].narration_ready.connect(self._use_zerogpu_narration)

    def _show_analysis_error(self, message: str) -> None:
        QMessageBox.critical(self, "Échec de l'analyse", message)

    def _show_analysis_cancelled(self) -> None:
        QMessageBox.information(self, "Analyse annulée", "L'analyse a été annulée.")

    def _use_zerogpu_narration(self, wav_path: str, script: str, language: str) -> None:
        """Aiguillage banc d'essai -> creation video, meme principe que
        ci-dessous : la page ZeroGPU ne connait pas la creation video, elle dit
        seulement qu'une narration est prete. C'est ici, seul endroit qui
        detient toutes les pages, qu'on la remet au bon panneau.

        Le panneau, lui, ne connait pas Hugging Face : il recoit un fichier, un
        texte et une langue. Supprimer le banc d'essai n'a donc rien a defaire
        dans la creation video.
        """
        page = self.pages.get("voice")
        panel = getattr(page, "video_panel", None)
        if panel is None:
            return
        if not panel.use_external_narration(wav_path, script, language,
                                            origin="Voice Studio ZeroGPU"):
            QMessageBox.warning(self, "Narration introuvable",
                                "Le fichier audio n'existe plus sur le disque.")
            return
        self.show_page("voice")
        QMessageBox.information(
            self, "Narration transmise",
            "La narration est en place dans « Créer une vidéo ».\n\n"
            "Choisis la vidéo source, puis lance l'aperçu. La voix ne sera pas "
            "régénérée : aucun quota GPU ne sera consommé.")

    def _open_in_voice_studio(self, payload: dict) -> None:
        """Aiguillage Recherche -> Voice Studio.

        La page Recherche ne connait pas Voice Studio : elle dit ce qu'elle a
        telecharge, et c'est ici -- le seul endroit qui detient toutes les
        pages -- qu'on affiche la bonne et qu'on lui passe la video.
        """
        page = self.pages.get("voice")
        if page is None:
            return
        self.show_page("voice")
        if hasattr(page, "open_source_video"):
            page.open_source_video(payload)

    def _show_search_error(self, message: str) -> None:
        QMessageBox.critical(self, "Échec de la recherche", message)

    def closeEvent(self, event) -> None:
        """Attend/arrete proprement les threads en cours (analyse, recherche,
        miniatures) avant de laisser Qt detruire la fenetre -- sinon un
        QThread encore actif a la destruction fait planter l'appli."""
        for page in self.pages.values():
            if hasattr(page, "cleanup"):
                page.cleanup()
        self.controller.shutdown()
        super().closeEvent(event)

    def show_page(self, key: str) -> None:
        page = self.pages.get(key)
        if page is None:
            return
        if hasattr(page, "on_shown"):
            page.on_shown()
        self.stack.setCurrentWidget(page)
        if key in self.nav_buttons:
            self.nav_buttons[key].setChecked(True)
