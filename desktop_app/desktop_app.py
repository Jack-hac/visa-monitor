import sys
import math
import wave
import struct
from pathlib import Path
from datetime import datetime

import requests

from PySide6.QtCore import Qt, QTimer, QThread, Signal, QUrl
from PySide6.QtGui import QPainter, QPixmap
from PySide6.QtMultimedia import QSoundEffect
from PySide6.QtWidgets import (
    QApplication,
    QWidget,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QHBoxLayout,
    QMessageBox,
    QGridLayout,
    QFrame,
    QPlainTextEdit,
)


API_BASE_URL = "http://127.0.0.1:8000"
PANEL_WIDTH = 430
PANEL_HEIGHT = 450


def create_warning_sound():
    """Create the repeating two-tone connection warning sound."""
    sound_path = Path(__file__).resolve().parent / "connection_warning.wav"

    if sound_path.exists():
        return sound_path

    sample_rate = 44100
    amplitude = 0.40
    audio_samples = []

    def add_tone(frequency, duration):
        total_samples = int(sample_rate * duration)
        fade_samples = int(sample_rate * 0.008)

        for i in range(total_samples):
            envelope = 1.0
            if i < fade_samples:
                envelope = i / fade_samples
            elif i >= total_samples - fade_samples:
                envelope = (total_samples - i) / fade_samples

            value = (
                amplitude
                * envelope
                * math.sin(2 * math.pi * frequency * i / sample_rate)
            )
            audio_samples.append(int(value * 32767))

    def add_silence(duration):
        audio_samples.extend([0] * int(sample_rate * duration))

    add_tone(1050, 0.18)
    add_silence(0.09)
    add_tone(780, 0.18)
    add_silence(0.42)

    with wave.open(str(sound_path), "wb") as audio_file:
        audio_file.setnchannels(1)
        audio_file.setsampwidth(2)
        audio_file.setframerate(sample_rate)
        audio_file.writeframes(
            b"".join(struct.pack("<h", sample) for sample in audio_samples)
        )

    return sound_path


class ApiWorker(QThread):
    succeeded = Signal(str, object)
    failed = Signal(str, str)

    def __init__(self, action, endpoint, method="GET"):
        super().__init__()
        self.action = action
        self.endpoint = endpoint
        self.method = method

    def run(self):
        try:
            response = requests.request(
                method=self.method,
                url=f"{API_BASE_URL}{self.endpoint}",
                timeout=5,
            )
            response.raise_for_status()
            self.succeeded.emit(self.action, response.json())
        except requests.RequestException as error:
            self.failed.emit(self.action, str(error))
        except ValueError as error:
            self.failed.emit(self.action, f"Invalid server response: {error}")


class GlassPanel(QWidget):
    """Shared background-image and glass-panel styling."""

    def __init__(self, title):
        super().__init__()
        self.setWindowTitle(title)
        self.setWindowFlags(
            Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.Window
        )
        self.setFixedSize(PANEL_WIDTH, PANEL_HEIGHT)
        self.background_path = Path(__file__).resolve().parent / "bot-bg.jpg"
        self.background_pixmap = QPixmap(str(self.background_path))
        print("Background path:",self.background_path)
        print("Background loaded:",not self.background_pixmap.isNull())

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)

        if not self.background_pixmap.isNull():
            scaled = self.background_pixmap.scaled(
                self.size(),
                Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                Qt.TransformationMode.SmoothTransformation,
            )
            x = (scaled.width() - self.width()) // 2
            y = (scaled.height() - self.height()) // 2
            painter.drawPixmap(
                self.rect(),
                scaled,
                scaled.rect().adjusted(x, y, -x, -y),
            )
        else:
            painter.fillRect(self.rect(), Qt.GlobalColor.darkGray)

        # Light translucent tint keeps labels readable while showing the art.
        painter.fillRect(self.rect(), Qt.GlobalColor.transparent)
        painter.end()


