
import sys
import math
import wave
import struct
from pathlib import Path

import requests

from PySide6.QtCore import Qt, QTimer, QThread, Signal, QUrl
from PySide6.QtMultimedia import QSoundEffect

from PySide6.QtWidgets import (
    QApplication,
    QWidget,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QHBoxLayout,
    QMessageBox
)


API_BASE_URL = "http://127.0.0.1:8000"


# ==========================================
# GENERATE REPEATING WARNING SOUND
# ==========================================

def create_warning_sound():

    sound_path = Path(__file__).resolve().parent / "connection_warning.wav"

    if sound_path.exists():
        return sound_path

    sample_rate = 44100
    amplitude = 0.40

    high_frequency = 1050
    low_frequency = 780

    high_duration = 0.18
    low_duration = 0.18
    short_gap = 0.09
    repeat_gap = 0.42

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

            audio_samples.append(
                int(value * 32767)
            )

    def add_silence(duration):

        total_samples = int(sample_rate * duration)

        audio_samples.extend([0] * total_samples)

    # High tone
    add_tone(high_frequency, high_duration)

    # Short pause
    add_silence(short_gap)

    # Lower tone
    add_tone(low_frequency, low_duration)

    # Pause before repeating
    add_silence(repeat_gap)

    with wave.open(str(sound_path), "wb") as audio_file:

        audio_file.setnchannels(1)
        audio_file.setsampwidth(2)
        audio_file.setframerate(sample_rate)

        audio_file.writeframes(
            b"".join(
                struct.pack("<h", sample)
                for sample in audio_samples
            )
        )

    return sound_path


# ==========================================
# BACKGROUND API WORKER
# ==========================================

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
                timeout=5
            )

            response.raise_for_status()

            self.succeeded.emit(
                self.action,
                response.json()
            )

        except requests.RequestException as error:

            self.failed.emit(self.action, str(error))

        except ValueError as error:

            self.failed.emit(
                self.action,
                f"Invalid server response: {error}"
            )


# ==========================================
# DESKTOP PANEL
# ==========================================

