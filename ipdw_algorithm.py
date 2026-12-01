# -*- coding: utf-8 -*-
"""IPDW Interpolation Algorithm for QGIS Processing.

This version:
*  all dependencies are bundled in the
  ``_vendor`` directory shipped with the plugin.
* Uses a **pure-Python Dijkstra** algorithm for path-distance calculation
  instead of the compiled ``scikit-fmm`` (skfmm) library.
* The NoData value is fixed at ``-9999`` and not exposed to the user.
"""

import os
import sys
import math

from qgis.core import (
    QgsProcessing,
    QgsProcessingAlgorithm,
    QgsProcessingException,
    QgsProcessingParameterFeatureSource,
    QgsProcessingParameterField,
    QgsProcessingParameterNumber,
    QgsProcessingParameterRasterDestination,
    QgsGeometry,
    QgsPointXY,
    QgsCoordinateTransform,
    QgsProject,
    QgsProcessingFeedback,
)

# ---------------------------------------------------------------------------
# GDAL – required for raster output
# ---------------------------------------------------------------------------
try:
    from osgeo import gdal
except ImportError:
    gdal = None

# ---------------------------------------------------------------------------
# Vendor path setup – make the bundled _vendor package importable
# ---------------------------------------------------------------------------
_plugin_dir = os.path.dirname(os.path.abspath(__file__))
_vendor_dir = os.path.join(_plugin_dir, "_vendor")
if _vendor_dir not in sys.path:
    sys.path.insert(0, _vendor_dir)

# Import the vendored Gridded class (uses Dijkstra internally)
from ._vendor.interpolate import Gridded  # noqa: E402


