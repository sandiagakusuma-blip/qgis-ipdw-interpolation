
<img width="1920" height="1080" alt="Inverse-Path Distance Weighting" src="https://github.com/user-attachments/assets/d0c15704-e614-46fb-8cb4-4be422545336" />

# qgis-ipdw-interpolation
A QGIS plugin for spatial interpolation using Inverse Path Distance Weighting. This plugin is based on ipdw python package developed by Kyle Wright (https://github.com/wrightky/ipdw) developed based on Stachelek &amp; Madden (2015). 

This plugin was developed to address a limitation of QGIS built-in interpolation methods, which do not inherently account for geographical barriers or obstacles during spatial interpolation. It is particularly useful for applications such as water quality monitoring around small islands, where sampling locations may be distributed across different sides of an island. Conventional distance-based interpolation can produce unrealistic results by allowing observations from opposite sides of an island to influence each other (_bleeding_). This plugin aims to minimize the issue and produce more spatially representative interpolation results, particularly in coastal and marine environments. However, its application is not limited to oceanographic data, it can also be used in other fields where geographical barriers influence spatial distances and connectivity.
Reference on the methods can be found in:
Stachelek, J., & Madden, C. J. (2015). Application of inverse path distance weighting for high-density spatial mapping of coastal water quality patterns. International Journal of Geographical Information Science, 29(7), 1240–1250. https://doi.org/10.1080/13658816.2015.1018833


