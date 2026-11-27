# -*- coding: utf-8 -*-
"""Custom dialog for IPDW interpolation.
Provides a user‑friendly window with layer selectors, parameter widgets,
progress bar, and a background task that runs the processing algorithm
without freezing QGIS.
"""

import os
import tempfile
from qgis.PyQt.QtWidgets import (
    QDialog,
    QVBoxLayout,
    QHBoxLayout,
    QFormLayout,
    QGroupBox,
    QLabel,
    QPushButton,
    QProgressBar,
    QSpinBox,
    QDoubleSpinBox,
    QCheckBox,
    QMessageBox,
)
from qgis.PyQt.QtCore import Qt
from qgis.core import (
    QgsApplication,
    QgsProject,
    QgsRasterLayer,
    QgsTask,
    QgsProcessingFeedback,
    QgsMapLayerProxyModel,
    QgsFieldProxyModel,
)
from qgis.gui import (
    QgsMapLayerComboBox,
    QgsFieldComboBox,
    QgsFileWidget,
)
import processing


class IpdwWorkerTask(QgsTask):
    """Background task that executes the IPDW algorithm.
    It reports progress via QgsProcessingFeedback and optionally loads the
    resulting raster into the map canvas when finished.
    """

    def __init__(self, description, params, load_output=True):
        super().__init__(description, QgsTask.CanCancel)
        self.params = params
        self.load_output = load_output
        self.output_path = None
        self.error_message = None
        self.feedback = QgsProcessingFeedback()
        self.feedback.progressChanged.connect(self.setProgress)

    def run(self):
        try:
            result = processing.run(
                "ipdw:ipdw_interpolation",
                self.params,
                feedback=self.feedback,
            )
            self.output_path = result.get("OUTPUT")
            return True
        except Exception as e:
            self.error_message = str(e)
            return False

    def finished(self, success):
        if success and self.output_path and self.load_output:
            layer = QgsRasterLayer(self.output_path, "IPDW Result")
            if layer.isValid():
                QgsProject.instance().addMapLayer(layer)


