# Sample photo sources

| File | Place | Size | Pixel | CRS | Source file |
|---|---|---|---|---|---|
| campus_photo.jpg | Berkeley, California, USA | 1024 x 1024 | 0.6 m | none (plain JPG) | naip/campus.tif |
| campus_test.tif | Same photo as campus_photo.jpg, with its location | 1024 x 1024 | 0.6 m | EPSG:26910 | naip/campus.tif |
| warehouse_photo.jpg | Doral, near Miami, Florida, USA (2022) | 1200 x 900 | 1 m | none (plain JPG) | naip/buildings.tif |
| warehouse_test.tif | Same photo as warehouse_photo.jpg, with its location | 1200 x 900 | 1 m | EPSG:32617 | naip/buildings.tif |
| city_new.tif | Doral, near Miami, Florida, USA (2022) | 1161 x 799 | 1 m | EPSG:32617 | naip/buildings.tif |
| green_new.tif | Berkeley, California, USA | 1656 x 855 | 0.6 m | EPSG:26910 | naip/campus.tif |

- Downloaded from https://github.com/opengeos/data (repository licence: MIT, Copyright (c) 2020 Qiusheng Wu)
- Original imagery: USDA National Agriculture Imagery Program (NAIP), as shown by the source folder name
- Changes: all photos were cropped. The Doral photos were also converted from EPSG:3857 to EPSG:32617 so that areas are correct. The JPG files were saved from the TIF files.
- campus_photo_points.csv: six points calculated from the known location of campus_test.tif. They were not picked by hand.
- Delete the rows of photos that are not in this folder.
