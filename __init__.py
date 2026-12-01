# -*- coding: utf-8 -*-
"""
/***************************************************************************
 IPDW Interpolation Plugin
                                 A QGIS Plugin
 Inverse Path Distance Weighting (IPDW) interpolation with obstacle barriers.
 ***************************************************************************/
"""

def classFactory(iface):
    """Load and return the IPDW_Interpolation instance.

    :param iface: A QGIS interface instance.
    :type iface: QgsInterface
    """
    from .plugin import IPDW_Interpolation
    return IPDW_Interpolation(iface)