class ActivityPanel(GlassPanel):
    def __init__(self, dashboard):
        super().__init__("Visa Monitor - Recent Activity")
        self.dashboard = dashboard
        self.setObjectName("activityWindow")

        outer = QVBoxLayout(self)
        outer.setContentsMargins(15, 13, 15, 14)
        outer.setSpacing(10)

        header = QHBoxLayout()
        self.back_button = QPushButton("←  BACK")
        self.back_button.setObjectName("backButton")
        self.back_button.clicked.connect(self.go_back)

        title = QLabel("RECENT ACTIVITY")
        title.setObjectName("pageTitle")
        header.addWidget(self.back_button)
        header.addStretch()
        header.addWidget(title)
        outer.addLayout(header)

        subtitle = QLabel("Monitoring events and system notifications")
        subtitle.setObjectName("subtitle")
        outer.addWidget(subtitle)

        glass = QFrame()
        glass.setObjectName("glassCard")
        glass_layout = QVBoxLayout(glass)
        glass_layout.setContentsMargins(11, 11, 11, 11)

        self.log = QPlainTextEdit()
        self.log.setReadOnly(True)
        self.log.setPlaceholderText("Activity will appear here...")
        self.log.setObjectName("activityText")
        glass_layout.addWidget(self.log)
        outer.addWidget(glass, 1)

        self.clear_note = QLabel(
            "Database activity refreshes from the backend; desktop events remain in this session."
        )
        self.clear_note.setObjectName("smallNote")
        outer.addWidget(self.clear_note)

    def refresh_log(self):
        sections = []

        if self.dashboard.server_activity_messages:
            sections.append(
                "DATABASE ACTIVITY\n"
                + "\n\n".join(self.dashboard.server_activity_messages)
            )

        if self.dashboard.activity_messages:
            sections.append(
                "DESKTOP SESSION\n"
                + "\n\n".join(self.dashboard.activity_messages)
            )

        content = "\n\n".join(sections)
        self.log.setPlainText(content or "No activity recorded yet.")

        bar = self.log.verticalScrollBar()
        bar.setValue(bar.minimum())

    def go_back(self):
        self.hide()
        self.dashboard.show()
        self.dashboard.raise_()
        self.dashboard.activateWindow()

    def closeEvent(self, event):
        event.ignore()
        self.go_back()