class IpdwInterpolationAlgorithm(QgsProcessingAlgorithm):
    """QGIS Processing algorithm for IPDW interpolation."""

    # Parameter identifiers
    INPUT_POINTS = "INPUT_POINTS"
    VALUE_FIELD = "VALUE_FIELD"
    INPUT_AOI = "INPUT_AOI"
    INPUT_BARRIERS = "INPUT_BARRIERS"
    CELL_SIZE = "CELL_SIZE"
    N_NEAREST = "N_NEAREST"
    POWER = "POWER"
    OUTPUT = "OUTPUT"

    def createInstance(self):
        return IpdwInterpolationAlgorithm()

    def name(self):
        return "ipdw_interpolation"

    def displayName(self):
        return "Inverse Path Distance Weighting (IPDW)"

    def group(self):
        return "Interpolation"

    def groupId(self):
        return "interpolation"

    def shortHelpString(self):
        return (
            "Interpolates point observations using Inverse Path Distance "
            "Weighting (IPDW), based on the method by Stachelek & Madden "
            "(2015).\n\n"
            "Path distances are computed with a pure-Python Dijkstra "
            "algorithm so no external compiled libraries (skfmm) are "
            "required.\n\n"
            "The algorithm can account for barrier polygons (islands, "
            "coastlines) that force the path distance to travel around "
            "them.\n\n"
            "• All inputs must use the same projected coordinate system.\n"
            "• NoData value is fixed at −9999."
        )

    # -----------------------------------------------------------------
    # Parameter definitions
    # -----------------------------------------------------------------
    def initAlgorithm(self, config=None):
        self.addParameter(
            QgsProcessingParameterFeatureSource(
                self.INPUT_POINTS,
                "Input point layer",
                types=[QgsProcessing.TypeVectorPoint],
            )
        )
        self.addParameter(
            QgsProcessingParameterField(
                self.VALUE_FIELD,
                "Interpolation attribute (numeric)",
                parentLayerParameterName=self.INPUT_POINTS,
                type=QgsProcessingParameterField.Numeric,
            )
        )
        self.addParameter(
            QgsProcessingParameterFeatureSource(
                self.INPUT_AOI,
                "Boundary polygon (AOI)",
                types=[QgsProcessing.TypeVectorPolygon],
            )
        )
        self.addParameter(
            QgsProcessingParameterFeatureSource(
                self.INPUT_BARRIERS,
                "Obstacle / Island polygons (optional)",
                types=[QgsProcessing.TypeVectorPolygon],
                optional=True,
            )
        )
        self.addParameter(
            QgsProcessingParameterNumber(
                self.CELL_SIZE,
                "Target cell size",
                type=QgsProcessingParameterNumber.Double,
                defaultValue=25.0,
                minValue=0.001,
            )
        )
        self.addParameter(
            QgsProcessingParameterNumber(
                self.N_NEAREST,
                "Number of nearest points (n_nearest)",
                type=QgsProcessingParameterNumber.Integer,
                defaultValue=100,
                minValue=1,
            )
        )
        self.addParameter(
            QgsProcessingParameterNumber(
                self.POWER,
                "Power parameter (p)",
                type=QgsProcessingParameterNumber.Double,
                defaultValue=4.0,
                minValue=0.1,
            )
        )
        self.addParameter(
            QgsProcessingParameterRasterDestination(
                self.OUTPUT,
                "Interpolated raster",
                createByDefault=True,
            )
        )

    # -----------------------------------------------------------------
    # Main processing logic
    # -----------------------------------------------------------------
    def processAlgorithm(self, parameters, context, feedback):
        """Run IPDW interpolation and write the result as a GeoTIFF."""

        # 0. NumPy / GDAL sanity checks
        try:
            import numpy as np
        except ImportError as exc:
            raise QgsProcessingException(
                f"NumPy is required but could not be imported: {exc}"
            )
        if gdal is None:
            raise QgsProcessingException(
                "GDAL Python bindings (osgeo.gdal) are unavailable."
            )

        # 1. Read parameters
        points_src = self.parameterAsSource(parameters, self.INPUT_POINTS, context)
        aoi_src = self.parameterAsSource(parameters, self.INPUT_AOI, context)
        barriers_src = self.parameterAsSource(parameters, self.INPUT_BARRIERS, context)
        value_field = self.parameterAsString(parameters, self.VALUE_FIELD, context)
        cell_size = self.parameterAsDouble(parameters, self.CELL_SIZE, context)
        n_nearest = self.parameterAsInt(parameters, self.N_NEAREST, context)
        power = self.parameterAsDouble(parameters, self.POWER, context)
        output_path = self.parameterAsOutputLayer(parameters, self.OUTPUT, context)
        nodata = -9999.0

        if points_src is None:
            raise QgsProcessingException("Could not read the input point layer.")
        if aoi_src is None:
            raise QgsProcessingException("Could not read the AOI polygon layer.")
        if not output_path:
            raise QgsProcessingException("No output raster path was specified.")
        if cell_size <= 0 or n_nearest < 1 or power <= 0:
            raise QgsProcessingException(
                "Cell size, nearest points, and power must be > 0."
            )

        # 2. CRS validation
        target_crs = points_src.sourceCrs()
        if not target_crs.isValid():
            raise QgsProcessingException(
                "The point layer does not have a valid CRS."
            )
        if target_crs.isGeographic():
            raise QgsProcessingException(
                f"Point layer CRS ({target_crs.authid()}) is geographic. "
                "Reproject to a projected CRS before running IPDW."
            )

        field_idx = points_src.fields().indexFromName(value_field)
        if field_idx < 0:
            raise QgsProcessingException(
                f"Field '{value_field}' was not found in the point layer."
            )
        if not points_src.fields().at(field_idx).isNumeric():
            raise QgsProcessingException(
                f"Field '{value_field}' must contain numeric values."
            )

        # 3. Merge & reproject polygon geometries
        def merge_and_reproject(source):
            if source is None:
                return None
            transform = None
            if source.sourceCrs() != target_crs:
                transform = QgsCoordinateTransform(
                    source.sourceCrs(), target_crs, context.transformContext()
                )
            geometries = []
            for feat in source.getFeatures():
                if feedback.isCanceled():
                    return None
                geom = QgsGeometry(feat.geometry())
                if geom.isNull() or geom.isEmpty():
                    continue
                if transform is not None:
                    if geom.transform(transform) != 0:
                        raise QgsProcessingException(
                            "Could not reproject a polygon geometry."
                        )
                if not geom.isGeosValid():
                    geom = geom.makeValid()
                if not geom.isNull() and not geom.isEmpty():
                    geometries.append(geom)
            if not geometries:
                return None
            merged = QgsGeometry.unaryUnion(geometries)
            if not merged.isGeosValid():
                merged = merged.makeValid()
            return merged

        def polygon_parts(geometry, label):
            if geometry is None or geometry.isEmpty():
                return []
            if geometry.isMultipart():
                parts = geometry.asMultiPolygon()
            else:
                poly = geometry.asPolygon()
                parts = [poly] if poly else []
            if not parts or any(not p or not p[0] for p in parts):
                raise QgsProcessingException(
                    f"{label} does not contain a usable polygon geometry."
                )
            return parts

        feedback.setProgressText("Preparing AOI boundary…")
        aoi_geom = merge_and_reproject(aoi_src)
        if aoi_geom is None or aoi_geom.isEmpty():
            raise QgsProcessingException(
                "No valid polygon geometry found in the AOI layer."
            )
        aoi_parts = polygon_parts(aoi_geom, "AOI")
        if len(aoi_parts) != 1:
            raise QgsProcessingException(
                "The AOI contains multiple disconnected polygon parts. "
                "Please dissolve them into one continuous polygon."
            )
        aoi_polygon = aoi_parts[0]
        boundary_coords = [[pt.x(), pt.y()] for pt in aoi_polygon[0]]
        aoi_holes = [
            [[pt.x(), pt.y()] for pt in ring] for ring in aoi_polygon[1:]
        ]

        # 4. Barrier polygons → additional holes
        barriers_geom = None
        if barriers_src is not None:
            feedback.setProgressText("Preparing obstacle polygons…")
            barriers_geom = merge_and_reproject(barriers_src)
            if barriers_geom is not None and not barriers_geom.isEmpty():
                for poly in polygon_parts(barriers_geom, "Barrier layer"):
                    aoi_holes.append([[pt.x(), pt.y()] for pt in poly[0]])

        feedback.pushInfo(
            f"AOI vertices: {len(boundary_coords)}; "
            f"excluded rings: {len(aoi_holes)}"
        )
        if feedback.isCanceled():
            return {}

        # 5. Collect valid point observations
        feedback.setProgressText("Collecting observation points…")
        input_locations = []
        input_values = []
        for feat in points_src.getFeatures():
            if feedback.isCanceled():
                return {}
            geom = feat.geometry()
            if geom.isNull() or geom.isEmpty():
                continue
            if geom.isMultipart():
                pts = geom.asMultiPoint()
                if not pts:
                    continue
                point = QgsPointXY(pts[0])
            else:
                point = QgsPointXY(geom.asPoint())

            point_geom = QgsGeometry.fromPointXY(point)
            if not aoi_geom.intersects(point_geom):
                continue
            if barriers_geom is not None and barriers_geom.intersects(point_geom):
                continue

            raw_value = feat[value_field]
            try:
                value = float(raw_value)
            except (TypeError, ValueError):
                continue
            if not math.isfinite(value):
                continue
            input_locations.append([point.x(), point.y()])
            input_values.append(value)

        if len(input_values) < 3:
            raise QgsProcessingException(
                f"Only {len(input_values)} valid observations found. "
                "At least three are required."
            )
        feedback.pushInfo(f"Valid observation points: {len(input_values)}")
        if feedback.isCanceled():
            return {}

        # 6. Build grid (uses vendored Gridded class)
        feedback.setProgress(30)
        feedback.setProgressText("Creating IPDW grid…")
        try:
            grid = Gridded(
                cellsize=cell_size,
                boundary=boundary_coords,
                holes=aoi_holes or None,
            )
        except Exception as exc:
            raise QgsProcessingException(f"Failed to create IPDW grid: {exc}")
        if feedback.isCanceled():
            return {}

        # 7. Interpolate (Dijkstra-based path distances)
        feedback.setProgress(55)
        feedback.setProgressText("Running IPDW interpolation (Dijkstra)…")
        nearest = min(n_nearest, len(input_values))
        try:
            result_array = grid.interpolate(
                np.asarray(input_locations, dtype=np.float64),
                np.asarray(input_values, dtype=np.float64),
                n_nearest=nearest,
                power=power,
                buffer=1,
            )
            result_array = np.asarray(result_array)
        except Exception as exc:
            raise QgsProcessingException(
                f"IPDW interpolation failed: {exc}"
            )
        if feedback.isCanceled():
            return {}

        if result_array.ndim != 2 or result_array.size == 0:
            raise QgsProcessingException(
                f"Unexpected result shape {result_array.shape}."
            )

        # 8. Write GeoTIFF
        feedback.setProgress(80)
        feedback.setProgressText("Writing output GeoTIFF…")
        output_dir = os.path.dirname(output_path)
        if output_dir:
            os.makedirs(output_dir, exist_ok=True)

        raster = np.where(
            np.isfinite(result_array), result_array, nodata
        ).astype(np.float32)
        rows, cols = raster.shape

        driver = gdal.GetDriverByName("GTiff")
        if driver is None:
            raise QgsProcessingException("GDAL GeoTIFF driver unavailable.")

        dataset = driver.Create(
            output_path, cols, rows, 1, gdal.GDT_Float32,
            options=["COMPRESS=LZW", "TILED=YES"],
        )
        if dataset is None:
            raise QgsProcessingException(
                f"GDAL could not create: {output_path}"
            )

        try:
            xmin = grid.extent[0]
            ymax = grid.extent[3]
            dataset.SetGeoTransform(
                (xmin, grid.cellsize, 0, ymax, 0, -grid.cellsize)
            )
            dataset.SetProjection(target_crs.toWkt())
            band = dataset.GetRasterBand(1)
            band.WriteArray(raster)
            band.SetNoDataValue(nodata)
            band.FlushCache()
            dataset.FlushCache()
        finally:
            dataset = None

        feedback.setProgress(100)
        feedback.pushInfo(
            f"IPDW interpolation completed. Output: {output_path}"
        )
        return {self.OUTPUT: output_path}
