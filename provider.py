# -*- coding: utf-8 -*-
from qgis.core import QgsProcessingProvider
from .ipdw_algorithm import IpdwInterpolationAlgorithm


class IpdwProvider(QgsProcessingProvider):
    """Provider that registers the IPDW interpolation algorithm in the Processing toolbox."""

    def loadAlgorithms(self):
        """Add the algorithm to the provider."""
        self.addAlgorithm(IpdwInterpolationAlgorithm())

    def id(self):
        return "ipdw"

    def name(self):
        return "IPDW Tools"

    def longName(self):
        return "Inverse Path Distance Weighting (IPDW) Tools"
