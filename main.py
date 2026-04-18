import sys

from PyQt6.QtCore import QThread, pyqtSignal
from PyQt6.QtWidgets import (
    QApplication, QCheckBox, QComboBox, QDialog, QDialogButtonBox,
    QDoubleSpinBox, QFileDialog, QGroupBox, QHBoxLayout, QLabel,
    QMainWindow, QMessageBox, QProgressBar, QPushButton, QScrollArea,
    QSpinBox, QTextEdit, QVBoxLayout, QWidget,
)

from processor import (
    ProcessConfig, ensure_output_dirs, process_single_file, scan_folder,
)

STYLESHEET = """
QMainWindow, QDialog { background-color: #f5f5f5; }
QMenuBar {
    background-color: #f5f5f5;
    color: #1a1a1a;
    border-bottom: 1px solid #cccccc;
}
QMenuBar::item { background: transparent; padding: 4px 10px; }
QMenuBar::item:selected { background-color: #0078d4; color: white; border-radius: 3px; }
QMenu {
    background-color: #ffffff;
    color: #1a1a1a;
    border: 1px solid #cccccc;
}
QMenu::item:selected { background-color: #0078d4; color: white; }
QLabel { color: #1a1a1a; }
QSpinBox, QDoubleSpinBox, QComboBox {
    color: #1a1a1a;
    background-color: #ffffff;
    border: 1px solid #cccccc;
    border-radius: 3px;
    padding: 2px 4px;
}
QSpinBox::up-button, QSpinBox::down-button,
QDoubleSpinBox::up-button, QDoubleSpinBox::down-button {
    subcontrol-origin: border;
    width: 16px;
    border-left: 1px solid #cccccc;
    background-color: #f0f0f0;
}
QSpinBox::up-button, QDoubleSpinBox::up-button { subcontrol-position: top right; }
QSpinBox::down-button, QDoubleSpinBox::down-button { subcontrol-position: bottom right; }
QSpinBox::up-button:hover, QSpinBox::down-button:hover,
QDoubleSpinBox::up-button:hover, QDoubleSpinBox::down-button:hover {
    background-color: #d0d0d0;
}
QSpinBox::up-button:pressed, QSpinBox::down-button:pressed,
QDoubleSpinBox::up-button:pressed, QDoubleSpinBox::down-button:pressed {
    background-color: #b0b0b0;
}
QComboBox::drop-down { border-left: 1px solid #cccccc; width: 20px; background-color: #f0f0f0; }
QComboBox QAbstractItemView { color: #1a1a1a; background-color: #ffffff; selection-background-color: #0078d4; selection-color: white; }
QGroupBox {
    font-weight: bold;
    border: 1px solid #cccccc;
    border-radius: 6px;
    margin-top: 8px;
    padding: 6px;
}
QGroupBox::title { subcontrol-origin: margin; left: 8px; padding: 0 4px; }
QPushButton {
    background-color: #0078d4;
    color: white;
    border: none;
    border-radius: 4px;
    padding: 6px 14px;
    font-size: 13px;
    min-width: 90px;
}
QPushButton:disabled { background-color: #aaaaaa; }
QPushButton:hover:!disabled { background-color: #005fa3; }
QPushButton#btn_abort { background-color: #c42b1c; }
QPushButton#btn_abort:hover:!disabled { background-color: #a02315; }
QProgressBar {
    border: 1px solid #cccccc;
    border-radius: 4px;
    height: 18px;
    text-align: center;
}
QProgressBar::chunk { background-color: #0078d4; border-radius: 3px; }
QTextEdit {
    background-color: #ffffff;
    border: 1px solid #cccccc;
    border-radius: 4px;
    font-family: Consolas, monospace;
    font-size: 12px;
}
"""