class VisaMonitorPanel(GlassPanel):
    def __init__(self):
        super().__init__("Visa Monitor")
        self.worker = None
        self.stats_worker=None
        self.activity_worker=None
        self.previous_state = None
        self.sound_muted = False
        self.warning_active = False
        self.is_dark = True

        self.duration_seconds = 0
        self.running_since = None
        self.last_logged_check = None
        self.activity_messages = []
        self.server_activity_messages=[]

        self.setup_sound()
        self.create_interface()

        self.activity_window = ActivityPanel(self)
        self.apply_theme()

        self.timer = QTimer(self)
        self.timer.timeout.connect(self.check_status)
        self.timer.start(3000)

        self.duration_timer = QTimer(self)
        self.duration_timer.timeout.connect(self.update_duration)
        self.duration_timer.start(1000)

        self.dashboard_timer = QTimer(self)
        self.dashboard_timer.timeout.connect(self.refresh_dashboard_data)
        self.dashboard_timer.start(10000)

        self.add_activity("Visa Monitor desktop dashboard opened")
        self.check_status()
        self.refresh_dashboard_data()

    def setup_sound(self):
        sound_path = create_warning_sound()
        self.sound_effect = QSoundEffect(self)
        self.sound_effect.setSource(QUrl.fromLocalFile(str(sound_path)))
        self.sound_effect.setVolume(0.75)
        self.sound_effect.setLoopCount(-2)

    def start_warning_sound(self):
        if (
            self.warning_active
            and not self.sound_muted
            and not self.sound_effect.isPlaying()
        ):
            self.sound_effect.play()

    def stop_warning_sound(self):
        self.sound_effect.stop()

    def toggle_mute(self):
        self.sound_muted = not self.sound_muted

        if self.sound_muted:
            self.stop_warning_sound()
            self.mute_button.setText("UNMUTE SOUND")
            self.add_activity("Warning sound muted")
        else:
            self.mute_button.setText("MUTE SOUND")
            self.add_activity("Warning sound unmuted")
            if self.warning_active:
                self.start_warning_sound()

    def create_interface(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(13, 11, 13, 11)
        root.setSpacing(7)

        header = QHBoxLayout()
        title = QLabel("VISA MONITOR")
        title.setObjectName("mainTitle")
        header.addWidget(title)
        header.addStretch()

        self.theme_button = QPushButton("LIGHT MODE")
        self.theme_button.setObjectName("themeButton")
        self.theme_button.clicked.connect(self.toggle_theme)
        header.addWidget(self.theme_button)
        root.addLayout(header)

        subtitle = QLabel("Monitoring Control Center")
        subtitle.setObjectName("subtitle")
        root.addWidget(subtitle)

        self.connection_label = QLabel("●  BACKEND CONNECTING...")
        self.connection_label.setObjectName("connectionChip")
        self.connection_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        root.addWidget(self.connection_label)

        self.warning_banner = QLabel(
            "CONNECTION EXPIRED  •  Restore the provider connection before resuming."
        )
        self.warning_banner.setObjectName("warningBanner")
        self.warning_banner.setWordWrap(True)
        self.warning_banner.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.warning_banner.hide()
        root.addWidget(self.warning_banner)

        status_card = QFrame()
        status_card.setObjectName("glassCard")
        status_layout = QHBoxLayout(status_card)
        status_layout.setContentsMargins(12, 7, 12, 7)

        status_column = QVBoxLayout()
        status_heading = QLabel("MONITORING STATUS")
        status_heading.setObjectName("cardHeading")
        self.status_label = QLabel("CONNECTING...")
        self.status_label.setObjectName("statusValue")
        status_column.addWidget(status_heading)
        status_column.addWidget(self.status_label)

        duration_column = QVBoxLayout()
        duration_heading = QLabel("DURATION")
        duration_heading.setObjectName("cardHeading")
        self.duration_label = QLabel("00:00:00")
        self.duration_label.setObjectName("durationValue")
        duration_column.addWidget(duration_heading)
        duration_column.addWidget(self.duration_label)

        status_layout.addLayout(status_column, 1)
        status_layout.addLayout(duration_column)
        root.addWidget(status_card)

        stats_grid = QGridLayout()
        stats_grid.setHorizontalSpacing(7)
        stats_grid.setVerticalSpacing(7)

        self.applicant_stat = self.create_stat_card("REGISTERED APPLICANTS", "—")
        self.alert_stat = self.create_stat_card("ACTIVE APPLICANTS", "—")
        self.match_stat = self.create_stat_card("MATCH EVENTS", "—")
        self.email_stat = self.create_stat_card("EMAILS SENT", "—")
       
        stats_grid.addWidget(self.applicant_stat, 0, 0)
        stats_grid.addWidget(self.alert_stat, 0, 1)
        stats_grid.addWidget(self.match_stat, 1, 0)
        stats_grid.addWidget(self.email_stat, 1, 1)
        root.addLayout(stats_grid)

        controls_label = QLabel("MONITORING CONTROLS")
        controls_label.setObjectName("sectionHeading")
        root.addWidget(controls_label)

        controls = QGridLayout()
        controls.setHorizontalSpacing(7)
        controls.setVerticalSpacing(6)

        self.start_button = QPushButton("▶  START")
        self.pause_button = QPushButton("Ⅱ  PAUSE")
        self.resume_button = QPushButton("↻  RESUME")
        self.stop_button = QPushButton("■  STOP")

        self.start_button.setObjectName("startButton")
        self.pause_button.setObjectName("pauseButton")
        self.resume_button.setObjectName("resumeButton")
        self.stop_button.setObjectName("stopButton")

        self.start_button.clicked.connect(lambda: self.send_command("start"))
        self.pause_button.clicked.connect(lambda: self.send_command("pause"))
        self.resume_button.clicked.connect(lambda: self.send_command("resume"))
        self.stop_button.clicked.connect(lambda: self.send_command("stop"))

        controls.addWidget(self.start_button, 0, 0)
        controls.addWidget(self.pause_button, 0, 1)
        controls.addWidget(self.resume_button, 1, 0)
        controls.addWidget(self.stop_button, 1, 1)
        root.addLayout(controls)

        bottom = QHBoxLayout()
        self.mute_button = QPushButton("MUTE SOUND")
        self.mute_button.setObjectName("muteButton")
        self.mute_button.clicked.connect(self.toggle_mute)

        self.activity_button = QPushButton("RECENT ACTIVITY  →")
        self.activity_button.setObjectName("activityButton")
        self.activity_button.clicked.connect(self.open_activity)

        bottom.addWidget(self.mute_button, 1)
        bottom.addWidget(self.activity_button, 1)
        root.addLayout(bottom)

        self.last_check_label = QLabel("Last successful check: Not available")
        self.last_check_label.setObjectName("smallNote")
        self.last_check_label.setWordWrap(True)
        root.addWidget(self.last_check_label)

        self.message_label = QLabel("")
        self.message_label.setObjectName("messageLabel")
        self.message_label.setWordWrap(True)
        root.addWidget(self.message_label)

        for button in (
            self.start_button,
            self.pause_button,
            self.resume_button,
            self.stop_button,
            self.mute_button,
            self.activity_button,
            self.theme_button,
        ):
            button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            button.setAutoDefault(False)
            button.setDefault(False)

        self.update_buttons("stopped")

    def create_stat_card(self, heading, value):
        card = QFrame()
        card.setObjectName("statCard")
        layout = QVBoxLayout(card)
        layout.setContentsMargins(9, 5, 9, 5)
        layout.setSpacing(1)

        heading_label = QLabel(heading)
        heading_label.setObjectName("statHeading")
        heading_label.setWordWrap(True)

        value_label = QLabel(value)
        value_label.setObjectName("statValue")

        layout.addWidget(heading_label)
        layout.addWidget(value_label)
        card.value_label = value_label
        return card

    def set_stat_value(self, card, value):
        card.value_label.setText(str(value))

    def open_activity(self):
        self.activity_window.refresh_log()
        self.hide()
        self.activity_window.show()
        self.activity_window.raise_()
        self.activity_window.activateWindow()

    def add_activity(self, message):
        timestamp = datetime.now().strftime("%Y-%m-%d  %H:%M:%S")
        self.activity_messages.append(f"[{timestamp}]  {message}")
        # Keep the in-memory activity list at a reasonable size.
        self.activity_messages = self.activity_messages[-300:]
        if self.activity_window.isVisible():
            self.activity_window.refresh_log()

    def toggle_theme(self):
        self.is_dark = not self.is_dark
        self.apply_theme()
        self.add_activity(
            "Changed appearance to " + ("dark glass theme" if self.is_dark else "light glass theme")
        )

    def apply_theme(self):
        if self.is_dark:
            panel = "rgba(13, 27, 47, 178)"
            card = "rgba(19, 42, 68, 190)"
            text = "#F8FAFC"
            muted = "#D2DCE9"
            border = "rgba(255, 255, 255, 105)"
            input_bg = "rgba(7, 20, 37, 185)"
        else:
            panel = "rgba(235, 244, 252, 190)"
            card = "rgba(248, 251, 255, 205)"
            text = "#14243A"
            muted = "#42566F"
            border = "rgba(255, 255, 255, 210)"
            input_bg = "rgba(255, 255, 255, 215)"

        stylesheet = f"""
            QWidget {{
                color: {text};
                font-family: "Segoe UI", Arial;
                background: transparent;
            }}
            QLabel#mainTitle {{
                font-size: 19px;
                font-weight: 800;
                letter-spacing: 1px;
                color: {text};
                background: transparent;
            }}
            QLabel#pageTitle {{
                font-size: 15px;
                font-weight: 800;
                color: {text};
                background: transparent;
            }}
            QLabel#subtitle {{
                color: {muted};
                font-size: 10px;
                background: transparent;
            }}
            QLabel#connectionChip {{
                background-color: {card};
                border: 1px solid {border};
                border-radius: 10px;
                padding: 5px;
                font-size: 10px;
                font-weight: 700;
            }}
            QFrame#glassCard {{
                background-color: {panel};
                border: 1px solid {border};
                border-radius: 13px;
            }}
            QFrame#statCard {{
                background-color: {card};
                border: 1px solid {border};
                border-radius: 10px;
            }}
            QLabel#cardHeading, QLabel#sectionHeading {{
                color: {muted};
                font-size: 9px;
                font-weight: 800;
                background: transparent;
            }}
            QLabel#sectionHeading {{
                padding-top: 1px;
            }}
            QLabel#statusValue {{
                color: {text};
                font-size: 17px;
                font-weight: 900;
                background: transparent;
            }}
            QLabel#durationValue {{
                color: #72C7FF;
                font-size: 19px;
                font-weight: 900;
                background: transparent;
            }}
            QLabel#statHeading {{
                color: {muted};
                font-size: 8px;
                font-weight: 800;
                background: transparent;
            }}
            QLabel#statValue {{
                color: {text};
                font-size: 18px;
                font-weight: 900;
                background: transparent;
            }}
            QLabel#warningBanner {{
                color: white;
                background-color: rgba(153, 27, 27, 225);
                border: 1px solid rgba(255, 210, 210, 180);
                border-radius: 9px;
                padding: 6px;
                font-size: 9px;
                font-weight: 800;
            }}
            QLabel#smallNote {{
                color: {muted};
                font-size: 9px;
                background: transparent;
            }}
            QLabel#messageLabel {{
                color: {text};
                font-size: 9px;
                background: transparent;
            }}
            QPushButton {{
                color: white;
                border: 1px solid rgba(255,255,255,110);
                border-radius: 9px;
                padding: 7px 6px;
                font-size: 10px;
                font-weight: 800;
                background-color: rgba(51, 91, 132, 225);
            }}
            QPushButton:hover {{
                background-color: rgba(78, 130, 180, 245);
            }}
            QPushButton:disabled {{
                color: rgba(255,255,255,145);
                background-color: rgba(70, 82, 99, 145);
                border: 1px solid rgba(255,255,255,45);
            }}
            QPushButton#startButton {{ background-color: rgba(22, 140, 93, 235); }}
            QPushButton#startButton:hover {{ background-color: rgba(29, 170, 113, 245); }}
            QPushButton#pauseButton {{ background-color: rgba(190, 125, 28, 235); }}
            QPushButton#pauseButton:hover {{ background-color: rgba(220, 151, 44, 245); }}
            QPushButton#resumeButton {{ background-color: rgba(37, 113, 190, 235); }}
            QPushButton#resumeButton:hover {{ background-color: rgba(54, 140, 220, 245); }}
            QPushButton#stopButton {{ background-color: rgba(177, 54, 62, 235); }}
            QPushButton#stopButton:hover {{ background-color: rgba(211, 69, 77, 245); }}
            QPushButton#muteButton {{ background-color: rgba(91, 91, 145, 230); }}
            QPushButton#activityButton {{ background-color: rgba(26, 118, 135, 235); }}
            QPushButton#themeButton, QPushButton#backButton {{
                color: {text};
                background-color: {card};
                border: 1px solid {border};
                padding: 6px 8px;
                font-size: 9px;
            }}
            QPlainTextEdit#activityText {{
                color: {text};
                background-color: {input_bg};
                border: 1px solid {border};
                border-radius: 9px;
                padding: 8px;
                font-size: 10px;
                selection-background-color: #2878B8;
            }}
        """
        self.setStyleSheet(stylesheet)
        self.activity_window.setStyleSheet(stylesheet)
        self.theme_button.setText("LIGHT MODE" if self.is_dark else "DARK MODE")

    def update_duration(self):
        seconds = self.duration_seconds
        if self.running_since is not None:
            seconds += int((datetime.now() - self.running_since).total_seconds())

        hours = seconds // 3600
        minutes = (seconds % 3600) // 60
        remaining_seconds = seconds % 60
        self.duration_label.setText(
            f"{hours:02d}:{minutes:02d}:{remaining_seconds:02d}"
        )

    def update_duration_state(self, state):
        now = datetime.now()

        if state == "running":
            if self.running_since is None:
                self.running_since = now
        else:
            if self.running_since is not None:
                elapsed = int((now - self.running_since).total_seconds())
                self.duration_seconds += max(elapsed, 0)
                self.running_since = None

        if state == "stopped":
            self.duration_seconds = 0
            self.running_since = None

        self.update_duration()

    def send_command(self, command):
        endpoints = {
            "start": "/monitor/start",
            "pause": "/monitor/pause",
            "resume": "/monitor/resume",
            "stop": "/monitor/stop",
        }
        self.run_api_request(command, endpoints[command], "POST")

    def check_status(self):
        if self.worker is not None:
            return
        self.run_api_request("status", "/monitor/status", "GET")

    def run_api_request(self, action, endpoint, method):
        if self.worker is not None:
            return

        self.worker = ApiWorker(action, endpoint, method)
        self.worker.succeeded.connect(self.handle_success)
        self.worker.failed.connect(self.handle_error)
        self.worker.finished.connect(self.worker_finished)
        self.worker.start()
    def refresh_dashboard_data(self):
        self.run_dashboard_request(
            "dashboard_stats",
            "/dashboard/stats"
        )
        self.run_dashboard_request(
            "dashboard_activity",
            "/dashboard/activity"
        )

    def run_dashboard_request(self, action, endpoint):
        if action == "dashboard_stats":
            if self.stats_worker is not None:
                return

            worker = ApiWorker(action, endpoint, "GET")
            self.stats_worker = worker
        else:
            if self.activity_worker is not None:
                return

            worker = ApiWorker(action, endpoint, "GET")
            self.activity_worker = worker

        worker.succeeded.connect(self.handle_dashboard_success)
        worker.failed.connect(self.handle_dashboard_error)
        worker.finished.connect(
            lambda action=action: self.dashboard_worker_finished(action)
        )
        worker.start()

    def handle_dashboard_success(self, action, data):
        if action == "dashboard_stats":
            if not isinstance(data, dict):
                return

            self.set_stat_value(
                self.applicant_stat,
                data.get("registered_applicants", "—")
            )
            self.set_stat_value(
                self.alert_stat,
                data.get("active_applicants", "—")
            )
            self.set_stat_value(
                self.match_stat,
                data.get("total_matches", "—")
            )
            self.set_stat_value(
                self.email_stat,
                data.get("emails_sent", "—")
            )

        elif action == "dashboard_activity":
            if not isinstance(data, list):
                return

            messages = []

            for item in data:
                if not isinstance(item, dict):
                    continue

                created = item.get("created_at", "")
                try:
                    created = datetime.fromisoformat(
                        str(created).replace("Z", "+00:00")
                    ).astimezone().strftime("%d %b %Y, %I:%M:%S %p")
                except (TypeError, ValueError):
                    created = str(created)

                description = item.get("description", "Activity")
                matches = item.get("applicant_count", 0)
                attempted = item.get("emails_attempted", 0)
                sent = item.get("emails_sent", 0)

                messages.append(
                    f"{created}\n"
                    f"{description}\n"
                    f"Matches: {matches}   |   Emails sent: {sent}/{attempted}"
                )

            self.server_activity_messages = messages

            if self.activity_window.isVisible():
                self.activity_window.refresh_log()

    def handle_dashboard_error(self, action, error):
        print(f"Dashboard refresh failed ({action}): {error}")

    def dashboard_worker_finished(self, action):
        if action == "dashboard_stats":
            self.stats_worker = None
        elif action == "dashboard_activity":
            self.activity_worker = None

    def handle_success(self, action, data):
        if action == "status":
            self.display_status(data)
        else:
            message = data.get("message", "Command completed.")
            self.message_label.setText(message)
            self.add_activity(f"Monitoring command: {action.upper()}")
            # The regular 3-second status poll will refresh the state.

    def display_status(self, data):
        state = data.get("state", "unknown")
        formatted_state = state.replace("_", " ").upper()
        self.status_label.setText(formatted_state)
        self.connection_label.setText("●  BACKEND CONNECTED")

        last_check = data.get("last_successful_check_time")
        if last_check:
            self.last_check_label.setText(f"Last successful check: {last_check}")
            if last_check != self.last_logged_check:
                self.last_logged_check = last_check
                self.add_activity("Availability check completed")
        else:
            self.last_check_label.setText("Last successful check: Not available")

        if state == "connection_expired":
            self.warning_active = True
            self.warning_banner.show()
            self.message_label.setText(
                "Monitoring is paused. Restore the connection before resuming."
            )
            self.start_warning_sound()

            if self.previous_state != "connection_expired":
                self.add_activity("WARNING: Provider connection expired")
                QMessageBox.warning(
                    self,
                    "Connection Expired",
                    "The provider connection has expired.\nMonitoring has been paused.",
                )
        else:
            self.warning_banner.hide()

            if self.previous_state == "connection_expired":
                self.warning_active = False
                self.stop_warning_sound()
                self.message_label.setText(
                    "Connection restored. Resume monitoring when ready."
                )
                self.add_activity("Provider connection restored")
            elif data.get("last_error"):
                self.message_label.setText(
                    f"Monitoring error: {data.get('last_error')}"
                )
            elif state != "unknown":
                self.message_label.setText("")

        self.update_duration_state(state)

        self.update_buttons(state)

        if (
            self.previous_state is not None
            and state != self.previous_state
            and state != "connection_expired"
        ):
            self.add_activity(f"Monitoring status changed to {formatted_state}")

        self.previous_state = state

    def handle_error(self, action, error):
        self.connection_label.setText("●  BACKEND NOT CONNECTED")
        self.message_label.setText(f"Could not contact backend: {error}")

    def update_buttons(self, state):
        self.start_button.setEnabled(state == "stopped")
        self.pause_button.setEnabled(state == "running")
        self.resume_button.setEnabled(state == "paused")
        self.stop_button.setEnabled(
            state in ("running", "paused", "connection_expired")
        )

    def worker_finished(self):
        self.worker = None

    def closeEvent(self, event):
        self.timer.stop()
        self.duration_timer.stop()
        self.dashboard_timer.stop()
        self.warning_active = False
        self.stop_warning_sound()
        self.activity_window.close()
        # Closing the desktop panel does not stop backend monitoring.
        event.accept()


if __name__ == "__main__":
    app = QApplication(sys.argv)
    window = VisaMonitorPanel()
    window.show()
    sys.exit(app.exec())
