#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""IPDW interpolation core modified.

Based on the ``ipdw`` Python package by Kyle Wright
(https://github.com/wrightky/ipdw, MIT License), with the following change:

* **``skfmm`` dependency removed** – changed with ``dijkstra_distance.py``
  (bundled in the same ``_vendor`` directory).

No compiled C extensions are required.

Reference:
    Stachelek, J., & Madden, C. J. (2015). Application of inverse path
    distance weighting for high-density spatial mapping of coastal water
    quality patterns.  *International Journal of Geographical Information
    Science*, 29(7), 1240–1250.  https://doi.org/10.1080/13658816.2015.1018833
"""

import numpy as np
import matplotlib
import matplotlib.path

# Import the Dijkstra distance helper that lives next to this file.
from . import dijkstra_distance as _dijkstra


class Gridded:
    """Class for handling the IPDW interpolation workflow."""

    def __init__(
        self,
        cellsize=None,
        boundary=None,
        holes=None,
        raster=None,
        extent=None,
    ):
        """Create a *Gridded* object from domain-geometry information.

        Provide **either** (*cellsize*, *boundary* [, *holes*]) **or**
        (*raster*, *extent*).  One of these combinations is required; if
        both are given the first takes precedence.

        Parameters
        ----------
        cellsize : float, optional
            Cell size of the target raster (same length units as *boundary*).
        boundary : list or array, optional
            ``[[x1,y1], [x2,y2], …]`` coordinates of the domain boundary.
        holes : list of lists/arrays, optional
            Internal holes (islands, obstacles), each in the same format as
            *boundary*.
        raster : array, optional
            Pre-built binary basemap (1 = fill, 0 = ignore).
        extent : list or array, optional
            ``[xmin, xmax, ymin, ymax]`` footprint of the raster.
        """
        if cellsize is not None and boundary is not None:
            self._build_raster(cellsize, boundary, holes)
        elif raster is not None and extent is not None:
            self._from_raster(raster, extent)
        else:
            raise ValueError(
                "Incorrect inputs.  Requires combination of either "
                "(cellsize AND boundary) or (raster AND extent)."
            )

    # -----------------------------------------------------------------
    # Grid construction
    # -----------------------------------------------------------------
    def _build_raster(self, cellsize, boundary, holes):
        self.cellsize = float(cellsize)
        if isinstance(boundary, list):
            boundary = np.array(boundary)
        self.boundary = boundary

        self.bbox = [
            boundary[:, 0].min(),
            boundary[:, 0].max(),
            boundary[:, 1].min(),
            boundary[:, 1].max(),
        ]
        if holes is not None:
            if isinstance(holes[0], list):
                holes = [np.array(h) for h in holes]
        self.holes = holes

        nx = int(np.ceil((self.bbox[1] - self.bbox[0]) / self.cellsize) + 1)
        xvect = np.linspace(
            self.bbox[0], self.bbox[0] + self.cellsize * (nx - 1), nx
        )
        ny = int(np.ceil((self.bbox[3] - self.bbox[2]) / self.cellsize) + 1)
        yvect = np.linspace(
            self.bbox[2], self.bbox[2] + self.cellsize * (ny - 1), ny
        )
        gridX, gridY = np.meshgrid(xvect, yvect)
        gridXY = np.column_stack([gridX.ravel(), gridY.ravel()])

        path = matplotlib.path.Path(self.boundary)
        self.raster = path.contains_points(gridXY).astype(int)

        if self.holes is not None:
            for hole in self.holes:
                hp = matplotlib.path.Path(hole)
                self.raster[hp.contains_points(gridXY)] = 0

        self.raster = self.raster.reshape(len(yvect), len(xvect))
        self.raster = np.flipud(self.raster)

        self.extent = [
            xvect[0]  - 0.5 * self.cellsize,
            xvect[-1] + 0.5 * self.cellsize,
            yvect[0]  - 0.5 * self.cellsize,
            yvect[-1] + 0.5 * self.cellsize,
        ]

    def _from_raster(self, raster, extent):
        self.raster = raster.astype(int)
        self.extent = extent
        cellsize_y = (extent[3] - extent[2]) / raster.shape[0]
        cellsize_x = (extent[1] - extent[0]) / raster.shape[1]
        if abs(cellsize_y - cellsize_x) > 1e-2:
            raise ValueError(
                "Raster cell size must be equal in x and y.  "
                f"Current sizes {cellsize_x} and {cellsize_y} differ."
            )
        self.cellsize = (cellsize_x + cellsize_y) / 2
        self.bbox = [
            extent[0] + 0.5 * self.cellsize,
            extent[1] - 0.5 * self.cellsize,
            extent[2] + 0.5 * self.cellsize,
            extent[3] - 0.5 * self.cellsize,
        ]

    # -----------------------------------------------------------------
    # Interpolation
    # -----------------------------------------------------------------
    def interpolate(
        self,
        input_locations,
        input_values,
        n_nearest=3,
        power=1,
        offsets=None,
        buffer=0,
        regularization=1e-8,
        allow_outside=False,
    ):
        """Inverse-path-distance-weighted interpolation.
        Parameters
        ----------
        input_locations : array-like, shape (N, 2)
            ``[[x1,y1], …]`` coordinates of observation points.
        input_values : array-like, shape (N,)
            Observed values at each location.
        n_nearest : int
            Number of nearest observations used per cell.
        power : float
            Distance exponent (higher → sharper decay).
        offsets, buffer, regularization, allow_outside
            See original ``ipdw`` documentation.

        Returns
        -------
        output : ndarray
            2-D raster of interpolated values (NaN outside domain).
        """
        self.n_nearest = int(n_nearest)
        self.power = float(power)
        self.regularization = regularization

        if isinstance(input_locations, list):
            input_locations = np.array(input_locations)
        if isinstance(input_values, list):
            input_values = np.array(input_values)
        if offsets is None:
            offsets = np.zeros_like(input_values)
        elif isinstance(offsets, list):
            offsets = np.array(offsets)

        nrows, ncols = self.raster.shape
        n_pts = len(input_values)

        # Distance cube: (rows, cols, n_points)
        self.dist_from_each = np.full(
            (nrows, ncols, n_pts), np.nan, dtype=np.float64
        )

        for n in range(n_pts):
            x, y = input_locations[n, 0], input_locations[n, 1]

            # Map real (x, y) → raster indices (iy, ix)
            iy = int(nrows - round((y - self.bbox[2]) / self.cellsize))
            ix = int(round((x - self.bbox[0]) / self.cellsize))

            # Build the phi / mask arrays the same way the original did,
            # but feed them into Dijkstra instead of skfmm.
            phi = -1 * self.raster.copy().astype(float)
            mask = self.raster == 0

            if buffer > 0:
                r_lo = max(iy - buffer, 0)
                r_hi = min(iy + buffer, nrows)
                c_lo = max(ix - buffer, 0)
                c_hi = min(ix + buffer, ncols)
                phi[r_lo:r_hi, c_lo:c_hi] = 1
            else:
                if 0 <= iy < nrows and 0 <= ix < ncols:
                    phi[iy, ix] = 1

            phi_masked = np.ma.MaskedArray(phi, mask)

            try:
                dist = _dijkstra.dijkstra_distance(
                    phi_masked, cellsize=self.cellsize
                )
                dist = dist + offsets[n]
            except Exception:
                if not allow_outside:
                    raise ValueError(
                        "One or more locations are not within the "
                        "interpolation domain.  Check locations, try "
                        "increasing the buffer, or set allow_outside=True."
                    )
                else:
                    print(
                        f"Warning: Input location {input_locations[n, :]} "
                        "not found within interpolation domain.  Skipping."
                    )
                    continue

            dist[mask] = np.nan
            self.dist_from_each[:, :, n] = dist

        # Indices of the N nearest observations per cell
        self.arg_n_min = np.argsort(self.dist_from_each)[
            :, :, : self.n_nearest
        ]

        # IDW: Σ(vᵢ / dᵢᵖ) / Σ(1 / dᵢᵖ)
        numerator = np.zeros_like(self.raster, dtype=float)
        denominator = np.zeros_like(self.raster, dtype=float)

        for i in range(self.n_nearest):
            vi = np.array(
                [input_values[idx] for idx in self.arg_n_min[:, :, i].ravel()]
            ).reshape(self.raster.shape)
            di = np.take_along_axis(
                self.dist_from_each, self.arg_n_min, axis=-1
            )[:, :, i]

            if self.power == 1:
                numerator += vi / (di + regularization)
                denominator += 1.0 / (di + regularization)
            else:
                numerator += vi / (di ** self.power + regularization)
                denominator += 1.0 / (di ** self.power + regularization)

        self.output = numerator / denominator
        self.output[self.raster == 0] = np.nan
        return self.output

    # -----------------------------------------------------------------
    def reinterpolate(self, input_values):
        """Re-run IDW with *new values* but the same distance field."""
        if isinstance(input_values, list):
            input_values = np.array(input_values)

        numerator = np.zeros_like(self.raster, dtype=float)
        denominator = np.zeros_like(self.raster, dtype=float)

        for i in range(self.n_nearest):
            vi = np.array(
                [input_values[idx] for idx in self.arg_n_min[:, :, i].ravel()]
            ).reshape(self.raster.shape)
            di = np.take_along_axis(
                self.dist_from_each, self.arg_n_min, axis=-1
            )[:, :, i]

            if self.power == 1:
                numerator += vi / (di + self.regularization)
                denominator += 1.0 / (di + self.regularization)
            else:
                numerator += vi / (di ** self.power + self.regularization)
                denominator += 1.0 / (di ** self.power + self.regularization)

        self.output = numerator / denominator
        self.output[self.raster == 0] = np.nan
        return self.output