class WorkerThread(QThread):
    progress = pyqtSignal(int)
    file_done = pyqtSignal(dict)
    finished = pyqtSignal(int, int)

    def __init__(self, folder_path: str, file_list: list, config: ProcessConfig, parent=None):
        super().__init__(parent)
        self.folder_path = folder_path
        self.file_list = file_list
        self.config = config
        self._abort = False

    def abort(self):
        self._abort = True

    def run(self):
        processed_dir, ok_dir, errors_dir = ensure_output_dirs(self.folder_path)
        total_ok = 0
        total_err = 0

        for i, src_path in enumerate(self.file_list):
            if self._abort:
                break
            result = process_single_file(src_path, processed_dir, ok_dir, errors_dir, self.config)
            if result['success']:
                total_ok += 1
            else:
                total_err += 1
            self.progress.emit(i + 1)
            self.file_done.emit(result)

        self.finished.emit(total_ok, total_err)


class SettingsDialog(QDialog):
    def __init__(self, config: ProcessConfig, parent=None):
        super().__init__(parent)
        self.setWindowTitle('Configuración')
        self.setMinimumWidth(420)
        self._config = config
        self._build_ui()

    def _spinbox(self, lo, hi, val, step=1, suffix=''):
        sb = QSpinBox()
        sb.setRange(lo, hi)
        sb.setValue(val)
        sb.setSingleStep(step)
        if suffix:
            sb.setSuffix(suffix)
        return sb

    def _double_spinbox(self, lo, hi, val, step=0.5, decimals=1, suffix=''):
        sb = QDoubleSpinBox()
        sb.setRange(lo, hi)
        sb.setValue(val)
        sb.setSingleStep(step)
        sb.setDecimals(decimals)
        if suffix:
            sb.setSuffix(suffix)
        return sb

    def _row(self, label_text, widget, tooltip=''):
        layout = QHBoxLayout()
        lbl = QLabel(label_text)
        lbl.setMinimumWidth(160)
        if tooltip:
            widget.setToolTip(tooltip)
            lbl.setToolTip(tooltip)
        layout.addWidget(lbl)
        layout.addWidget(widget)
        return layout

    def _build_ui(self):
        c = self._config
        root = QVBoxLayout(self)

        # --- Output geometry ---
        geo_box = QGroupBox('Geometría de salida')
        geo_layout = QVBoxLayout(geo_box)
        self.sb_width = self._spinbox(1, 9999, c.target_width, suffix=' px')
        self.sb_height = self._spinbox(1, 9999, c.target_height, suffix=' px')
        self.sb_dpi = self._spinbox(1, 1200, c.target_dpi, suffix=' dpi')
        geo_layout.addLayout(self._row('Ancho', self.sb_width))
        geo_layout.addLayout(self._row('Alto', self.sb_height))
        geo_layout.addLayout(self._row('DPI', self.sb_dpi))
        root.addWidget(geo_box)

        # --- File size ---
        size_box = QGroupBox('Límites de tamaño de archivo')
        size_layout = QVBoxLayout(size_box)
        self.sb_min_kb = self._spinbox(1, 10240, c.min_size_bytes // 1024, suffix=' KB')
        self.sb_max_kb = self._spinbox(1, 10240, c.max_size_bytes // 1024, suffix=' KB')
        size_layout.addLayout(self._row('Tamaño mínimo', self.sb_min_kb))
        size_layout.addLayout(self._row('Tamaño máximo', self.sb_max_kb))
        root.addWidget(size_box)

        # --- JPEG quality ---
        q_box = QGroupBox('Ajuste de calidad JPEG')
        q_layout = QVBoxLayout(q_box)
        self.sb_q_start = self._spinbox(1, 95, c.quality_start)
        self.sb_q_min = self._spinbox(1, 95, c.quality_min)
        self.sb_q_max = self._spinbox(1, 95, c.quality_max)
        self.sb_q_step = self._spinbox(1, 20, c.quality_step)
        q_layout.addLayout(self._row('Calidad inicial', self.sb_q_start,
            'Calidad JPEG inicial (1–95). 85 equilibra tamaño y nitidez.'))
        q_layout.addLayout(self._row('Calidad mínima', self.sb_q_min,
            'Calidad mínima permitida. Por debajo de ~20 aparecen artefactos visibles.'))
        q_layout.addLayout(self._row('Calidad máxima', self.sb_q_max,
            'Calidad máxima usada cuando el archivo es muy pequeño. 95 es casi sin pérdida.'))
        q_layout.addLayout(self._row('Paso de calidad', self.sb_q_step,
            'Ajuste de calidad por iteración. Menor = ajuste más fino.'))
        root.addWidget(q_box)

        # --- Upscale guard ---
        up_box = QGroupBox('Control de ampliación')
        up_layout = QVBoxLayout(up_box)
        self.sb_upscale = self._double_spinbox(1.0, 20.0, c.max_upscale_factor)
        up_layout.addLayout(self._row('Factor máximo de ampliación', self.sb_upscale,
            'Rechaza imágenes que necesiten ampliarse más de este número de veces.'))
        root.addWidget(up_box)

        # --- Blur detection ---
        blur_box = QGroupBox('Detección de desenfoque')
        blur_layout = QVBoxLayout(blur_box)
        self.chk_blur = QCheckBox('Activar verificación de desenfoque')
        self.chk_blur.setChecked(c.blur_check_enabled)
        self.sb_blur = self._double_spinbox(0.0, 10000.0, c.blur_threshold, step=5.0)
        self.sb_blur.setEnabled(c.blur_check_enabled)
        self.chk_blur.toggled.connect(self.sb_blur.setEnabled)
        blur_layout.addWidget(self.chk_blur)
        blur_layout.addLayout(self._row('Umbral de desenfoque', self.sb_blur,
            'Puntuación de nitidez basada en varianza de bordes. Nítida >100, borrosa <30.'))
        root.addWidget(blur_box)

        # --- Output format ---
        fmt_box = QGroupBox('Formato de salida')
        fmt_layout = QVBoxLayout(fmt_box)
        self.cmb_format = QComboBox()
        self.cmb_format.addItems(['JPEG', 'PNG'])
        self.cmb_format.setCurrentText(c.output_format)
        self.lbl_fmt_warn = QLabel('⚠ El requisito oficial SAT/CURP es JPEG.')
        self.lbl_fmt_warn.setStyleSheet('color: #c42b1c; font-size: 11px;')
        self.lbl_fmt_warn.setVisible(c.output_format == 'PNG')
        self.cmb_format.currentTextChanged.connect(
            lambda t: self.lbl_fmt_warn.setVisible(t == 'PNG')
        )
        fmt_row = QHBoxLayout()
        fmt_lbl = QLabel('Formato de salida')
        fmt_lbl.setMinimumWidth(160)
        fmt_row.addWidget(fmt_lbl)
        fmt_row.addWidget(self.cmb_format)
        fmt_layout.addLayout(fmt_row)
        fmt_layout.addWidget(self.lbl_fmt_warn)
        root.addWidget(fmt_box)

        # --- Buttons ---
        btn_box = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok |
            QDialogButtonBox.StandardButton.Cancel |
            QDialogButtonBox.StandardButton.RestoreDefaults
        )
        btn_box.accepted.connect(self._on_ok)
        btn_box.rejected.connect(self.reject)
        btn_box.button(QDialogButtonBox.StandardButton.RestoreDefaults).clicked.connect(
            self._restore_defaults
        )
        root.addWidget(btn_box)

    def _restore_defaults(self):
        d = ProcessConfig()
        self.sb_width.setValue(d.target_width)
        self.sb_height.setValue(d.target_height)
        self.sb_dpi.setValue(d.target_dpi)
        self.sb_min_kb.setValue(d.min_size_bytes // 1024)
        self.sb_max_kb.setValue(d.max_size_bytes // 1024)
        self.sb_q_start.setValue(d.quality_start)
        self.sb_q_min.setValue(d.quality_min)
        self.sb_q_max.setValue(d.quality_max)
        self.sb_q_step.setValue(d.quality_step)
        self.sb_upscale.setValue(d.max_upscale_factor)
        self.chk_blur.setChecked(d.blur_check_enabled)
        self.sb_blur.setValue(d.blur_threshold)
        self.cmb_format.setCurrentText(d.output_format)

    def _on_ok(self):
        min_kb = self.sb_min_kb.value()
        max_kb = self.sb_max_kb.value()
        q_min = self.sb_q_min.value()
        q_max = self.sb_q_max.value()
        q_start = self.sb_q_start.value()

        errors = []
        if min_kb >= max_kb:
            errors.append('El tamaño mínimo debe ser menor que el máximo.')
        if q_min >= q_max:
            errors.append('La calidad mínima debe ser menor que la máxima.')
        if not (q_min <= q_start <= q_max):
            errors.append('La calidad inicial debe estar entre la mínima y la máxima.')
        if self.sb_width.value() <= 0 or self.sb_height.value() <= 0:
            errors.append('El ancho y el alto deben ser mayores que 0.')
        if self.sb_upscale.value() < 1.0:
            errors.append('El factor máximo de ampliación debe ser al menos 1.0.')

        if errors:
            QMessageBox.warning(self, 'Configuración inválida', '\n'.join(errors))
            return

        self._config = ProcessConfig(
            target_width=self.sb_width.value(),
            target_height=self.sb_height.value(),
            target_dpi=self.sb_dpi.value(),
            min_size_bytes=min_kb * 1024,
            max_size_bytes=max_kb * 1024,
            quality_start=q_start,
            quality_min=q_min,
            quality_max=q_max,
            quality_step=self.sb_q_step.value(),
            max_upscale_factor=self.sb_upscale.value(),
            blur_check_enabled=self.chk_blur.isChecked(),
            blur_threshold=self.sb_blur.value(),
            output_format=self.cmb_format.currentText(),
        )
        self.accept()

    def get_config(self) -> ProcessConfig:
        return self._config


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle('Procesador de Fotos SAT/CURP')
        self.setMinimumSize(720, 520)
        self._worker: WorkerThread | None = None
        self._file_list: list = []
        self._folder_path: str = ''
        self._config = ProcessConfig.load()
        self._build_ui()
        self.setStyleSheet(STYLESHEET)

    def _build_ui(self):
        help_menu = self.menuBar().addMenu('Ayuda')
        help_menu.addAction('Acerca de').triggered.connect(self._on_about)

        central = QWidget()
        self.setCentralWidget(central)
        root = QVBoxLayout(central)
        root.setSpacing(8)
        root.setContentsMargins(12, 12, 12, 12)

        # Folder row
        folder_row = QHBoxLayout()
        self.btn_select = QPushButton('Seleccionar carpeta')
        self.btn_select.clicked.connect(self.on_select_folder)
        self.lbl_folder = QLabel('Ninguna carpeta seleccionada')
        self.lbl_folder.setStyleSheet('color: #555555;')
        self.btn_settings = QPushButton('Configuración ⚙')
        self.btn_settings.clicked.connect(self.on_settings)
        folder_row.addWidget(self.btn_select)
        folder_row.addWidget(self.lbl_folder, stretch=1)
        folder_row.addWidget(self.btn_settings)
        root.addLayout(folder_row)

        # Count label
        self.lbl_count = QLabel('')
        self.lbl_count.setStyleSheet('color: #333333; font-size: 12px;')
        root.addWidget(self.lbl_count)

        # Action row
        action_row = QHBoxLayout()
        self.btn_start = QPushButton('Iniciar procesamiento')
        self.btn_start.setEnabled(False)
        self.btn_start.clicked.connect(self.on_start)
        self.btn_abort = QPushButton('Cancelar')
        self.btn_abort.setObjectName('btn_abort')
        self.btn_abort.setVisible(False)
        self.btn_abort.clicked.connect(self.on_abort)
        action_row.addWidget(self.btn_start)
        action_row.addWidget(self.btn_abort)
        action_row.addStretch()
        root.addLayout(action_row)

        # Progress bar
        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 1)
        self.progress_bar.setValue(0)
        root.addWidget(self.progress_bar)

        # Log area
        self.log_area = QTextEdit()
        self.log_area.setReadOnly(True)
        self.log_area.setMinimumHeight(200)
        root.addWidget(self.log_area, stretch=1)

        # Summary
        self.lbl_summary = QLabel('')
        self.lbl_summary.setStyleSheet('font-size: 13px; font-weight: bold;')
        root.addWidget(self.lbl_summary)

    def _on_about(self):
        QMessageBox.about(self, 'Acerca de',
            'Procesador de Fotos SAT/CURP\n\n'
            'Copyright 2026.   Alberto Yañez\n'
            'albyanez@gmail.com'
        )

    def on_select_folder(self):
        folder = QFileDialog.getExistingDirectory(self, 'Seleccionar carpeta de imágenes')
        if not folder:
            return
        self._folder_path = folder
        self.lbl_folder.setText(folder)
        self._file_list = scan_folder(folder)
        count = len(self._file_list)
        self.lbl_count.setText(f'{count} imagen(es) encontrada(s)')
        self.btn_start.setEnabled(count > 0)
        self.log_area.clear()
        self.lbl_summary.setText('')
        self.progress_bar.setValue(0)
        self.progress_bar.setRange(0, max(count, 1))

    def on_settings(self):
        dlg = SettingsDialog(self._config, self)
        dlg.setStyleSheet(STYLESHEET)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            self._config = dlg.get_config()
            self._config.save()

    def on_start(self):
        if not self._file_list:
            return
        self.btn_start.setEnabled(False)
        self.btn_select.setEnabled(False)
        self.btn_settings.setEnabled(False)
        self.btn_abort.setVisible(True)
        self.btn_abort.setEnabled(True)
        self.log_area.clear()
        self.lbl_summary.setText('Procesando…')
        self.progress_bar.setValue(0)
        self.progress_bar.setRange(0, len(self._file_list))

        self._worker = WorkerThread(self._folder_path, self._file_list, self._config)
        self._worker.progress.connect(self.on_progress)
        self._worker.file_done.connect(self.on_file_done)
        self._worker.finished.connect(self.on_finished)
        self._worker.start()

    def on_abort(self):
        if self._worker:
            self._worker.abort()
        self.btn_abort.setEnabled(False)
        self.lbl_summary.setText('Cancelando al terminar el archivo actual…')

    def on_progress(self, index: int):
        self.progress_bar.setValue(index)

    def on_file_done(self, result: dict):
        if result['success']:
            line = (
                f'<span style="color:#1a7f37;">&#x2713; {result["filename"]}'
                f' &rarr; {result["size_kb"]:.1f} KB'
                f' (q={result["quality"]})</span>'
            )
        else:
            escaped_err = (
                result['error']
                .replace('&', '&amp;')
                .replace('<', '&lt;')
                .replace('>', '&gt;')
            )
            line = (
                f'<span style="color:#c42b1c;">&#x2717; {result["filename"]}'
                f' &mdash; {escaped_err}</span>'
            )
        self.log_area.append(line)
        sb = self.log_area.verticalScrollBar()
        sb.setValue(sb.maximum())

    def on_finished(self, ok: int, errors: int):
        self.btn_start.setEnabled(True)
        self.btn_select.setEnabled(True)
        self.btn_settings.setEnabled(True)
        self.btn_abort.setVisible(False)
        self.btn_abort.setEnabled(True)
        total = ok + errors
        self.lbl_summary.setText(
            f'Listo — {total} archivo(s) procesado(s): {ok} exitoso(s), {errors} con error.'
        )
        self._worker = None


if __name__ == '__main__':
    app = QApplication(sys.argv)
    app.setApplicationName('Procesador de Fotos SAT/CURP')
    window = MainWindow()
    window.show()
    sys.exit(app.exec())
