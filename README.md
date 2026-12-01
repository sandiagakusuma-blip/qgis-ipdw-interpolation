
<img width="1920" height="1080" alt="Inverse-Path Distance Weighting" src="https://github.com/user-attachments/assets/d0c15704-e614-46fb-8cb4-4be422545336" />

# qgis-ipdw-interpolation
A QGIS plugin for spatial interpolation using Inverse Path Distance Weighting. This plugin is an implementation of the IPDW Python package developed by Kyle Wright (https://github.com/wrightky/ipdw), based on the methodology described by Stachelek and Madden (2015), with several modifications. Unlike the original package, which uses the Fast Marching Method (FMM), this version employs an 8-connected Dijkstra shortest-path algorithm to calculate barrier-aware path distances.To eliminate the need for external compiled C-extension dependencies that are not bundled with standard QGIS Python environments, ensuring the plugin remains lightweight and self-contained. However, the Dijkstra algorithm may require more processing time and computational resources than the FMM, particularly when processing large datasets. This plugin aims to make barrier-aware spatial interpolation more accessible to users without programming experience. Distributed under the MIT License. 

This plugin was developed to address a limitation of QGIS built-in interpolation methods, which do not inherently account for geographical barriers or obstacles during spatial interpolation. It is particularly useful for applications such as water quality monitoring around small islands, where sampling locations may be distributed across different sides of an island, that can produce unrealistic results by allowing observations from opposite sides of an island to influence each other (_bleeding_). This plugin aims to minimize the issue and produce more spatially representative interpolation results. This plugin is not limited to oceanographic data visualization.

Reference on the methods can be found in:
Stachelek, J., & Madden, C. J. (2015). Application of inverse path distance weighting for high-density spatial mapping of coastal water quality patterns. International Journal of Geographical Information Science, 29(7), 1240–1250. https://doi.org/10.1080/13658816.2015.1018833

# Input Data
> All input datasets must use the same projected coordinate reference system (CRS). Geographic coordinate systems (latitude/longitude) are not supported.
1. **Input Point Layer**: A vector point layer (Shapefile or other supported format) containing the sampling locations and the attribute field to be interpolated.
2. **Study Area Boundary:** A polygon layer defining the interpolation extent. The boundary must larger and fully encompass all input sampling points.
3.  **Obstacle Layer**: A polygon vector layer representing geographical barriers or obstacles that constrain the interpolation process, such as islands or other physical features.
> The boundary study area polygon must larger and fully encompass all input sampling points.

# Interpolation Parameter
1. **Cell Size (m)**: Defines the spatial resolution of the output interpolation raster, expressed in map units (meters).
2. **Nearest Points (n_nearest)**: Defines the maximum number of nearest survey points used to calculate the interpolated value at each output cell.
3. **Power (p)** : Controls how strongly the influence of each survey point decreases with increasing path distance.

# QGIS Compatibility
Tested and works fine on QGIS Long Term Release 3.44

# Comparison with built-in QGIS IDW interpolation algorithm
Based on the CTD water quality monitoring data collected around Tidung Island, Jakarta, Indonesia, we compared sea surface temperature (SST) interpolation results generated using the built-in IDW interpolation tool in QGIS and the IPDW plugin. Both interpolation methods were performed using a 10-meter grid cell size and a power parameter of 4.

The results indicate that the IPDW interpolation better represents the spatial influence of the island as a physical barrier. Specifically, observation points located on one side of the island do not influence the interpolated values on the opposite side. This produces a more spatially realistic representation of sea surface temperature distribution by accounting for the presence of land barriers, unlike conventional IDW interpolation, which does not inherently consider geographical barriers during distance calculations.
<img width="3507" height="2480" alt="Layout 1" src="https://github.com/user-attachments/assets/50abe0a0-3e1a-40d7-a08f-ea4b2fe5cfac" />

