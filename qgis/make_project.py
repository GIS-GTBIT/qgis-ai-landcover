"""Build a ready-to-open QGIS project (.qgz) with the photo, the classified raster and the polygons.

Run with QGIS's own Python (ask.py does this for you):
    python-qgis-ltr.bat make_project.py OUT.qgz IMAGE CLASSIFIED.tif LANDCOVER.gpkg
"""
import os
import sys

from qgis.core import QgsApplication, QgsProject, QgsRasterLayer, QgsVectorLayer

out_qgz, image, tif, gpkg = sys.argv[1:5]
app = QgsApplication([], False)
app.initQgis()
project = QgsProject.instance()
base = os.path.basename(tif).replace("_classified.tif", "")

photo = QgsRasterLayer(image, f"{base} photo")
classified = QgsRasterLayer(tif, f"{base} classified")
polygons = QgsVectorLayer(gpkg + "|layername=landcover", f"{base} land cover polygons", "ogr")
for layer, qml in ((classified, tif[:-4] + ".qml"), (polygons, gpkg[:-5] + ".qml")):
    if os.path.exists(qml):
        layer.loadNamedStyle(qml)

bad = [l.name() for l in (photo, classified, polygons) if not l.isValid()]
if bad:
    print("Invalid layers:", bad)
    sys.exit(1)

# added bottom -> top: photo, classified raster (hidden), polygons on top
for layer in (photo, classified, polygons):
    project.addMapLayer(layer)
project.layerTreeRoot().findLayer(classified.id()).setItemVisibilityChecked(False)
if photo.crs().isValid():
    project.setCrs(photo.crs())
ok = project.write(out_qgz)
print("saved" if ok else "save failed", out_qgz)
app.exitQgis()
sys.exit(0 if ok else 1)
