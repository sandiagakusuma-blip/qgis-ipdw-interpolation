# -*- coding: utf-8 -*-
"""Dijkstra-based grid distance calculation.
Replaces skfmm.distance() with Dijkstra algorithm 
"""

import heapq
import numpy as np

# 8-connected neighbourhood: (row_offset, col_offset, relative_distance)
_NEIGHBORS = [
    (-1,  0, 1.0),
    ( 1,  0, 1.0),
    ( 0, -1, 1.0),
    ( 0,  1, 1.0),
    (-1, -1, 1.4142135623730951),
    (-1,  1, 1.4142135623730951),
    ( 1, -1, 1.4142135623730951),
    ( 1,  1, 1.4142135623730951),
]


def dijkstra_distance(phi, cellsize=1.0):
    """Compute geodesic grid distances from seed cells using Dijkstra.

    This function replicates the behaviour of::

        numpy.abs(skfmm.distance(phi)) * cellsize

    for the specific use-case in the IPDW interpolation workflow.

    Parameters
    ----------
    phi : numpy.ma.MaskedArray
        2-D masked array where:
        * **positive values (≥ 1)** mark *seed* cells (distance = 0),
        * **negative values (< 0)** mark cells whose distance must be
          computed,
        * **masked cells** are impassable barriers.
    cellsize : float, optional
        Physical size of one grid cell (default 1.0).  The returned
        distances are multiplied by this value.

    Returns
    -------
    dist : numpy.ndarray
        2-D array (same shape as *phi*) containing the shortest-path
        distance from each cell to the nearest seed.  Masked /
        barrier cells receive ``numpy.nan``.
    """
    rows, cols = phi.shape
    dist = np.full((rows, cols), np.inf, dtype=np.float64)

    # Determine which cells are passable (not masked)
    if isinstance(phi, np.ma.MaskedArray):
        passable = ~phi.mask
        data = phi.data
    else:
        passable = np.ones((rows, cols), dtype=bool)
        data = np.asarray(phi)

    # Priority queue: (distance, row, col)
    heap = []

    # Seed cells – phi >= 1 means "source"
    seed_mask = (data >= 1) & passable
    seed_rows, seed_cols = np.where(seed_mask)
    for r, c in zip(seed_rows, seed_cols):
        dist[r, c] = 0.0
        heapq.heappush(heap, (0.0, int(r), int(c)))

    # Standard Dijkstra
    while heap:
        d, r, c = heapq.heappop(heap)
        if d > dist[r, c]:
            continue
        for dr, dc, w in _NEIGHBORS:
            nr, nc = r + dr, c + dc
            if 0 <= nr < rows and 0 <= nc < cols and passable[nr, nc]:
                nd = d + w
                if nd < dist[nr, nc]:
                    dist[nr, nc] = nd
                    heapq.heappush(heap, (nd, nr, nc))

    # Scale to physical units and mark impassable cells as NaN
    dist *= cellsize
    dist[~passable] = np.nan
    # Cells that were never reached also get NaN
    dist[np.isinf(dist)] = np.nan

    return dist
