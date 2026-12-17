# CSCI502 Project 2

Adds NASA Earthdata access (`earthaccess`) on top of the shared `gds-base:latest`
base image.

Lives in Ubuntu at `~/Courses/CSCI502/Project2`; large data in `~/Data/Project2`.

```
docker build -t gds-base:latest ./gds-base
```

`open-dev Project2` builds the image.

## Why `gds-base` and not `gds-qgis`

This base is `darribas/gds` **without** QGIS — it was removed deliberately
(commit `311b0bb`), since Project 2 works through rasterio/geopandas and never
calls PyQGIS. The old coursework image `gds-qgis` (QGIS and the `qgis-py3` Jupyter kernel, for
the exercises in `docs/HOW_TO_RUN_QGIS_DOCKER.md`) was retired on 2026-11-11.

Both used to build to the tag `gds-qgis:latest`, so whichever was built last
won, and `import qgis` would fail in the exercises for no visible reason.
Different names now, no collision.
