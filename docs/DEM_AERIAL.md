# The DEM over an aerial photo, and in Google Earth

Two products of the 7-day DEM, made by the station cron after the DEM page, the plain map and the GeoTIFF
(`waterline_timex_cron.sh`, step 6b, function `dem_aerial`; the script is `dem_aerial.py`):

| file (in `/mnt/I2Rgus_Data/waterline`) | what it is | needs |
|---|---|---|
| `dem_intertidal_7day_dem_aerial.png` | the page for the daily email: the DEM and the waterlines over an aerial photo | the photo in `basemap/` (fetched once, below) |
| `dem_intertidal_7day_dem.kmz` | the same DEM for Google Earth, over Google's own imagery | nothing more |

Both are made in a scratch folder beside the DEM and moved into place, so an email never attaches a
half-written file. A file not made this run is removed, with a `WARNING` in `logs/timex_cron.log`, so the
email says it is missing instead of sending an older one. That includes the runs where the 7-day DEM itself
is not rebuilt (no waterline points in the window, its build failed, georectification failed, no
calibration, `DEM_ENABLE=0`): `dem_aerial_drop` removes the older page and KMZ (a `WARNING` names them, only
when there was something to remove), so they are never sent with an older DEM as today's. (The 7-day map
and GeoTIFF still behave as before: they stay from the last run that built them.)

A failure of the page or the KMZ is logged as a `WARNING`, never an `ERROR` (`station_status.py` reads an
`ERROR` line as ALERT, which an optional picture should not cause), and the KMZ is still written when only
the page failed.

Each evening (normally the 20:55 run) both are also kept, dated, with the day's other DEM products in
`archive/dem_daily/<date>/` and on S3 (`.../waterline/daily/<YYYY>/<date>/`, never overwritten):
docs/DEM_ARCHIVE.md.

## What the page shows

About 1600 px wide, two maps side by side at the same scale, **north up** in the DEM's frame
(NAD83(2011) / UTM 19N, EPSG:6348; UTM grid north, true north is 0.6° to the right at Marconi), both over the
aerial photo:

- **left**: the DEM's 2 m cells, see-through, in the DEM page's single-hue elevation ramp (light = high, dark
  = low; the same colour-scale rule as `dem_figure.py`), with contours every 0.5 m traced the way the DEM page
  traces them;
