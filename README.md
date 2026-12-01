
<img width="1920" height="1080" alt="Inverse-Path Distance Weighting" src="https://github.com/user-attachments/assets/d0c15704-e614-46fb-8cb4-4be422545336" />

# qgis-ipdw-interpolation
A QGIS plugin for spatial interpolation using Inverse Path Distance Weighting. This plugin is implementation of ipdw python package developed by Kyle Wright (https://github.com/wrightky/ipdw)  based on Stachelek &amp; Madden (2015). It aims to make barrier-aware spatial interpolation more accessible to users without programming experience.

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

# Initial Run
The plugin no longer performs automatic installation of the `ipdw` Python package. Users must install `ipdw` manually (e.g., via `pip install ipdw` in the QGIS Python console or in the Python environment that QGIS uses) before using the plugin. Once installed, the plugin will use the package without attempting to download it.
> In case the initial run error, happened in QGIS below 3.44, you could install manually the ipdw python package via QGIS Menu bar, choose "plugin", open "python console", and type "!pip install ipdw" in python console
<img width="880" height="251" alt="image" src="https://github.com/user-attachments/assets/306f42d1-ec37-4bea-9c85-b60b965c9b52" />
<img width="1557" height="261" alt="image" src="https://github.com/user-attachments/assets/f6c1183a-f113-4628-8af0-130339a3d8fb" />


# QGIS Compatibility
Tested on QGIS Long Term Release 3.44


