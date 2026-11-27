# -*- coding: utf-8 -*-
"""IPDW Interpolation Algorithm for QGIS Processing.

This version improves the user experience:
* Detects whether the **`ipdw`** Python package is installed. If it is missing, the algorithm attempts to install it automatically using the same Python interpreter that runs QGIS.
* The **NoData** value is no longer exposed to the user – a sensible default of ``-9999`` is used internally.
* The rest of the logic is unchanged from the original implementation, preserving all functionality.
"""

import os
import math
import subprocess
import sys
import importlib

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
# GDAL import – required for raster output
# ---------------------------------------------------------------------------
try:
    from osgeo import gdal
except ImportError:
    gdal = None

# ---------------------------------------------------------------------------
# Helper: ensure the ``ipdw`` package is available, installing it on‑the‑fly if needed.
# ---------------------------------------------------------------------------

# ---------------------------------------------------------------------------
# Automatic IPDW dependency installer for QGIS
# ---------------------------------------------------------------------------

def _ensure_ipdw(feedback=None):

    import_dir = os.path.dirname(os.path.abspath(__file__))
    vendor_dir = os.path.join(import_dir, "_vendor")

    # Create a private dependency directory for this plugin
    os.makedirs(vendor_dir, exist_ok=True)

    # Make installed packages visible to QGIS Python
    if vendor_dir not in sys.path:
        sys.path.insert(0, vendor_dir)

    importlib.invalidate_caches()

    # 1. Check whether IPDW is already available
    try:
        return importlib.import_module("ipdw")

    except ImportError as initial_error:

        if feedback:
            feedback.pushInfo(
                "IPDW library not found. Starting automatic installation..."
            )

    # 2. Install IPDW into the plugin's private vendor directory
    command = [
        sys.executable,
        "-m",
        "pip",
        "install",
        "--upgrade",
        "--target",
        vendor_dir,
        "ipdw",
        "--disable-pip-version-check"
    ]

    if feedback:
        feedback.pushInfo(
            "Installing IPDW and its required Python dependencies..."
        )
        feedback.pushInfo(
            f"Python interpreter: {sys.executable}"
        )
        feedback.pushInfo(
            f"Installation directory: {vendor_dir}"
        )

    try:

        result = subprocess.run(
            command,
            capture_output=True,
            text=True,
            timeout=600
        )

        # 3. Check installation result
        if result.returncode != 0:

            error_message = (
                result.stderr or result.stdout or
                "Unknown pip installation error."
            )

            raise QgsProcessingException(
                "IPDW automatic installation failed.\n\n"
                f"Details:\n{error_message[-5000:]}"
            )

        # 4. Refresh Python import paths
        if vendor_dir not in sys.path:
            sys.path.insert(0, vendor_dir)

        importlib.invalidate_caches()

        # 5. Verify that IPDW can actually be imported
        ipdw_module = importlib.import_module("ipdw")

        if feedback:
            feedback.pushInfo(
                "IPDW installed and imported successfully!"
            )

        return ipdw_module

    except subprocess.TimeoutExpired:
        raise QgsProcessingException(
            "IPDW installation timed out after 10 minutes. "
            "Check your internet connection and try again."
        )

    except QgsProcessingException:
        raise

    except Exception as e:
        raise QgsProcessingException(
            "Could not install or import IPDW.\n\n"
            f"Details: {str(e)}"
        )

