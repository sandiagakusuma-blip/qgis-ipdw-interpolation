# -*- coding: utf-8 -*-
import os
from qgis.PyQt.QtGui import QIcon
from qgis.PyQt.QtWidgets import QAction
from qgis.core import QgsApplication
from .provider import IpdwProvider
from .ipdw_dialog import IpdwDialog


class IPDW_Interpolation:
    """Main plugin class handling registration and UI elements."""

    def __init__(self, iface):
        self.iface = iface
        self.provider = None
        self.action = None
        self.dialog = None

    def initProcessing(self):
        """Register the custom processing provider."""
        self.provider = IpdwProvider()
        QgsApplication.processingRegistry().addProvider(self.provider)

    def initGui(self):
        """Create menu entry and toolbar button when QGIS starts."""
        # Register provider first
        self.initProcessing()

        # Icon – look for an icon.png in the plugin folder, otherwise use a fallback
        icon_path = os.path.join(os.path.dirname(__file__), "icon.png")
        if os.path.exists(icon_path):
            icon = QIcon(icon_path)
        else:
            icon = QIcon(QgsApplication.iconPath('mActionCalculateField.svg'))

        # Action that opens the custom dialog
        self.action = QAction(icon, "IPDW Interpolation", self.iface.mainWindow())
        self.action.setStatusTip("Open the IPDW interpolation dialog")
        self.action.triggered.connect(self.run)

        # Add to QGIS UI
        self.iface.addPluginToMenu("&IPDW Interpolation", self.action)
        self.iface.addToolBarIcon(self.action)

    def run(self):
        """Show the custom dialog (creates it on first use)."""
        if self.dialog is None:
            self.dialog = IpdwDialog(parent=self.iface.mainWindow())
        self.dialog.show()
        self.dialog.raise_()
        self.dialog.activateWindow()

    def unload(self):
        """Cleanup when the plugin is disabled or removed."""
        if self.action:
            self.iface.removePluginMenu("&IPDW Interpolation", self.action)
            self.iface.removeToolBarIcon(self.action)
            del self.action
        if self.provider:
            QgsApplication.processingRegistry().removeProvider(self.provider)