- **right**: the waterlines the DEM is built from, for the same days (the rows of `contour_points_ground.csv`
  in the DEM's window, with its wave limit and without the camera-days its day test left out), coloured by
  camera (c1 blue, c2 orange), as the cameras saw them;
- the cameras (triangle; from the live EO files the cron uses, `CAL_EO_C1` / `CAL_EO_C2`, named explicitly)
  with a short line where each looks, a scale bar, a north arrow, the colour bar;
- a caption: the photo's source and year ("the beach has changed since"), its credit, the DEM's dates.

**The photo is old.** The beach in it is the beach of the day it was flown (the caption and the photo's
`.json` give the year, and the date when the service states it). Read the DEM and the lines against the land
(the bluff, the dune, paths and buildings), not against the photo's shoreline.

**How well things line up.** The DEM and the lines are in the frame of the calibration's ground control
(the surveys' frame). The photo is placed as its publisher places it; MassGIS's tiles are resampled from
Web Mercator onto the UTM grid through latitude/longitude taken in NAD83(2011) (`geo_utm.py`), which treats
NAD83(2011) as WGS 84: about 1-1.5 m apart on Cape Cod (NAD83(2011) to ITRF2020 at Marconi in late 2026:
about 1.3 m, 0.5 m east-west and 1.2 m north-south). Whether MassGIS built its Web Mercator cache with the same null shift is not
known here. Expect the photo and the DEM to agree to a metre or two, not to the 2 m cell; the page's caption
says so ("the lines may sit a metre or so off the photo").

## The photo: where it comes from, and the one-time fetch

Run once on the NUC (and again only to replace it, with `--refresh`):

```
cd /mnt/I2Rgus_Data/waterline
python3 fetch_aerial.py --dry-run     # the area and the services; nothing fetched
python3 fetch_aerial.py               # fetches the photo into basemap/ (~1-5 MB)
```

`fetch_aerial.py` tries, in order, and keeps the first that answers and covers the area:

1. **MassGIS statewide orthophotos**, 15 cm, leaf-off, newest first: the 2023, 2021 and 2019 (USGS colour
   ortho) tile services of MassGIS on ArcGIS Online,
   `https://tiles.arcgis.com/tiles/hGdibHYSPO59RG1h/arcgis/rest/services/<orthos2023 | orthos2021 | USGS_Orthos_2019>/MapServer`
   (Web Mercator tiles, mosaicked and resampled to 0.2 m pixels on the DEM's UTM grid; tile level 19, about
   0.22 m at 42° N; at most 600 tiles, about 1.9 km², and a larger area takes a coarser level and larger
   pixels instead of failing).
   **Licence**: MassGIS data are public and free to use, with no restrictions on use; MassGIS asks for credit:
   *MassGIS (Bureau of Geographic Information), Commonwealth of Massachusetts, Executive Office of Technology
   Services and Security*. The page prints it.
2. **USDA NAIP**, about 0.6 m, summer, every US state:
   `https://imagery.nationalmap.gov/arcgis/rest/services/USGSNAIPImagery/ImageServer` (exportImage, straight
   in the DEM's frame; the year from the service's catalogue). **Licence**: public domain, a work of the U.S.
   Government (USDA FPAC Business Center, NAIP).

Google Earth's imagery is not fetched: Google offers no export service and its terms do not allow it. Its
imagery is what the KMZ is opened over (below).

The service names were not reachable from the machine this was written on: the first run on the NUC is the
first real request. If MassGIS has renamed a service, the script says `not used: HTTP 404` for it and goes on
to the next (in the end NAIP); the `.json` written beside the photo records which service, year and request
were used, with the service's own copyright text as served. A newer MassGIS year is one line in `SOURCES` at
the top of `fetch_aerial.py`.

A tile that times out or meets a server error (HTTP 408, 429, 5xx, a dropped connection) is asked for
again, 3 times in all with a pause; one that still fails is counted as missing (`tiles_failed` in the `.json`,
and a NOTE). Only when so many fail that less than 70% of the area is covered (or the first 5 tiles all
fail) is that year given up, with "try again later", and the next source tried. When a fetch, a `--refresh`
included, ends with another source than the photo already in `basemap/` (say NAIP after a MassGIS one), the
earlier photo is moved to `basemap/old/` (nothing is deleted), so the photo just fetched is the one used.

What is sent: the area's coordinates only (a bounding box, or the numbers of the tiles that cover it) and a
generic User-Agent (`coastal-camera-basemap/1.0`); nothing about the station or its people.

The area: the cells with data of `dem_intertidal` and `dem_intertidal_7day` and the two cameras, plus 80 m
(`--margin`); or `--bbox xmin,ymin,xmax,ymax`. Files written in `basemap/` (not tracked by git):
`aerial_<source>.jpg`, its world file `.jgw`, `.jpg.aux.xml` (the EPSG code, for QGIS/GDAL) and `.json`
(source, year, flown date when the service says it, service URL, request, licence and credit, bounding box,
frame, pixel size, `fetched_utc`). A photo that does not cover a later, larger DEM is kept (a NOTE says so);
the page draws what it covers and greys the rest. Only cameras within 1 km of the DEM's centre widen the area
(an EO file of another site is left out); EO lines may carry a `# comment`, as georectify.py reads them.

**Without the photo** (not fetched yet, no network): the cron logs
`WARNING: aerial page NOT drawn: no usable aerial photo in .../basemap (see the NOTE above; to fetch one: cd
... && python3 fetch_aerial.py, with --refresh if one is there)` on every run, which holds the station status
at WARN until it is fetched (the WARNING is deliberate: the page is asked for in the email); the NOTE just
above it in the log says why (none there, in another frame, not overlapping the DEM, unreadable). The DEM
page, the map, the GeoTIFF and the KMZ are made as before. `fetch_aerial.py` itself exits 2 with the reason
for each service. If the NUC cannot reach either service, fetch the photo on another computer
(`python3 fetch_aerial.py --bbox ... --dir somewhere`) and copy the four `aerial_*` files into `basemap/`.

**Needs on the NUC**: Python 3.8, numpy, matplotlib and Pillow (which matplotlib brings), pandas (already used
by the DEM). Not needed: pyproj, rasterio, GDAL, scipy (`geo_utm.py` uses pyproj when it is installed,
otherwise the transverse Mercator series, which agrees with it to well under a millimetre).

## The KMZ in Google Earth

`dem_intertidal_7day_dem.kmz` (well under 1 MB):

- **Google Earth Pro** (desktop): double-click the file, or File > Open. It flies to the beach.
- **Google Earth on the web**: Projects (left bar) > New project > Import KML file from computer.
- **Phone**: open the attachment with the Google Earth app.

Inside: the DEM as a see-through picture laid on the ground (placed by its four UTM corners in
latitude/longitude, `gx:LatLonQuad`, so the 0.6° between the UTM grid and the meridians is kept; the overlay's
transparency slider is in its Properties), the 0.5 m contours, the waterlines (a folder, **off at first**:
tick it), the cameras, a colour-bar legend on the screen and the dates in the description. Google's imagery
under it is of its own date, and placed to a few metres.

## The daily email

The email that carries the 7-day DEM today is the GPS daily email, sent by `station_health_mail.sh` in the
GPS_code repository (not this one; it attaches `dem_intertidal_7day_dem.tif`, the cron's comment at
`dem_geotiff`). This repository does not change it. To attach the page, add the file to that script's list of
attachments, next to the DEM's own, the same way it attaches the GeoTIFF:

```
/mnt/I2Rgus_Data/waterline/dem_intertidal_7day_dem_aerial.png
```

(and, if wanted, `/mnt/I2Rgus_Data/waterline/dem_intertidal_7day_dem.kmz`). When the file is missing (no photo
yet, or the step failed) the mailer should say so, as it does for the GeoTIFF; the cron removes a stale page
for that reason.

## Running it by hand

```
python3 dem_aerial.py dem_intertidal_7day --contours contour_points_ground.csv
python3 dem_aerial.py dem_intertidal --contours contour_points_ground.csv --max-lines 400   # whole archive
python3 dem_aerial.py <stem> --photo other_photo.tif      # a GeoTIFF or a JPEG/PNG with a world file, same frame
python3 dem_aerial.py <stem> --photo p.jpg --photo-epsg 6348   # a photo that does not say its frame
python3 dem_aerial.py <stem> --no-page                     # the KMZ only
```

A photo given with `--photo` must say its frame and be in the DEM's (EPSG:6348): a GeoTIFF by its projection
key (one in latitude/longitude is refused; a PixelIsPoint one is placed half a pixel over, as it should be),
a JPEG/PNG with a world file by a GDAL `.aux.xml` beside it (MassGIS's own downloads are in State Plane,
EPSG:26986, and are refused), else `--photo-epsg`. A photo that does not overlap the DEM is not used.

Exit status: 0 page and KMZ written; 5 no usable photo (KMZ written, no page); 1 failure (nothing written,
or the page or the KMZ failed: a WARNING, the other one still written).

Tests: `python3 test_dem_aerial.py` (no network: synthetic grids, photo and tiles; the georegistration to
1 px, the KMZ corners to 0.5 m, the no-photo path and the photo's frame, the fetch with the network stood in
for (tile level, retries, fallback), the cron's functions). It never reads the repository's own `basemap/`,
so it passes on the NUC after the one-time fetch too.