class IpdwDialog(QDialog):
    """Main UI dialog displayed when the user activates the plugin."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("IPDW Interpolation")
        self.resize(540, 580)
        self.current_task = None
        self._build_ui()

    # ---------------------------------------------------------------------
    # UI construction
    # ---------------------------------------------------------------------
    def _build_ui(self):
        main_layout = QVBoxLayout(self)

        # -----------------------------------------------------------------
        # 1. Layer selection group
        # -----------------------------------------------------------------
        grp_layers = QGroupBox("Input Layers")
        form_layers = QFormLayout(grp_layers)

        self.points_combo = QgsMapLayerComboBox()
        self.points_combo.setFilters(QgsMapLayerProxyModel.PointLayer)
        form_layers.addRow("Point observations:", self.points_combo)

        self.field_combo = QgsFieldComboBox()
        # will be set when a point layer is chosen
        self.field_combo.setFilters(QgsFieldProxyModel.Numeric)
        self.field_combo.setLayer(self.points_combo.currentLayer())
        self.points_combo.layerChanged.connect(self.field_combo.setLayer)
        form_layers.addRow("Interpolation field:", self.field_combo)

        self.aoi_combo = QgsMapLayerComboBox()
        self.aoi_combo.setFilters(QgsMapLayerProxyModel.PolygonLayer)
        form_layers.addRow("Boundary (AOI) polygon:", self.aoi_combo)

        self.barriers_combo = QgsMapLayerComboBox()
        self.barriers_combo.setFilters(QgsMapLayerProxyModel.PolygonLayer)
        self.barriers_combo.setAllowEmptyLayer(True)
        form_layers.addRow("Obstacle / island polygons (optional):", self.barriers_combo)

        main_layout.addWidget(grp_layers)

        # -----------------------------------------------------------------
        # 2. Interpolation parameters group
        # -----------------------------------------------------------------
        grp_params = QGroupBox("Interpolation Parameters")
        form_params = QFormLayout(grp_params)

        self.cell_size_spin = QDoubleSpinBox()
        self.cell_size_spin.setRange(0.001, 1_000_000)
        self.cell_size_spin.setDecimals(3)
        self.cell_size_spin.setValue(25.0)
        self.cell_size_spin.setSuffix(" m")
        form_params.addRow("Cell size:", self.cell_size_spin)

        self.n_nearest_spin = QSpinBox()
        self.n_nearest_spin.setRange(1, 10_000)
        self.n_nearest_spin.setValue(100)
        form_params.addRow("Nearest points (n_nearest):", self.n_nearest_spin)

        self.power_spin = QDoubleSpinBox()
        self.power_spin.setRange(0.1, 20.0)
        self.power_spin.setSingleStep(0.5)
        self.power_spin.setValue(4.0)
        form_params.addRow("Power (p):", self.power_spin)

        #self.nodata_spin = QDoubleSpinBox()
        #self.nodata_spin.setRange(-1e9, 1e9)
        #self.nodata_spin.setDecimals(1)
        #self.nodata_spin.setValue(-9999.0)
        #form_params.addRow("NoData value:", self.nodata_spin)

        main_layout.addWidget(grp_params)

        # -----------------------------------------------------------------
        # 3. Output group
        # -----------------------------------------------------------------
        grp_output = QGroupBox("Output")
        form_output = QFormLayout(grp_output)

        self.output_file = QgsFileWidget()
        self.output_file.setStorageMode(QgsFileWidget.SaveFile)
        self.output_file.setFilter("GeoTIFF (*.tif *.tiff)")
        form_output.addRow("Output raster:", self.output_file)

        self.chk_load = QCheckBox("Load raster into canvas after completion")
        self.chk_load.setChecked(True)
        form_output.addRow("", self.chk_load)

        main_layout.addWidget(grp_output)

        # -----------------------------------------------------------------
        # 4. Status & progress
        # -----------------------------------------------------------------
        self.status_label = QLabel("Ready")
        self.status_label.setStyleSheet("color:#555; font-style:italic;")
        main_layout.addWidget(self.status_label)

        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setVisible(False)
        main_layout.addWidget(self.progress_bar)

        # -----------------------------------------------------------------
        # 5. Action buttons
        # -----------------------------------------------------------------
        btn_layout = QHBoxLayout()

        self.btn_open_proc = QPushButton("Open in Processing Dialog…")
        self.btn_open_proc.setToolTip("Switch to the native QGIS processing dialog (batch, models, etc.)")
        self.btn_open_proc.clicked.connect(self._open_processing_dialog)
        btn_layout.addWidget(self.btn_open_proc)

        btn_layout.addStretch()

        self.btn_run = QPushButton("Run Interpolation")
        self.btn_run.setDefault(True)
        self.btn_run.setStyleSheet("font-weight:bold; padding:6px 14px;")
        self.btn_run.clicked.connect(self._run)
        btn_layout.addWidget(self.btn_run)

        self.btn_close = QPushButton("Close")
        self.btn_close.clicked.connect(self.reject)
        btn_layout.addWidget(self.btn_close)

        main_layout.addLayout(btn_layout)

    # ---------------------------------------------------------------------
    # Helper slots
    # ---------------------------------------------------------------------
    def _open_processing_dialog(self):
        """Fallback to the generic processing dialog for this algorithm."""
        self.close()
        processing.execAlgorithmDialog("ipdw:ipdw_interpolation")

    def _run(self):
        # ---- Validate required inputs ----
        point_layer = self.points_combo.currentLayer()
        if not point_layer:
            QMessageBox.warning(self, "Input missing", "Please select a point observations layer.")
            return
        field_name = self.field_combo.currentField()
        if not field_name:
            QMessageBox.warning(self, "Input missing", "Please select a numeric attribute field.")
            return
        aoi_layer = self.aoi_combo.currentLayer()
        if not aoi_layer:
            QMessageBox.warning(self, "Input missing", "Please select a boundary (AOI) polygon layer.")
            return
        out_path = self.output_file.filePath().strip()
        if not out_path:
            # default to temporary location if left empty
            out_path = os.path.join(tempfile.gettempdir(), "ipdw_result.tif")
            self.output_file.setFilePath(out_path)
        if not out_path.lower().endswith('.tif'):
            out_path += '.tif'
            self.output_file.setFilePath(out_path)

        params = {
            "INPUT_POINTS": point_layer,
            "VALUE_FIELD": field_name,
            "INPUT_AOI": aoi_layer,
            "INPUT_BARRIERS": self.barriers_combo.currentLayer(),
            "CELL_SIZE": self.cell_size_spin.value(),
            "N_NEAREST": self.n_nearest_spin.value(),
            "POWER": self.power_spin.value(),
            #"NODATA": self.nodata_spin.value(),
            "OUTPUT": out_path,
        }

        # UI state while running
        self.btn_run.setEnabled(False)
        self.progress_bar.setVisible(True)
        self.progress_bar.setValue(0)
        self.status_label.setText("Running IPDW interpolation…")

        # Create and start background task
        self.current_task = IpdwWorkerTask(
            "IPDW Interpolation",
            params,
            load_output=self.chk_load.isChecked(),
        )
        self.current_task.progressChanged.connect(self._on_progress)
        self.current_task.taskCompleted.connect(self._on_success)
        self.current_task.taskTerminated.connect(self._on_failure)
        QgsApplication.taskManager().addTask(self.current_task)

    # ---------------------------------------------------------------------
    # Task callbacks
    # ---------------------------------------------------------------------
    def _on_progress(self, value):
        self.progress_bar.setValue(int(value))
        self.status_label.setText(f"IPDW interpolation… {int(value)}%")

    def _on_success(self):
        self.btn_run.setEnabled(True)
        self.progress_bar.setValue(100)
        self.status_label.setText("Interpolation completed successfully.")
        QMessageBox.information(
            self,
            "Success",
            f"IPDW interpolation finished.\n\nOutput saved to:\n{self.output_file.filePath()}",
        )

    def _on_failure(self):
        self.btn_run.setEnabled(True)
        err = self.current_task.error_message or "Unknown error"
        self.status_label.setText("Interpolation failed.")
        QMessageBox.critical(
            self,
            "Error",
            f"IPDW interpolation failed:\n\n{err}",
        )