class VisaMonitorPanel(QWidget):

    def __init__(self):

        super().__init__()

        self.setWindowTitle("Pakistan Visa Monitor")

        self.setWindowFlags(
            Qt.WindowType.WindowStaysOnTopHint |
            Qt.WindowType.Window
        )

        self.setFixedSize(360, 430)

        self.worker = None
        self.previous_state = None

        self.sound_muted = False
        self.warning_active = False

        self.setStyleSheet("""
            QWidget {
                background-color: #172033;
                color: white;
                font-family: Arial;
            }

            QLabel {
                color: white;
            }

            QPushButton {
                background-color: #263650;
                color: white;
                border: none;
                border-radius: 7px;
                padding: 10px;
                font-size: 12px;
                font-weight: bold;
            }

            QPushButton:hover {
                background-color: #365078;
            }

            QPushButton:disabled {
                background-color: #404958;
                color: #999999;
            }
        """)

        self.setup_sound()

        self.create_interface()

        # Refresh status every 3 seconds
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.check_status)
        self.timer.start(3000)

        self.check_status()

    # ======================================
    # SETUP SOUND
    # ======================================

    def setup_sound(self):

        sound_path = create_warning_sound()

        self.sound_effect = QSoundEffect(self)

        self.sound_effect.setSource(
            QUrl.fromLocalFile(str(sound_path))
        )

        self.sound_effect.setVolume(0.75)

        self.sound_effect.setLoopCount(-2)

    # ======================================
    # CONTROL WARNING SOUND
    # ======================================

    def start_warning_sound(self):

        if self.warning_active and not self.sound_muted:

            if not self.sound_effect.isPlaying():

                self.sound_effect.play()

    def stop_warning_sound(self):

        self.sound_effect.stop()

    def toggle_mute(self):

        self.sound_muted = not self.sound_muted

        if self.sound_muted:

            self.stop_warning_sound()
            self.mute_button.setText("UNMUTE")

        else:

            self.mute_button.setText("MUTE")

            if self.warning_active:
                self.start_warning_sound()

    # ======================================
    # CREATE INTERFACE
    # ======================================

    def create_interface(self):

        layout = QVBoxLayout()

        title = QLabel("PAKISTAN VISA MONITOR")

        title.setAlignment(Qt.AlignmentFlag.AlignCenter)

        title.setStyleSheet("""
            font-size: 17px;
            font-weight: bold;
            padding: 12px;
        """)

        layout.addWidget(title)

        self.status_label = QLabel("Status: CONNECTING...")

        self.status_label.setAlignment(
            Qt.AlignmentFlag.AlignCenter
        )

        self.status_label.setStyleSheet("""
            background-color: #263650;
            border-radius: 7px;
            padding: 12px;
            font-size: 14px;
            font-weight: bold;
        """)

        layout.addWidget(self.status_label)

        # Start and Pause
        first_row = QHBoxLayout()

        self.start_button = QPushButton("START")
        self.pause_button = QPushButton("PAUSE")

        self.start_button.clicked.connect(
            lambda: self.send_command("start")
        )

        self.pause_button.clicked.connect(
            lambda: self.send_command("pause")
        )

        first_row.addWidget(self.start_button)
        first_row.addWidget(self.pause_button)

        layout.addLayout(first_row)

        # Resume and Stop
        second_row = QHBoxLayout()

        self.resume_button = QPushButton("RESUME")
        self.stop_button = QPushButton("STOP")

        self.resume_button.clicked.connect(
            lambda: self.send_command("resume")
        )

        self.stop_button.clicked.connect(
            lambda: self.send_command("stop")
        )

        second_row.addWidget(self.resume_button)
        second_row.addWidget(self.stop_button)

        layout.addLayout(second_row)

        # Sound mute button
        self.mute_button = QPushButton("MUTE")

        self.mute_button.clicked.connect(
            self.toggle_mute
        )

        layout.addWidget(self.mute_button)

        self.connection_label = QLabel(
            "Backend: Connecting..."
        )

        self.connection_label.setAlignment(
            Qt.AlignmentFlag.AlignCenter
        )

        layout.addWidget(self.connection_label)

        self.last_check_label = QLabel(
            "Last check: Not available"
        )

        self.last_check_label.setAlignment(
            Qt.AlignmentFlag.AlignCenter
        )

        layout.addWidget(self.last_check_label)

        self.message_label = QLabel("")

        self.message_label.setAlignment(
            Qt.AlignmentFlag.AlignCenter
        )

        self.message_label.setWordWrap(True)

        layout.addWidget(self.message_label)

        self.setLayout(layout)

        # Prevent accidental Space-key activation
        # when a button has keyboard focus.
        buttons = [
            self.start_button,
            self.pause_button,
            self.resume_button,
            self.stop_button,
            self.mute_button
        ]

        for button in buttons:

            button.setFocusPolicy(
                Qt.FocusPolicy.NoFocus
            )

            button.setAutoDefault(False)
            button.setDefault(False)

        self.update_buttons("stopped")

    # ======================================
    # SEND COMMAND TO BACKEND
    # ======================================

    def send_command(self, command):

        endpoints = {
            "start": "/monitor/start",
            "pause": "/monitor/pause",
            "resume": "/monitor/resume",
            "stop": "/monitor/stop"
        }

        self.run_api_request(
            action=command,
            endpoint=endpoints[command],
            method="POST"
        )

    # ======================================
    # CHECK MONITORING STATUS
    # ======================================

    def check_status(self):

        if self.worker is not None:
            return

        self.run_api_request(
            action="status",
            endpoint="/monitor/status",
            method="GET"
        )

    # ======================================
    # RUN API REQUEST IN BACKGROUND
    # ======================================

    def run_api_request(self, action, endpoint, method):

        if self.worker is not None:
            return

        self.worker = ApiWorker(
            action,
            endpoint,
            method
        )

        self.worker.succeeded.connect(
            self.handle_success
        )

        self.worker.failed.connect(
            self.handle_error
        )

        self.worker.finished.connect(
            self.worker_finished
        )

        self.worker.start()

    # ======================================
    # HANDLE SUCCESSFUL RESPONSE
    # ======================================

    def handle_success(self, action, data):

        if action == "status":

            self.display_status(data)

        else:

            self.message_label.setText(
                data.get("message", "Command completed.")
            )

    # ======================================
    # DISPLAY STATUS
    # ======================================

    def display_status(self, data):

        state = data.get("state", "unknown")

        self.status_label.setText(
            f"Status: {state.replace('_', ' ').upper()}"
        )

        self.connection_label.setText(
            "Backend: Connected"
        )

        last_check = data.get(
            "last_successful_check_time"
        )

        if last_check:

            self.last_check_label.setText(
                f"Last successful check: {last_check}"
            )

        else:

            self.last_check_label.setText(
                "Last successful check: Not available"
            )

        last_error = data.get("last_error")

        # Connection expired
        if state == "connection_expired":

            self.warning_active = True

            self.message_label.setText(
                "WARNING: PROVIDER CONNECTION EXPIRED\n"
                "Monitoring has been paused.\n"
                "Restore the connection before resuming."
            )

            self.start_warning_sound()

            if self.previous_state != "connection_expired":

                QMessageBox.warning(
                    self,
                    "Connection Expired",
                    "The provider connection has expired.\n"
                    "Monitoring has been paused."
                )

        # Connection restored
        else:

            if self.previous_state == "connection_expired":

                self.warning_active = False

                self.stop_warning_sound()

                self.message_label.setText(
                    "Connection restored successfully.\n"
                    "Resume monitoring when ready."
                )

            elif last_error:

                self.message_label.setText(
                    f"Monitoring error: {last_error}"
                )

            elif state != "unknown":

                self.message_label.setText("")

        self.update_buttons(state)

        self.previous_state = state

    # ======================================
    # HANDLE API ERRORS
    # ======================================

    def handle_error(self, action, error):

        self.connection_label.setText(
            "Backend: Not connected"
        )

        self.message_label.setText(
            f"Could not contact backend:\n{error}"
        )

    # ======================================
    # UPDATE BUTTON STATES
    # ======================================

    def update_buttons(self, state):

        self.start_button.setEnabled(
            state == "stopped"
        )

        self.pause_button.setEnabled(
            state == "running"
        )

        self.resume_button.setEnabled(
            state == "paused"
        )

        self.stop_button.setEnabled(
            state in [
                "running",
                "paused",
                "connection_expired"
            ]
        )

    # ======================================
    # CLEAN UP WORKER
    # ======================================

    def worker_finished(self):

        self.worker = None

    # ======================================
    # CLOSE DESKTOP PANEL
    # ======================================

    def closeEvent(self, event):

        self.timer.stop()

        # Stop desktop audio when closing the panel.
        # Backend monitoring continues independently.
        self.warning_active = False
        self.stop_warning_sound()

        event.accept()


# ==========================================
# START APPLICATION
# ==========================================

app = QApplication(sys.argv)

window = VisaMonitorPanel()
window.show()

sys.exit(app.exec())
