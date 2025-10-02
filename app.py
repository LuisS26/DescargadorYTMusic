import os
import sys
import subprocess
import json
from PyQt6.QtWidgets import (
    QApplication, QWidget, QVBoxLayout, QLineEdit, QLabel,
    QPushButton, QCheckBox, QProgressBar, QTextEdit, QMessageBox
)
from PyQt6.QtCore import Qt, QThread, pyqtSignal

class Worker(QThread):
    estado    = pyqtSignal(str)
    progreso  = pyqtSignal(int)
    terminado = pyqtSignal()
    carpeta   = pyqtSignal(str)
    resumen   = pyqtSignal(list)

    def __init__(self, mode, arg=None):
        super().__init__()
        self.mode = mode
        self.arg = arg
        self._last_summary = None

    def run(self):
        if self.mode == 'download':
            cmd = [sys.executable, os.path.join(os.getcwd(), 'main.py'), self.arg]
        else:
            script_path = os.path.join(os.getcwd(), 'normalizar_volumen.py')
            carpeta = self.arg if self.arg else os.path.join(os.getcwd(), 'videos')
            cmd = [sys.executable, script_path, carpeta]

        proc = subprocess.Popen(
            cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            text=True, encoding='utf-8', errors='ignore'
        )

        output_lines = []
        for line in proc.stdout:
            line = line.rstrip()
            output_lines.append(line)

            # DESCARGA
            if line.startswith('DOWNLOAD:'):
                name = line.split('DOWNLOAD: ',1)[1]
                self.estado.emit(f'📥 Descargando: {name}')
            elif line.startswith('PROGRESS:'):
                pct = int(line.split(':',1)[1])
                self.progreso.emit(pct)
            elif line.startswith('PLAYLIST_DIR:'):
                path = line.split(':',1)[1]
                self.carpeta.emit(path)

            # NORMALIZACIÓN
            elif line.startswith('LOW_VOL:'):
                fname, vol = line.split(': ')[1].rsplit(' ',1)
                self.estado.emit(f'🎚 Bajo: {fname} ({vol} dB)')
            elif line.startswith('NORMALIZED:'):
                part = line.split('NORMALIZED: ',1)[1]
                self.estado.emit(f'✅ {part}')
            elif line.startswith('NORMAL:'):
                fname, vol = line.split(': ')[1].rsplit(' ',1)
                self.estado.emit(f'🔊 OK: {fname} ({vol})')
            elif line.startswith('SKIP:') or line.startswith('SKIP_TEMP:'):
                self.estado.emit(f'⚠️ {line}')
            elif line.startswith('SUMMARY_JSON:'):
                data = json.loads(line.split(':',1)[1])
                self._last_summary = data
                self.resumen.emit(data)
            elif line.startswith('DONE_DOWNLOAD'):
                self.estado.emit('✅ Descarga completada.')
            elif line.startswith('DONE_NORMALIZE'):
                self.estado.emit('✅ Normalización completada.')

        proc.wait()
        self.progreso.emit(100)

        # Si no se emitió el resumen, búscalo en la salida completa
        if self._last_summary is None:
            for line in output_lines:
                if line.startswith('SUMMARY_JSON:'):
                    try:
                        data = json.loads(line.split(':',1)[1])
                        self._last_summary = data
                        self.resumen.emit(data)
                    except Exception:
                        pass
                    break

        self.terminado.emit()


class App(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle('🎵 Descarga & Normalización')
        self.resize(600, 500)

        lay = QVBoxLayout(self)
        self.url_input    = QLineEdit(placeholderText='Enlace de playlist YouTube')
        self.chk_norm     = QCheckBox('🎚️ Normalizar tras descarga')
        btn_dl            = QPushButton('📥 Descargar')
        btn_norm          = QPushButton('🎧 Normalizar existentes')
        btn_open          = QPushButton('📂 Abrir carpeta')
        self.status       = QLabel('Estado: esperando...')
        self.status.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.bar          = QProgressBar()
        self.summary_text = QTextEdit(readOnly=True)

        for w in (self.url_input, self.chk_norm, btn_dl, btn_norm, btn_open,
                  self.status, self.bar, self.summary_text):
            lay.addWidget(w)

        btn_dl.clicked.connect(self.start_download)
        btn_norm.clicked.connect(self.start_normalize)
        btn_open.clicked.connect(self.open_folder)

        self.last_dir       = os.path.join(os.getcwd(), 'videos')
        self.download_worker = None

    def start_download(self):
        url = self.url_input.text().strip()
        if not url.startswith('http'):
            QMessageBox.warning(self, 'Error', 'Introduce un enlace válido.')
            return

        # Preparar UI
        self.bar.setValue(0)
        self.summary_text.clear()
        self.status.setText('Estado: iniciando descarga...')

        # Lanzar descarga
        self.download_worker = Worker('download', url)
        self.download_worker.estado.connect(
            lambda t: self.status.setText(f'Estado: {t}')
        )
        self.download_worker.progreso.connect(self.bar.setValue)
        self.download_worker.carpeta.connect(self._set_last_dir)
        self.download_worker.terminado.connect(self._on_download_finished)
        self.download_worker.start()

    def _on_download_finished(self):
        self.status.setText('✅ Descarga completada.')
        if self.chk_norm.isChecked():
            self.start_normalize()

    def start_normalize(self):
        if not (self.download_worker and self.download_worker.isRunning()):
            self.bar.setValue(0)
            self.summary_text.clear()

        self.status.setText('Estado: iniciando normalización...')
        # Usa la carpeta raíz 'videos' para normalizar todos los videos
        videos_root = os.path.join(os.getcwd(), 'videos')
        if not os.path.isdir(videos_root):
            QMessageBox.warning(self, 'Error', f'No existe la carpeta: {videos_root}')
            return
        self.normalize_worker = Worker('normalize', videos_root)
        self.normalize_worker.estado.connect(
            lambda t: self.status.setText(f'Estado: {t}')
        )
        self.normalize_worker.progreso.connect(self.bar.setValue)
        self.normalize_worker.resumen.connect(self.show_summary)
        self.normalize_worker.terminado.connect(self._on_normalize_finished)
        self.normalize_worker.start()

    def _on_normalize_finished(self):
        self.status.setText('✅ Proceso completo.')
        # Muestra el resumen si existe
        if hasattr(self.normalize_worker, '_last_summary') and self.normalize_worker._last_summary:
            self.show_summary(self.normalize_worker._last_summary)

    def _set_last_dir(self, path):
        self.last_dir = path

    def show_summary(self, items):
        self.summary_text.clear()
        normalizados = [itm for itm in items if itm['norm'] is not None]
        total = len(normalizados)
        self.summary_text.append(f'📊 Videos normalizados: {total}')
        for itm in normalizados:
            f = itm['file']
            o = itm['orig']
            n = itm['norm']
            line = f'{f}: volumen original = {o} dB → normalizado = {n} dB'
            self.summary_text.append(line)
        if total == 0:
            self.summary_text.append('No se normalizó ningún video.')

    def open_folder(self):
        if os.path.isdir(self.last_dir):
            os.startfile(self.last_dir)
        else:
            QMessageBox.information(self, 'Info', 'Carpeta no encontrada.')

if __name__ == '__main__':
    app = QApplication(sys.argv)
    w = App()
    w.show()
    sys.exit(app.exec())
