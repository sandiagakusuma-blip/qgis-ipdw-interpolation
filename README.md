
<img width="1920" height="1080" alt="Inverse-Path Distance Weighting" src="https://github.com/user-attachments/assets/d0c15704-e614-46fb-8cb4-4be422545336" />

# qgis-ipdw-interpolation
A QGIS plugin for spatial interpolation using Inverse Path Distance Weighting. This plugin is ipdw python package developed by Kyle Wright (https://github.com/wrightky/ipdw)  based on Stachelek &amp; Madden (2015). 

This plugin was developed to address a limitation of QGIS built-in interpolation methods, which do not inherently account for geographical barriers or obstacles during spatial interpolation. It is particularly useful for applications such as water quality monitoring around small islands, where sampling locations may be distributed across different sides of an island, that can produce unrealistic results by allowing observations from opposite sides of an island to influence each other (_bleeding_). This plugin aims to minimize the issue and produce more spatially representative interpolation results. This plugin is not limited to oceanographic data visualization.

Reference on the methods can be found in:
Stachelek, J., & Madden, C. J. (2015). Application of inverse path distance weighting for high-density spatial mapping of coastal water quality patterns. International Journal of Geographical Information Science, 29(7), 1240–1250. https://doi.org/10.1080/13658816.2015.1018833

# Installation
1. Download the ZIP file from the GitHub repository and save it to your local directory.
2. Open QGIS and navigate to Plugins in the menu bar, then select Manage and Install Plugins.
3. In the Plugin Manager window, select Install from ZIP.
4. Browse to the directory where the downloaded ZIP file is stored, select the file, and click Install Plugin to complete the installation.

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
> During the initial run, the plugin will automatically download and install the required `ipdw` Python package into the QGIS Python environment. This process may take several minutes, depending on your internet connection