class IpdwInterpolationAlgorithm(QgsProcessingAlgorithm):
    # Parameter identifiers (used by QGIS)
    INPUT_POINTS = "INPUT_POINTS"
    VALUE_FIELD = "VALUE_FIELD"
    INPUT_AOI = "INPUT_AOI"
    INPUT_BARRIERS = "INPUT_BARRIERS"
    CELL_SIZE = "CELL_SIZE"
    N_NEAREST = "N_NEAREST"
    POWER = "POWER"
    OUTPUT = "OUTPUT"
    # No NODATA parameter – we use a fixed default internally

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
            "Interpolates point observations using Inverse Path Distance Weighting (IPDW)"
            "Plugin is python package developed by Kyle Wright (https://github.com/wrightky/ipdw) "
            "based on Stachelek & Madden (2015).\n\n"
            "The algorithm can account for barrier polygons (islands, coastlines) that force the "
            "path‑distance to travel around them.\n\n"
            "* The *ipdw* Python package will be installed automatically if it is not already present in the first run.\n"
            "* All of the inputs should be on the projected coordinate system.\n"
            "* NoData value is fixed at -9999"
        )

    def initAlgorithm(self, config=None):
        # 1. Input point observations
        self.addParameter(
            QgsProcessingParameterFeatureSource(
                self.INPUT_POINTS,
                "Input point layer",
                types=[QgsProcessing.TypeVectorPoint]
            )
        )
        # 2. Field to interpolate (numeric)
        self.addParameter(
            QgsProcessingParameterField(
                self.VALUE_FIELD,
                "Interpolation attribute (numeric)",
                parentLayerParameterName=self.INPUT_POINTS,
                type=QgsProcessingParameterField.Numeric
            )
        )
        # 3. AOI polygon (boundary)
        self.addParameter(
            QgsProcessingParameterFeatureSource(
                self.INPUT_AOI,
                "Boundary polygon (AOI)",
                types=[QgsProcessing.TypeVectorPolygon]
            )
        )
        # 4. Optional obstacle / island polygons
        self.addParameter(
            QgsProcessingParameterFeatureSource(
                self.INPUT_BARRIERS,
                "Obstacle / Island polygons (optional)",
                types=[QgsProcessing.TypeVectorPolygon],
                optional=True
            )
        )
        # 5. Target cell size (CRS units)
        self.addParameter(
            QgsProcessingParameterNumber(
                self.CELL_SIZE,
                "Target cell size",
                type=QgsProcessingParameterNumber.Double,
                defaultValue=25.0,
                minValue=0.001
            )
        )
        # 6. Number of nearest points (n_nearest)
        self.addParameter(
            QgsProcessingParameterNumber(
                self.N_NEAREST,
                "Number of nearest points (n_nearest)",
                type=QgsProcessingParameterNumber.Integer,
                defaultValue=100,
                minValue=1
            )
        )
        # 7. Power parameter (p)
        self.addParameter(
            QgsProcessingParameterNumber(
                self.POWER,
                "Power parameter (p)",
                type=QgsProcessingParameterNumber.Double,
                defaultValue=4.0,
                minValue=0.1
            )
        )
        # 8. Output raster destination
        self.addParameter(
            QgsProcessingParameterRasterDestination(
                self.OUTPUT,
                "Interpolated raster",
                createByDefault=True
            )
        )

    def processAlgorithm(self, parameters, context, feedback):
        """Run IPDW interpolation and write the result as a GeoTIFF."""
        # 0. Dependencies
        ipdw_mod = _ensure_ipdw(feedback)
        try:
            import numpy as np
        except ImportError as exc:
            raise QgsProcessingException(
                f"NumPy is required but could not be imported: {exc}"
            )

        if gdal is None:
            raise QgsProcessingException(
                "GDAL Python bindings (osgeo.gdal) are unavailable in this QGIS environment."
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
            raise QgsProcessingException("Cell size, nearest points, and power must be greater than zero.")

        # 2. CRS validation. Distances are calculated in the point layer CRS.
        target_crs = points_src.sourceCrs()
        if not target_crs.isValid():
            raise QgsProcessingException("The point layer does not have a valid CRS.")
        if target_crs.isGeographic():
            raise QgsProcessingException(
                f"Point layer CRS ({target_crs.authid()}) is geographic. "
                "Reproject the observations to a suitable projected CRS before running IPDW."
            )

        field_idx = points_src.fields().indexFromName(value_field)
        if field_idx < 0:
            raise QgsProcessingException(f"Field '{value_field}' was not found in the point layer.")
        if not points_src.fields().at(field_idx).isNumeric():
            raise QgsProcessingException(f"Field '{value_field}' must contain numeric values.")

        # 3. Merge and transform polygon geometries into the point layer CRS.
        def merge_and_reproject(source):
            if source is None:
                return None
            transform = None
            source_crs = source.sourceCrs()
            if source_crs != target_crs:
                transform = QgsCoordinateTransform(
                    source_crs, target_crs, context.transformContext()
                )
            geometries = []
            for feature in source.getFeatures():
                if feedback.isCanceled():
                    return None
                geom = QgsGeometry(feature.geometry())
                if geom.isNull() or geom.isEmpty():
                    continue
                if transform is not None:
                    result = geom.transform(transform)
                    if result != 0:
                        raise QgsProcessingException("Could not reproject a polygon geometry.")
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
            """Return polygon rings as QGIS point lists; reject non-polygon results."""
            if geometry is None or geometry.isEmpty():
                return []
            if geometry.isMultipart():
                parts = geometry.asMultiPolygon()
            else:
                polygon = geometry.asPolygon()
                parts = [polygon] if polygon else []
            if not parts or any(not poly or not poly[0] for poly in parts):
                raise QgsProcessingException(f"{label} does not contain a usable polygon geometry.")
            return parts

        feedback.setProgressText("Preparing AOI boundary...")
        aoi_geom = merge_and_reproject(aoi_src)
        if aoi_geom is None or aoi_geom.isEmpty():
            raise QgsProcessingException("No valid polygon geometry was found in the AOI layer.")

        aoi_parts = polygon_parts(aoi_geom, "AOI")
        # The IPDW Gridded API accepts one exterior boundary plus holes. A
        # disconnected/multipart AOI cannot safely be represented as one boundary.
        if len(aoi_parts) != 1:
            raise QgsProcessingException(
                "The AOI contains multiple disconnected polygon parts. "
                "Please dissolve them into one continuous polygon before running this version of IPDW."
            )
        aoi_polygon = aoi_parts[0]
        boundary_coords = [[pt.x(), pt.y()] for pt in aoi_polygon[0]]
        aoi_holes = [
            [[pt.x(), pt.y()] for pt in ring]
            for ring in aoi_polygon[1:]
        ]

        # 4. Convert barrier polygons to additional holes in the IPDW grid.
        barriers_geom = None
        if barriers_src is not None:
            feedback.setProgressText("Preparing obstacle polygons...")
            barriers_geom = merge_and_reproject(barriers_src)
            if barriers_geom is not None and not barriers_geom.isEmpty():
                for poly in polygon_parts(barriers_geom, "Barrier layer"):
                    # IPDW holes represent excluded areas. Include the exterior
                    # ring of each obstacle; interior rings are not needed here.
                    aoi_holes.append([[pt.x(), pt.y()] for pt in poly[0]])

        feedback.pushInfo(
            f"AOI vertices: {len(boundary_coords)}; excluded rings: {len(aoi_holes)}"
        )
        if feedback.isCanceled():
            return {}

        # 5. Collect valid point observations. Point coordinates are already in
        # target_crs because the point source defines that CRS.
        feedback.setProgressText("Collecting observation points...")
        input_locations = []
        input_values = []
        for feature in points_src.getFeatures():
            if feedback.isCanceled():
                return {}
            geom = feature.geometry()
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

            raw_value = feature[value_field]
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
                f"Only {len(input_values)} valid observations were found inside the AOI "
                "and outside barriers. At least three are required."
            )
        feedback.pushInfo(f"Valid observation points: {len(input_values)}")
        if feedback.isCanceled():
            return {}

        # 6. Build grid
        feedback.setProgress(30)
        feedback.setProgressText("Creating IPDW grid...")
        try:
            grid = ipdw_mod.Gridded(
                cellsize=cell_size,
                boundary=boundary_coords,
                holes=aoi_holes or None,
            )
        except Exception as exc:
            raise QgsProcessingException(f"Failed to create IPDW grid: {exc}")
        if feedback.isCanceled():
            return {}

        # 7. Interpolate
        feedback.setProgress(55)
        feedback.setProgressText("Running IPDW interpolation...")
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
            raise QgsProcessingException(f"IPDW interpolation failed: {exc}")
        if feedback.isCanceled():
            return {}

        if result_array.ndim != 2 or result_array.size == 0:
            raise QgsProcessingException(
                f"IPDW returned an unexpected result array with shape {result_array.shape}."
            )

        # 8. Write GeoTIFF
        feedback.setProgress(80)
        feedback.setProgressText("Writing output GeoTIFF...")
        output_dir = os.path.dirname(output_path)
        if output_dir:
            os.makedirs(output_dir, exist_ok=True)
        raster = np.where(np.isfinite(result_array), result_array, nodata).astype(np.float32)
        rows, cols = raster.shape
        driver = gdal.GetDriverByName("GTiff")
        if driver is None:
            raise QgsProcessingException("GDAL GeoTIFF driver is unavailable.")
        dataset = driver.Create(
            output_path,
            cols,
            rows,
            1,
            gdal.GDT_Float32,
            options=["COMPRESS=LZW", "TILED=YES"],
        )
        if dataset is None:
            raise QgsProcessingException(f"GDAL could not create the output file: {output_path}")

        try:
            extent = grid.extent
            xmin, _, _, ymax = extent
            dataset.SetGeoTransform((xmin, grid.cellsize, 0, ymax, 0, -grid.cellsize))
            dataset.SetProjection(target_crs.toWkt())
            band = dataset.GetRasterBand(1)
            band.WriteArray(raster)
            band.SetNoDataValue(nodata)
            band.FlushCache()
            dataset.FlushCache()
        finally:
            dataset = None

        feedback.setProgress(100)
        feedback.pushInfo(f"IPDW interpolation completed. Output saved to {output_path}")
        return {self.OUTPUT: output_path}
