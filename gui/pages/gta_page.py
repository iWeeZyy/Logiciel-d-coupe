"""Page « Secrets GTA 6 » : videos d'astuces d'une chaine autorisee, montees en
francais pour Instagram (gta_secrets/). Les traitements tournent dans des fils
a part, avec le meme jeton d'annulation que le reste de l'application."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt, QThread, QUrl, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QCheckBox,
    QComboBox,
    QHBoxLayout,
    QHeaderView,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from core.cancellation import CancelToken
from core.paths import user_data_dir
from utils.errors import CancelledError


class _FetchWorker(QThread):
    done = Signal(object)
    failed = Signal(str)

    def __init__(self, handle: str, max_duration):
        super().__init__()
        self.handle, self.max_duration = handle, max_duration

    def run(self) -> None:
        from gta_secrets import catalogue, produce

        try:
            entries = catalogue.select(catalogue.fetch_channel(self.handle),
                                       max_duration_s=self.max_duration, done=produce.load_done())
        except Exception as error:  # noqa: BLE001 -- message affiche
            self.failed.emit(str(error))
            return
        self.done.emit(entries)


class _ProduceWorker(QThread):
    status = Signal(str)
    produced = Signal(object)
    finished_all = Signal(int, int)
    failed = Signal(str)

    def __init__(self, entries, url: str, out_dir: Path, title_fr: str, voiceover: bool,
                 cancel_token: CancelToken):
        super().__init__()
        self.entries, self.url, self.out_dir = list(entries), url, out_dir
        self.title_fr, self.voiceover, self.cancel_token = title_fr, voiceover, cancel_token

    def run(self) -> None:
        from gta_secrets import catalogue, produce

        made = errors = 0
        try:
            config = catalogue.load_config()
            entries = [produce.entry_from_url(self.url, config)] if self.url else self.entries
        except Exception as error:  # noqa: BLE001
            self.failed.emit(str(error))
            return
        for entry in entries:
            if self.cancel_token.is_cancelled:
                break
            self.status.emit(f"— {entry.title}")
            try:
                result = produce.produce(
                    entry, self.out_dir, title_fr=self.title_fr if len(entries) == 1 else "",
                    voiceover=self.voiceover, config=config, on_status=self.status.emit,
                    cancel_token=self.cancel_token)
            except CancelledError:
                self.status.emit("Annulé.")
                break
            except Exception as error:  # noqa: BLE001 -- une video ratee n'arrete pas les autres
                errors += 1
                self.status.emit(f"Erreur : {error}")
                continue
            made += 1
            self.produced.emit(result)
        self.finished_all.emit(made, errors)


class GtaSecretsPage(QWidget):
    def __init__(self, controller=None):
        super().__init__()
        self.controller = controller
        self._entries: list = []
        self._fetch: _FetchWorker | None = None
        self._worker: _ProduceWorker | None = None
        self._cancel: CancelToken | None = None
        self.out_dir = user_data_dir() / "output" / "gta_secrets"

        outer = QVBoxLayout(self)
        outer.setContentsMargins(40, 32, 40, 24)
        outer.setAlignment(Qt.AlignmentFlag.AlignTop)

        title = QLabel("Secrets GTA 6")
        title.setProperty("role", "pageTitle")
        outer.addWidget(title)
        intro = QLabel("Vidéos d'astuces et de secrets d'une chaîne qui a donné son accord, "
                       "montées en français pour Instagram : titre français, sous-titres "
                       "français des dialogues, format 9:16, crédit du créateur dans la légende.")
        intro.setWordWrap(True)
        intro.setProperty("role", "muted")
        outer.addWidget(intro)
        outer.addSpacing(12)

        row = QHBoxLayout()
        row.addWidget(QLabel("Chaîne :"))
        self.channel_combo = QComboBox()
        row.addWidget(self.channel_combo)
        row.addWidget(QLabel("Durée max :"))
        self.max_spin = QSpinBox()
        self.max_spin.setRange(0, 600)
        self.max_spin.setSuffix(" s")
        self.max_spin.setSpecialValueText("sans limite")
        row.addWidget(self.max_spin)
        self.fetch_btn = QPushButton("🔄 Charger les vidéos")
        self.fetch_btn.clicked.connect(self._load)
        row.addWidget(self.fetch_btn)
        row.addStretch(1)
        outer.addLayout(row)

        self.table = QTableWidget(0, 3)
        self.table.setHorizontalHeaderLabels(["Vues", "Durée", "Titre (YouTube)"])
        self.table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.verticalHeader().setVisible(False)
        outer.addWidget(self.table, stretch=1)

        self.url_edit = QLineEdit()
        self.url_edit.setPlaceholderText("Ou colle l'adresse d'une vidéo de la chaîne autorisée")
        outer.addWidget(self.url_edit)
        self.title_edit = QLineEdit()
        self.title_edit.setPlaceholderText("Titre français (vide = traduit par Claude ; "
                                           "utilisé pour une seule vidéo)")
        outer.addWidget(self.title_edit)

        voice_row = QHBoxLayout()
        self.voice_check = QCheckBox("Voix off française (ElevenLabs)")
        voice_row.addWidget(self.voice_check)
        key_btn = QPushButton("🔑 Clé ElevenLabs")
        key_btn.clicked.connect(self._set_key)
        voice_row.addWidget(key_btn)
        voice_btn = QPushButton("🎙 Voix")
        voice_btn.clicked.connect(self._choose_voice)
        voice_row.addWidget(voice_btn)
        self.voice_label = QLabel("")
        self.voice_label.setProperty("role", "muted")
        voice_row.addWidget(self.voice_label)
        voice_row.addStretch(1)
        outer.addLayout(voice_row)

        actions = QHBoxLayout()
        self.make_btn = QPushButton("🎬 Monter en français")
        self.make_btn.clicked.connect(self._make)
        actions.addWidget(self.make_btn)
        self.cancel_btn = QPushButton("Annuler")
        self.cancel_btn.setEnabled(False)
        self.cancel_btn.clicked.connect(self._cancel_run)
        actions.addWidget(self.cancel_btn)
        open_btn = QPushButton("📂 Ouvrir le dossier")
        open_btn.clicked.connect(self._open_folder)
        actions.addWidget(open_btn)
        actions.addStretch(1)
        outer.addLayout(actions)

        self.log = QPlainTextEdit()
        self.log.setReadOnly(True)
        self.log.setMaximumHeight(160)
        outer.addWidget(self.log)

        self._load_config()

    # ------------------------------------------------------------ reglages
    def _load_config(self) -> None:
        from gta_secrets import catalogue, voiceover

        try:
            config = catalogue.load_config()
        except catalogue.CatalogueError as error:
            self._say(str(error))
            return
        for channel in config.get("channels") or []:
            self.channel_combo.addItem(f"{channel.get('name')} ({channel.get('handle')})",
                                       channel.get("handle"))
        self.max_spin.setValue(int(config.get("max_duration_s") or 0))
        voice_id, name = voiceover.load_voice(config.get("elevenlabs"))
        self.voice_label.setText(f"Voix : {name or voice_id}" if voice_id else "Aucune voix choisie")

    def _set_key(self) -> None:
        from gta_secrets import voiceover

        key, ok = QInputDialog.getText(self, "Clé ElevenLabs",
                                       "Colle ta clé API ElevenLabs (vide = l'effacer) :",
                                       QLineEdit.EchoMode.Password)
        if not ok:
            return
        if voiceover.save_api_key(key):
            self._say("Clé ElevenLabs enregistrée dans le coffre de Windows." if key.strip()
                      else "Clé ElevenLabs effacée.")
        else:
            QMessageBox.warning(self, "Clé ElevenLabs",
                                "Coffre de Windows indisponible : la clé n'a pas été enregistrée. "
                                "Tu peux définir la variable d'environnement ELEVENLABS_API_KEY.")

    def _choose_voice(self) -> None:
        from gta_secrets import voiceover

        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            voices = voiceover.voice_choices()
        except voiceover.VoiceoverError as error:
            QApplication.restoreOverrideCursor()
            QMessageBox.warning(self, "Voix ElevenLabs", str(error))
            return
        QApplication.restoreOverrideCursor()
        if not voices:
            QMessageBox.information(self, "Voix ElevenLabs", "Aucune voix trouvée.")
            return
        labels, seen = [], {}
        for voice in voices:              # libelles uniques : deux voix peuvent porter le meme nom
            seen[voice.label] = seen.get(voice.label, 0) + 1
            labels.append(voice.label if seen[voice.label] == 1
                          else f"{voice.label} ({seen[voice.label]})")
        choice, ok = QInputDialog.getItem(self, "Voix ElevenLabs",
                                          "Voix de la voix off (voix françaises en tête) :",
                                          labels, 0, False)
        if not ok:
            return
        voice = voices[labels.index(choice)]
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            voice_id = voiceover.ensure_usable(voice)
        except voiceover.VoiceoverError as error:
            QApplication.restoreOverrideCursor()
            QMessageBox.warning(self, "Voix ElevenLabs",
                                f"Impossible d'ajouter « {voice.name} » au compte : {error}")
            return
        QApplication.restoreOverrideCursor()
        voiceover.save_voice(voice_id, voice.label)
        self.voice_label.setText(f"Voix : {voice.label}")

    # ------------------------------------------------------------ actions
    def _say(self, text: str) -> None:
        self.log.appendPlainText(text)

    def _load(self) -> None:
        handle = self.channel_combo.currentData()
        if not handle:
            return
        self.fetch_btn.setEnabled(False)
        self._say(f"Lecture de la chaîne {handle}…")
        max_d = self.max_spin.value() or None
        self._fetch = _FetchWorker(handle, max_d)
        self._fetch.done.connect(self._show_entries)
        self._fetch.failed.connect(lambda m: (self._say(f"Erreur : {m}"),
                                              self.fetch_btn.setEnabled(True)))
        self._fetch.start()

    def _show_entries(self, entries) -> None:
        self.fetch_btn.setEnabled(True)
        self._entries = list(entries)
        self.table.setRowCount(len(self._entries))
        for row, e in enumerate(self._entries):
            self.table.setItem(row, 0, QTableWidgetItem(f"{e.views or 0:,}".replace(",", " ")))
            self.table.setItem(row, 1, QTableWidgetItem(
                f"{e.duration_s:.0f} s" if e.duration_s else "?"))
            self.table.setItem(row, 2, QTableWidgetItem(e.title))
        self._say(f"{len(self._entries)} vidéo(s) GTA 6 pas encore montée(s).")

    def _make(self) -> None:
        url = self.url_edit.text().strip()
        rows = sorted({i.row() for i in self.table.selectedIndexes()})
        entries = [self._entries[r] for r in rows if r < len(self._entries)]
        if not url and not entries:
            QMessageBox.information(self, "Secrets GTA 6",
                                    "Sélectionne une ou plusieurs vidéos, ou colle une adresse.")
            return
        self._cancel = CancelToken()
        self._worker = _ProduceWorker(entries, url, self.out_dir, self.title_edit.text(),
                                      self.voice_check.isChecked(), self._cancel)
        self._worker.status.connect(self._say)
        self._worker.produced.connect(lambda r: self._say(f"✓ {r.video.name}"))
        self._worker.failed.connect(lambda m: (self._say(f"Erreur : {m}"), self._idle()))
        self._worker.finished_all.connect(self._finished)
        self.make_btn.setEnabled(False)
        self.cancel_btn.setEnabled(True)
        self._worker.start()

    def _finished(self, made: int, errors: int) -> None:
        self._say(f"Terminé : {made} vidéo(s) prête(s)" + (f", {errors} en erreur." if errors else "."))
        self._idle()
        if made:
            self._load() if self._entries else None

    def _idle(self) -> None:
        self.make_btn.setEnabled(True)
        self.cancel_btn.setEnabled(False)

    def _cancel_run(self) -> None:
        if self._cancel is not None:
            self._cancel.cancel()

    def _open_folder(self) -> None:
        self.out_dir.mkdir(parents=True, exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.out_dir)))
