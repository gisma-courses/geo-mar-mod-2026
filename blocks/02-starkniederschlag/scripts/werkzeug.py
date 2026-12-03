#!/usr/bin/python3
"""Explicit teaching steps: acquire, prepare, run, accept and package a case.

No AI service, worker, scheduler or geographic decision engine is used.
Source-workflow reference: burgwaldhydro-rebuild, elevation.R/extend_terrain.R,
land_use.R, run_pilot.py/run_grass.sh, working tree reviewed 2026-12-02.
The small adapter below is independent of that project's station/job registry.
"""

import argparse
import csv
from datetime import datetime, timedelta, timezone
import hashlib
import json
import math
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import urllib.parse
import xml.etree.ElementTree as ET
import zipfile

import numpy as np
from osgeo import gdal, ogr, osr

gdal.UseExceptions()
ogr.UseExceptions()
HERE = Path(__file__).resolve().parent
BLOCK = HERE.parent
REPO = BLOCK.parent.parent
HAS_COURSE_PAGES = HERE.name == 'scripts' and (BLOCK / 'pages/starkregen-auswertung.qmd').is_file()
COURSE_PAGES = BLOCK / 'pages' if HAS_COURSE_PAGES else HERE
FIGURES = BLOCK / 'images/starkregen' if HAS_COURSE_PAGES else HERE / 'abbildungen'
DATA_ROOT = REPO / 'data-local' if BLOCK == REPO / 'blocks/02-starkniederschlag' else BLOCK / 'data-local'
DEFAULT_DATA = HERE if (HERE / 'case.json').exists() else DATA_ROOT / 'marburg'
WFS = "https://www.gds.hessen.de/wfs2/aaa-suite/cgi-bin/alkis/vereinf/wfs"
WCS = "https://inspire-hessen.de/raster/dgm1/ows"
NODATA = -9999


def now():
    return datetime.now(timezone.utc).isoformat()


def write_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False, allow_nan=False) + "\n")


def read_json(path):
    return json.loads(path.read_text())


def digest(path):
    h = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def shell(args, **kwargs):
    print("$ " + " ".join(map(str, args)), flush=True)
    return subprocess.run(list(map(str, args)), check=True, **kwargs)


def crs():
    value = osr.SpatialReference()
    value.ImportFromEPSG(25832)
    value.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
    return value


def centre(config):
    source = osr.SpatialReference()
    source.ImportFromEPSG(4326)
    source.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
    return osr.CoordinateTransformation(source, crs()).TransformPoint(*config["centre_lonlat"])[:2]


def bounds(config, key):
    x, y = centre(config)
    size = config[key]
    west = math.floor((x - size / 2) / 5) * 5
    south = math.floor((y - size / 2) / 5) * 5
    return [west, south, west + size, south + size]


def fetch(data, relative, url, *, licence="HVBG open data; retain provider attribution and product metadata",
          metadata="https://hvbg.hessen.de/geoinformation/open-data"):
    path = data / relative
    provenance = path.with_suffix(path.suffix + ".source.json")
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists() and provenance.exists():
        previous = read_json(provenance)
        if previous["url"] != url or previous["sha256"] != digest(path):
            raise ValueError(f"Changed source or cached file: {path}. Use a new data directory.")
        return path
    temporary = path.with_suffix(path.suffix + ".partial")
    try:
        shell(["curl", "-fL", "--retry", "1", "--retry-delay", "2", "--connect-timeout", "15",
               "--max-time", "240", "-sS", url, "-o", temporary])
        if temporary.stat().st_size == 0:
            raise ValueError(f"Empty provider response: {url}")
        temporary.replace(path)
        write_json(provenance, {"url": url, "retrieved_utc": now(), "sha256": digest(path),
                   "licence": licence, "metadata": metadata})
    except Exception:
        temporary.unlink(missing_ok=True)
        raise
    return path


def wfs_url(kind, **extra):
    params = {"SERVICE": "WFS", "VERSION": "2.0.0", "REQUEST": "GetFeature",
              "TYPENAMES": "ave:" + kind, "SRSNAME": "urn:ogc:def:crs:EPSG::25832"}
    params.update(extra)
    return WFS + "?" + urllib.parse.urlencode(params)


def feature_pages(data, kind, rectangle):
    bbox = ",".join(map(str, rectangle)) + ",urn:ogc:def:crs:EPSG::25832"
    hits = fetch(data, f"raw/{kind}/hits.xml", wfs_url(kind, BBOX=bbox, RESULTTYPE="hits"))
    count = int(ET.parse(hits).getroot().attrib["numberMatched"])
    paths = []
    seen = set()
    for offset in range(0, count, 500):
        p = fetch(data, f"raw/{kind}/{offset:05d}.gml",
                  wfs_url(kind, BBOX=bbox, COUNT=500, STARTINDEX=offset, SORTBY="oid"))
        ds = ogr.Open(str(p))
        if ds is None:
            raise ValueError(f"Unreadable WFS page: {p}")
        layer = ds.GetLayer(0)
        for feature in layer:
            identity = str(feature.GetField("oid"))
            if identity in seen:
                raise ValueError(f"Duplicate WFS object {identity}")
            seen.add(identity)
        paths.append(p)
    if len(seen) != count:
        raise ValueError(f"Incomplete WFS layer {kind}: {len(seen)} / {count}")
    return paths


def terrain(data, rectangle, resolution, name):
    west, south, east, north = rectangle
    url = WCS + "?" + urllib.parse.urlencode({
        "SERVICE": "WCS", "REQUEST": "GetCoverage", "VERSION": "2.0.1",
        "COVERAGEID": "he_dgm1", "FORMAT": "GTIFF",
        "SUBSET": [f"E({west},{east})", f"N({south},{north})"],
        "SCALESIZE": f"E({int((east-west)/resolution)}),N({int((north-south)/resolution)})"
    }, doseq=True)
    path = fetch(data, f"raw/terrain/{name}.tif", url)
    ds = gdal.Open(str(path))
    expected = (west, resolution, 0, north, 0, -resolution)
    if ds.RasterCount != 1 or ds.GetGeoTransform() != expected:
        raise ValueError(f"Unexpected WCS grid for {name}: {ds.GetGeoTransform()}")
    if ds.RasterXSize != (east-west)/resolution or ds.RasterYSize != (north-south)/resolution:
        raise ValueError("Wrong WCS raster dimensions")
    if not osr.SpatialReference(wkt=ds.GetProjection()).IsSame(crs()):
        raise ValueError("Wrong WCS spatial reference")
    return path


def acquire(data, config, overview):
    x, y = centre(config)
    admin = fetch(data, "raw/admin.gml", wfs_url("VerwaltungsEinheit", COUNT=20,
                  BBOX=f"{x},{y},{x+1},{y+1},urn:ogc:def:crs:EPSG::25832"))
    ds = ogr.Open(str(admin))
    municipality = None
    for feature in ds.GetLayer(0):
        if feature.GetField("name") == "Marburg" and feature.GetField("art") == "Gemeinde":
            municipality = feature.Clone()
    if municipality is None:
        raise ValueError("Official Marburg municipality not found")
    env = municipality.GetGeometryRef().GetEnvelope()
    city_bounds = [math.floor(env[0]/5)*5, math.floor(env[2]/5)*5,
                   math.ceil(env[1]/5)*5, math.ceil(env[3]/5)*5]
    rectangle = bounds(config, "acquisition_width_m")
    terrain(data, rectangle, 1, "focus_dgm1")
    feature_pages(data, "GebaeudeBauwerk", rectangle)
    feature_pages(data, "Nutzung", rectangle)
    w, s, e, n = rectangle
    dop = "https://www.gds-srv.hessen.de/cgi-bin/lika-services/ogc-free-images.ows?" + urllib.parse.urlencode({
        "SERVICE": "WMS", "VERSION": "1.1.1", "REQUEST": "GetMap", "LAYERS": "he_dop20_rgb",
        "STYLES": "", "FORMAT": "image/jpeg", "SRS": "EPSG:25832", "BBOX": f"{w},{s},{e},{n}",
        "WIDTH": 1000, "HEIGHT": 1000})
    fetch(data, "raw/focus_dop.jpg", dop)
    if overview:
        terrain(data, city_bounds, 5, "city_overview_wcs5m")
    write_json(data / "acquisition.json", {"municipality": municipality.items(), "city_bounds": city_bounds,
               "focus_bounds": rectangle, "overview": overview, "created_utc": now(),
               "note": "City overview is server-resampled WCS data, not a local DGM1 average. Focus is native 1m."})
    print("Datenbezug vollständig.", flush=True)


def rectangle_geometry(rect):
    w, s, e, n = rect
    return ogr.CreateGeometryFromWkt(f"POLYGON (({w} {s},{e} {s},{e} {n},{w} {n},{w} {s}))")


def raster(path, values, rectangle, step, integer=False):
    path.parent.mkdir(parents=True, exist_ok=True)
    ds = gdal.GetDriverByName("GTiff").Create(str(path), values.shape[1], values.shape[0], 1,
            gdal.GDT_Byte if integer else gdal.GDT_Float32, options=["COMPRESS=DEFLATE", "TILED=YES"])
    ds.SetProjection(crs().ExportToWkt())
    ds.SetGeoTransform((rectangle[0], step, 0, rectangle[3], 0, -step))
    ds.GetRasterBand(1).SetNoDataValue(0 if integer else NODATA)
    ds.GetRasterBand(1).WriteArray(values)
    ds = None


def add_layer(gpkg, name, geometry_type, features, fields=None):
    layer = gpkg.CreateLayer(name, crs(), geometry_type)
    for field in (fields or ["id", "status"]):
        layer.CreateField(ogr.FieldDefn(field, ogr.OFTString))
    for geometry, attrs in features:
        feature = ogr.Feature(layer.GetLayerDefn())
        feature.SetGeometry(geometry)
        for key, value in attrs.items():
            if value is not None:
                feature.SetField(key, str(value))
        layer.CreateFeature(feature)
    return layer


def prepare(data, config):
    preparation_started=now()
    acquisition = read_json(data / "acquisition.json")
    target = data / "inputs"
    if target.exists():
        raise FileExistsError("inputs already exists; preserve the input version and use a new data directory")
    target.mkdir()
    rectangle = bounds(config, "model_width_m")
    step = config["resolution_m"]
    dem_path = target / f"dgm_{step}m.tif"
    source = data / "raw/terrain/focus_dgm1.tif"
    creation_options = ["COMPRESS=DEFLATE", "TILED=YES"]
    if step == 1:
        window = [rectangle[0], rectangle[3], rectangle[2], rectangle[1]]
        gdal.Translate(str(dem_path), str(source), projWin=window,
                       outputType=gdal.GDT_Float32, creationOptions=creation_options)
        operation = "GDAL Translate: pixel-aligned subset without resampling"
        terrain_parameters = {"projWin": window, "outputType": "Float32"}
    else:
        gdal.Warp(str(dem_path), str(source), dstSRS="EPSG:25832", xRes=step, yRes=step,
                  outputBounds=rectangle, targetAlignedPixels=True, resampleAlg="average", outputType=gdal.GDT_Float32,
                  dstNodata=NODATA, creationOptions=creation_options)
        operation = "GDAL Warp: average on the model grid"
        terrain_parameters = {"dstSRS": "EPSG:25832", "xRes": step, "yRes": step, "outputBounds": rectangle,
                              "targetAlignedPixels": True, "resampleAlg": "average", "outputType": "Float32", "dstNodata": NODATA}
    ds = gdal.Open(str(dem_path))
    expected_grid = (rectangle[0], step, 0, rectangle[3], 0, -step)
    if ds.GetGeoTransform() != expected_grid or (ds.RasterXSize * step, ds.RasterYSize * step) != (
            rectangle[2] - rectangle[0], rectangle[3] - rectangle[1]):
        raise ValueError(f"Unexpected terrain grid: {ds.GetGeoTransform()}")
    values = ds.ReadAsArray().astype(np.float64)
    if np.any(~np.isfinite(values) | (values == ds.GetRasterBand(1).GetNoDataValue())):
        raise ValueError("Missing terrain in active experimental area")
    transform = ds.GetGeoTransform()
    gpkg = ogr.GetDriverByName("GPKG").CreateDataSource(str(data / "referenz.gpkg"))
    admin = ogr.Open(str(data / "raw/admin.gml"))
    city = [f.GetGeometryRef().Clone() for f in admin.GetLayer(0) if f.GetField("name") == "Marburg" and f.GetField("art") == "Gemeinde"]
    add_layer(gpkg, "stadtgebiet", ogr.wkbMultiPolygon, [(g, {"id":"Marburg","status":"amtliche Referenz; kein Modellrand"}) for g in city])
    add_layer(gpkg, "modellgebiet", ogr.wkbPolygon, [(rectangle_geometry(rectangle), {"id":config["id"],"status":config["status"]})])
    add_layer(gpkg, "datenabdeckung", ogr.wkbPolygon, [(rectangle_geometry(acquisition["focus_bounds"]), {"id":"Fokusdaten","status":"DGM1, ALKIS und DOP"})])
    for kind, name in [("GebaeudeBauwerk", "gebaeude"), ("Nutzung", "nutzung")]:
        features = []
        for path in sorted((data / "raw" / kind).glob("*.gml")):
            original = ogr.Open(str(path))
            for f in original.GetLayer(0):
                geometry = f.GetGeometryRef()
                if geometry:
                    features.append((geometry.Clone(), {"id":f.GetField("oid"), "status":"amtliche Geometrie; Abbildung im Fallblatt", "klasse":f.GetField("bez") if kind=="Nutzung" else f.GetField("gebnutzbez")}))
        add_layer(gpkg, name, ogr.wkbUnknown, features, ["id","status","klasse"])
    building = gdal.GetDriverByName("MEM").Create("", ds.RasterXSize, ds.RasterYSize, 1, gdal.GDT_Byte)
    building.SetGeoTransform(transform)
    building.SetProjection(crs().ExportToWkt())
    gdal.RasterizeLayer(building, [1], gpkg.GetLayerByName("gebaeude"), burn_values=[1])
    built = building.ReadAsArray() == 1
    w,s,e,n = rectangle
    relative = config["measure_relative_bounds"]
    measure_rect = [w+relative[0]*(e-w),s+relative[1]*(n-s),w+relative[2]*(e-w),s+relative[3]*(n-s)]
    add_layer(gpkg, "massnahme", ogr.wkbPolygon, [(rectangle_geometry(measure_rect), {"id":"B_Entsiegelung","status":"fiktive Experimentalflaeche; keine Bauplanung; Gebaeude ausgeschlossen"})])
    yy,xx=np.indices(values.shape)
    x=w+(xx+.5)*step
    y=n-(yy+.5)*step
    selected=(x>=measure_rect[0])&(x<measure_rect[2])&(y>=measure_rect[1])&(y<measure_rect[3])&~built
    raster(target/"gebaeude_zellen.tif", built.astype('uint8'), rectangle, step, True)
    raster(target/"massnahme_zellen.tif", selected.astype('uint8'), rectangle, step, True)
    raster(target/"dem_hydraulic.tif", values+built*config["building_barrier_height_m"], rectangle, step)
    raster(target/"mask.tif", np.ones(values.shape,dtype='uint8'),rectangle,step,True)
    raster(target/"manning.tif",np.full(values.shape,config["manning_n"]),rectangle,step)
    raster(target/"initial_depth.tif",np.full(values.shape,config["initial_depth_m"]),rectangle,step)
    boundary=np.ones(values.shape,dtype='uint8')
    boundary[[0,-1],:]=config['boundary_type']
    boundary[:,[0,-1]]=config['boundary_type']
    raster(target/"boundary_type.tif",boundary,rectangle,step,True)
    raster(target/"boundary_value.tif",np.zeros(values.shape),rectangle,step)
    for scenario in ['A','B']:
        infiltration=np.full(values.shape,config["infiltration_a_mm_h"],dtype=float)
        if scenario=='B':infiltration[selected]=config["infiltration_b_measure_mm_h"]
        raster(target/f"infiltration_{scenario}.tif",infiltration,rectangle,step)
    points=[]
    # Sampling locations are selected mechanically by area fractions, not observed flood sites.
    for i,(fx,fy) in enumerate([(.25,.3),(.5,.5),(.75,.7)]):
        row,col=int(fy*values.shape[0]),int(fx*values.shape[1])
        point=ogr.Geometry(ogr.wkbPoint)
        point.AddPoint_2D(w+(col+.5)*step,n-(row+.5)*step)
        points.append((point,{"id":f"P{i+1}","status":"schematischer Auswertungsort; in QGIS pruefen"}))
    add_layer(gpkg,"auswertungsorte",ogr.wkbPoint,points)
    gpkg=None
    native=gdal.Open(str(data/"raw/focus_dop.jpg"))
    gdal.Translate(str(data/"luftbild.tif"),native,outputSRS="EPSG:25832",
                   outputBounds=[acquisition["focus_bounds"][0],acquisition["focus_bounds"][3],acquisition["focus_bounds"][2],acquisition["focus_bounds"][1]],
                   creationOptions=["COMPRESS=DEFLATE","TILED=YES"])
    with (data/"parameter.csv").open('w',newline='') as handle:
        writer=csv.writer(handle)
        writer.writerow(['parameter','value','unit','origin'])
        for key,unit in [('resolution_m','m'),('manning_n','s/m^(1/3)'),('building_barrier_height_m','m'),('rain_mm_h','mm/h'),('rain_minutes','min'),('dry_minutes','min'),('initial_depth_m','m'),('infiltration_a_mm_h','mm/h'),('infiltration_b_measure_mm_h','mm/h')]:
            writer.writerow([key,config[key],unit,'offene Lehrannahme; keine lokale Messung' if key not in ['resolution_m'] else 'Arbeitsraster'])
    manifest={'created_utc':now(),'configuration':config,'bounds':rectangle,'shape':list(values.shape),'active_cells':int(values.size),
              'building_cells':int(built.sum()),'measure_cells':int(selected.sum()),'measure_area_m2':int(selected.sum())*step**2,
              'spatial_status':config['status'],'coordinate_reference':'EPSG:25832; terrain height reference per HVBG DHHN2016_NH',
              'operations':['HVBG raw responses retained with URLs and SHA256',operation,
                            'building rasterisation: pixel centre; fixed relative elevation is an assumption, not measured building height',
                            'no sink filling; rainfall remains active on building cells; no gutters/roof drainage',
                            'perimeter cells: fixed zero water depth, idealised free drainage; not an absolute Lahn water level',
                            'B changes infiltration only on measure cells excluding rasterised buildings'],
              'gdal_version':gdal.VersionInfo('--version'),'files':{str(p.relative_to(data)):digest(p) for p in sorted(target.glob('*.tif'))}}
    write_json(data/"case.json",manifest)
    write_json(data/'preparation.json',{
        'started_utc':preparation_started,'finished_utc':now(),
        'code_sha256':digest(HERE/'werkzeug.py'),'configuration':config,
        'gdal_version':gdal.VersionInfo('--version'),
        'steps':[
            {'operation':operation,'input':'raw/terrain/focus_dgm1.tif','input_sha256':digest(source),
             'output':str(dem_path.relative_to(data)),'parameters':terrain_parameters},
            {'operation':'OGR import','inputs':['raw/admin.gml','raw/GebaeudeBauwerk/*.gml','raw/Nutzung/*.gml'],'output':'referenz.gpkg'},
            {'operation':'GDAL RasterizeLayer','input':'referenz.gpkg:gebaeude','output':'inputs/gebaeude_zellen.tif','rule':'pixel centre; burn=1; common terrain grid'},
            {'operation':'array arithmetic','output':'inputs/dem_hydraulic.tif','rule':f'{dem_path.name} + building_barrier_height_m * building_cells'},
            {'operation':'array selection','output':'inputs/massnahme_zellen.tif','rule':'cell centres in configured rectangle, excluding building cells'},
            {'operation':'parameter assignment','outputs':['manning','initial_depth','infiltration_A','infiltration_B','boundary_type','boundary_value'],'parameters':config},
            {'operation':'GDAL Translate','input':'raw/focus_dop.jpg','output':'luftbild.tif','bounds':acquisition['focus_bounds'],'note':'WMS output georeferenced, not native 20cm DOP download'}
        ],'output_sha256':manifest['files']})
    print('Vorbereitung vollständig:',manifest['measure_area_m2'],'m² Experimentalflaeche',flush=True)


def solver_versions(grass,itzi):
    result={}
    for name,args in [('grass',[grass,'--config','version']),('itzi',[itzi,'version'])]:
        result[name]=subprocess.check_output(args,text=True).strip()
    return result


def run_case(data,config,scenario,output,grass,itzi,inputs=None):
    if output.exists():raise FileExistsError(output)
    versions=solver_versions(grass,itzi)
    if versions != {'grass':config['grass_version'],'itzi':config['itzi_version']}:
        raise ValueError(f'Unexpected runtime: {versions}')
    inputs=inputs or data/'inputs'
    names=['dem_hydraulic','mask','manning','initial_depth','boundary_type',f'infiltration_{scenario}']
    if (inputs/'boundary_value.tif').exists():names.append('boundary_value')
    input_hashes={name:digest(inputs/(name+'.tif')) for name in names}
    if inputs==data/'inputs':
        original=read_json(data/'case.json')['files']
        if any(original['inputs/'+name+'.tif']!=value for name,value in input_hashes.items()):
            raise ValueError('Prepared input changed; create a new case version before running')
    output.mkdir(parents=True)
    (output/'source').mkdir()
    for name in ['werkzeug.py','run_grass.sh']:
        shutil.copyfile(HERE/name,output/'source'/name)
    write_json(output/'source/fall.json', config)
    write_json(output/'original_fall.json', config)
    write_json(output/'run_inputs.json',{'configuration':config,'input_hashes':input_hashes,'versions':versions,'scenario':scenario,'created_utc':now()})
    start=datetime(2000,1,1)
    wet=start+timedelta(minutes=config['rain_minutes'])
    stop=wet+timedelta(minutes=config['dry_minutes'])
    (output/'register.txt').write_text(f'rain_wet|{start:%Y-%m-%d %H:%M:%S}|{wet:%Y-%m-%d %H:%M:%S}\nrain_dry|{wet:%Y-%m-%d %H:%M:%S}|{stop:%Y-%m-%d %H:%M:%S}\n')
    ini=f'''[time]
start_time = {start:%Y-%m-%d %H:%M}
end_time = {stop:%Y-%m-%d %H:%M}
record_step = 00:05:00
[input]
dem = dem_hydraulic
friction = manning
water_depth = initial_depth
bctype = boundary_type
{('bcval = boundary_value' if (inputs/'boundary_value.tif').exists() else '')}
infiltration = infiltration
rain = precipitation
[output]
prefix = marburg
values = water_depth,water_surface_elevation,qx,qy,v,vdir
[statistics]
stats_file = water_balance.csv
[options]
cfl = {config['cfl']}
dtmax = {config['dtmax_seconds']}
dtinf = {config.get('dtinf_seconds',1)}
'''
    (output/'itzi.ini').write_text(ini)
    dem=gdal.Open(str(inputs/'dem_hydraulic.tif'))
    gt=dem.GetGeoTransform()
    rows,cols=dem.RasterYSize,dem.RasterXSize
    coords=','.join(str(v) for fx,fy in [(.25,.3),(.5,.5),(.75,.7)] for v in (gt[0]+(int(fx*cols)+.5)*gt[1],gt[3]+(int(fy*rows)+.5)*gt[5]))
    env=os.environ.copy()
    prefix=Path(grass).resolve().parent.parent
    env.update(TZ='UTC',OMP_NUM_THREADS='2',PYTHONDONTWRITEBYTECODE='1',PROJ_DATA=str(prefix/'share/proj'),GDAL_DATA=str(prefix/'share/gdal'),
               PATH=str(Path(itzi).parent)+os.pathsep+env['PATH'],PYTHONNOUSERSITE='1')
    env.pop('PYTHONPATH',None)
    env.pop('PYTHONHOME',None)
    with (output/'itzi.log').open('w') as log:
        shell([grass,'--tmp-project','EPSG:25832','--exec','bash',HERE/'run_grass.sh',inputs,itzi,scenario,config['rain_mm_h'],coords,str(wet)],
              cwd=output,env=env,stdout=log,stderr=subprocess.STDOUT)
    with (output/'water_balance.csv').open() as handle:statistics=list(csv.DictReader(handle))
    expected_steps=(config['rain_minutes']+config['dry_minutes'])//5+1
    expected_times=[str(start+timedelta(minutes=5*i)) for i in range(expected_steps)]
    if [row['simulation_time'] for row in statistics]!=expected_times:
        raise ValueError('Incomplete simulated period')
    expected=rows*cols*abs(gt[1]*gt[5])*config['rain_mm_h']*config['rain_minutes']/60/1000
    wet_raster=gdal.Open(str(output/'rain_wet.tif'))
    dry_raster=gdal.Open(str(output/'rain_dry.tif'))
    forcing_volume=float(wet_raster.ReadAsArray().sum(dtype=np.float64)*abs(gt[1]*gt[5])*config['rain_minutes']/60/1000)
    forcing_ok=(wet_raster.GetGeoTransform()==gt and dry_raster.GetGeoTransform()==gt and
                np.all(wet_raster.ReadAsArray()==config['rain_mm_h']) and np.all(dry_raster.ReadAsArray()==0) and abs(forcing_volume-expected)<=1e-6)
    fluxes={k:math.fsum(float(r[k]) for r in statistics) for k in ['boundary_volume','infiltration_volume','inflow_volume','losses_volume','drainage_network_volume','volume_error','rainfall_volume']}
    storage=float(statistics[-1]['domain_volume'])-float(statistics[0]['domain_volume'])
    residual=expected+sum(v for k,v in fluxes.items() if k not in ['rainfall_volume','volume_error'])-storage
    tol=max(config['budget_absolute_tolerance_m3'],config['budget_relative_tolerance']*expected)
    final=gdal.Open(str(output/'final_depth_m.tif')).ReadAsArray().astype('float64')
    maximum=gdal.Open(str(output/'maximum_water_depth_m.tif')).ReadAsArray().astype('float64')
    valid=np.all(np.isfinite(final)&(final>=0)) and np.all(np.isfinite(maximum)&(maximum>=0))
    final_volume=float(final.sum()*abs(gt[1]*gt[5]))
    summary={'created_utc':now(),'runtime':versions,'scenario':scenario,'status':'technical acceptance only; not a validated Marburg flood forecast',
             'expected_rain_m3':expected,'reported_rain_m3':fluxes['rainfall_volume'],
             'forcing_raster_integral_m3':forcing_volume,
             'reported_rain_difference_m3':fluxes['rainfall_volume']-expected,
             'storage_change_m3':storage,'final_raster_volume_m3':final_volume,'fluxes_m3':fluxes,
             'residual_m3':residual,'tolerance_m3':tol,'maximum_depth_m':float(maximum.max()),
             'checks':{'forcing_rasters_match_recipe':bool(forcing_ok),'budget':abs(residual)<=tol,'numerical_volume_error':abs(fluxes['volume_error'])<=tol,
                       'finite_nonnegative_depths':bool(valid),'raster_volume_agrees':abs(final_volume-float(statistics[-1]['domain_volume']))<=tol}}
    summary['checks']['no_unprescribed_boundary_inflow']=max(float(r['boundary_volume']) for r in statistics)<=tol
    summary['passed']=all(summary['checks'].values())
    write_json(output/'summary.json',summary)
    if not summary['passed']:raise ValueError(f'Acceptance failed; inspect {output}/summary.json')
    print(json.dumps(summary,indent=2),flush=True)
    return summary


def accept(data,config,grass,itzi):
    root=data/'acceptance'
    if root.exists():raise FileExistsError(root)
    root.mkdir()
    rectangle=[0,0,100,100]
    report={'created_utc':now(),'runtime':solver_versions(grass,itzi),'cases':{}}
    for name in ['closed','slope']:
        folder=root/name/'inputs'
        folder.mkdir(parents=True)
        shape=(20,20)
        height=np.full(shape,100.)
        if name=='slope':height+=np.linspace(2,0,20)[:,None]
        arrays={'dem_hydraulic':height,'manning':np.full(shape,.035),'initial_depth':np.zeros(shape),
                'infiltration_A':np.zeros(shape)}
        for key,array in arrays.items():raster(folder/(key+'.tif'),array,rectangle,5)
        raster(folder/'mask.tif',np.ones(shape,dtype='uint8'),rectangle,5,True)
        raster(folder/'boundary_type.tif',np.full(shape,1 if name=='closed' else 2,dtype='uint8'),rectangle,5,True)
        local={**config,'dtmax_seconds':2}
        result=run_case(data,local,'A',root/name/'result',grass,itzi,folder)
        if name=='closed':
            result['analytical_expected_depth_m']=.04
            result['analytical_depth_error_m']=abs(float(gdal.Open(str(root/name/'result/final_depth_m.tif')).ReadAsArray().mean())-.04)
            if result['analytical_depth_error_m']>4e-5:raise ValueError('Closed analytic depth differs by more than 0.1%')
        elif result['fluxes_m3']['boundary_volume']>=0:raise ValueError('Slope did not discharge')
        report['cases'][name]=result
        write_json(root/'report.json',report)
    report['passed']=all(r['passed'] for r in report['cases'].values())
    write_json(root/'report.json',report)


def compare(data):
    a=gdal.Open(str(data/'runs/A/maximum_water_depth_m.tif'))
    b=gdal.Open(str(data/'runs/B/maximum_water_depth_m.tif'))
    delta=b.ReadAsArray().astype(float)-a.ReadAsArray()
    info=read_json(data/'case.json')
    raster(data/'runs/difference_max_depth_B_minus_A_m.tif',delta,info['bounds'],info['configuration']['resolution_m'])
    write_json(data/'runs/comparison.json',{'definition':'max depth B minus max depth A; maxima may occur at different times',
               'minimum_m':float(delta.min()),'maximum_m':float(delta.max()),'mean_m':float(delta.mean()),
               'A':read_json(data/'runs/A/summary.json'),'B':read_json(data/'runs/B/summary.json')})


def copy_course_material(data):
    package_pages = {
        'START.qmd': 'starkregen-auswertung.qmd',
        'FALLBLATT.qmd': 'starkregen-fallblatt.qmd',
        'herstellung.qmd': 'starkregen-herstellung.qmd',
        'ABNAHME.qmd': 'starkregen-abnahme.qmd',
        'itzi-start.qmd': 'itzi-start.qmd',
        '_hec-ras-start.qmd': '_hec-ras-start.qmd',
        'itzi-workflow.qmd': 'itzi-workflow.qmd',
        'suedviertel-1m.qmd': 'suedviertel-1m.qmd',
        'muehlkanal.qmd': 'muehlkanal.qmd',
    }
    if FIGURES.resolve() != (data / 'abbildungen').resolve():
        shutil.copytree(FIGURES, data / 'abbildungen', dirs_exist_ok=True)
    if HAS_COURSE_PAGES:
        shutil.copyfile(BLOCK / 'images/banners/starkregen.png', data / 'abbildungen/banner-starkregen.png')
    for package_name, course_name in package_pages.items():
        target = data / package_name
        if not HAS_COURSE_PAGES:
            source = HERE / package_name
            if source.is_file() and source.resolve() != target.resolve():
                shutil.copyfile(source, target)
            continue
        content = (COURSE_PAGES / course_name).read_text(encoding='utf-8')
        # Keep the existing ZIP layout and resolve course-only paths for the exported pages.
        content = re.sub(r'\naliases:\n(?:  - /[^\n]+\n)+', '\n', content, count=1)
        content = content.replace('../images/banners/starkregen.png', 'abbildungen/banner-starkregen.png')
        content = content.replace('](../images/starkregen/', '](abbildungen/')
        content = re.sub(r'\]\((?:\.\./)+data-local/', '](https://gisma-courses.github.io/geo-mar-mod-2026/data-local/', content)
        for old_name, new_name in package_pages.items():
            content = content.replace(f']({new_name}', f']({old_name}')
        target.write_text(content, encoding='utf-8')


def package(data):
    required=['case.json','preparation.json','marburg.qgz','flow_vectors.gpkg','runs/comparison.json','acceptance/report.json','runs/A/summary.json','runs/B/summary.json']
    for scenario in ['A','B']:
        required.extend(f'runs/{scenario}/{name}' for name in ['v_at_rain_end.tif','vdir_at_rain_end.tif','qx_at_rain_end.tif','qy_at_rain_end.tif'])
    for name in required:
        if not (data/name).is_file():raise FileNotFoundError(name)
    if not read_json(data/'acceptance/report.json').get('passed'):raise ValueError('Technical acceptance incomplete')
    for scenario in ['A','B']:
        if not read_json(data/f'runs/{scenario}/summary.json')['passed']:raise ValueError(scenario)
    provenance=[]
    for p in sorted((data/'raw').rglob('*.source.json')):
        original=p.with_name(p.name.removesuffix('.source.json'))
        record=read_json(p)
        if not original.exists() or record['sha256']!=digest(original):raise ValueError(f'Source changed: {original}')
        provenance.append({'file':str(original.relative_to(data)),**record})
    write_json(data/'sources.json',provenance)
    for name in ['werkzeug.py','run_grass.sh','qgis_projekt.py','schritt.sh','runtime-einrichten.sh','modell-starten.sh',
                 'graben-lehrfall.py','abbildungen-erzeugen.py','fall.json','fall-1m.json']:
        if (HERE/name).resolve() != (data/name).resolve():
            shutil.copyfile(HERE/name, data/name)
    if (HERE/'runtime').resolve() != (data/'runtime').resolve():
        shutil.copytree(HERE/'runtime', data/'runtime', dirs_exist_ok=True)
    copy_course_material(data)
    bootstrap = data.parent/'micromamba-2.3.3-linux-64.tar.bz2'
    if bootstrap.is_file():
        shutil.copyfile(bootstrap, data/'runtime'/bootstrap.name)
    inventory={str(p.relative_to(data)):digest(p) for p in sorted(data.rglob('*')) if p.is_file() and p.name!='manifest.json' and not p.name.endswith('.aux.xml')}
    write_json(data/'manifest.json',{'created_utc':now(),'case':read_json(data/'case.json')['configuration'],
               'files':inventory,'status':'technically accepted educational surface experiment; spatial assumptions require interpretation',
               'no_ai_runtime':True})
    archive=data.parent/'marburg-lehrpaket-v1.zip'
    with zipfile.ZipFile(archive,'w',zipfile.ZIP_DEFLATED,compresslevel=5) as z:
        for relative in ['manifest.json',*inventory]:z.write(data/relative,'marburg-lehrpaket/'+relative)
    archive.with_suffix('.zip.sha256').write_text(digest(archive)+'  '+archive.name+'\n')
    print('Paket:',archive,flush=True)


def measure_variant(data,config,path,layer_name,name):
    if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_-]*',name) or name in ['A','B']:
        raise ValueError('Choose a new simple variant name, e.g. B_eigen')
    target=data/'variants'/name
    if target.exists():raise FileExistsError(target)
    source=ogr.Open(str(path))
    if source is None:raise ValueError('Cannot open measure GeoPackage')
    layer=source.GetLayerByName(layer_name)
    if layer is None or layer.GetFeatureCount()==0:raise ValueError('Measure layer is empty or missing')
    if layer.GetSpatialRef() is None or not layer.GetSpatialRef().IsSame(crs()):
        raise ValueError('Measure layer must use EPSG:25832')
    for feature in layer:
        geometry=feature.GetGeometryRef()
        if geometry is None or geometry.IsEmpty() or not geometry.IsValid() or ogr.GT_Flatten(geometry.GetGeometryType()) not in [ogr.wkbPolygon,ogr.wkbMultiPolygon]:
            raise ValueError('Measure geometries must be valid polygons')
    layer.ResetReading()
    model=gdal.Open(str(data/f"inputs/dgm_{config['resolution_m']}m.tif"))
    mask=gdal.GetDriverByName('MEM').Create('',model.RasterXSize,model.RasterYSize,1,gdal.GDT_Byte)
    mask.SetGeoTransform(model.GetGeoTransform());mask.SetProjection(model.GetProjection())
    gdal.RasterizeLayer(mask,[1],layer,burn_values=[1])
    selected=(mask.ReadAsArray()==1)&(gdal.Open(str(data/'inputs/gebaeude_zellen.tif')).ReadAsArray()==0)
    if not selected.any():raise ValueError('Measure contains no non-building cells inside the model')
    shutil.copytree(data/'inputs',target/'inputs')
    source=None
    gdal.VectorTranslate(str(target/'massnahme.gpkg'),str(path),format='GPKG',layers=[layer_name],layerName='massnahme')
    actual=read_json(data/'case.json')
    infiltration=np.full(selected.shape,config['infiltration_a_mm_h'],dtype=float)
    infiltration[selected]=config['infiltration_b_measure_mm_h']
    raster(target/'inputs/infiltration_B.tif',infiltration,actual['bounds'],config['resolution_m'])
    raster(target/'inputs/massnahme_zellen.tif',selected.astype('uint8'),actual['bounds'],config['resolution_m'],True)
    write_json(target/'variant.json',{'created_utc':now(),'source_geopackage_sha256':digest(path),'source_layer':layer_name,
               'measure_cells':int(selected.sum()),'measure_area_m2':int(selected.sum())*config['resolution_m']**2,
               'rule':'pixel centres inside polygon, clipped to experimental domain, buildings excluded',
               'files':{p.name:digest(p) for p in (target/'inputs').glob('*.tif')}})
    print('Maßnahmenvariante vorbereitet:',name,flush=True)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('step',choices=['bezug','vorbereiten','massnahme','lauf','abnahme','vergleich','paket'])
    parser.add_argument('--data',type=Path,default=DEFAULT_DATA)
    parser.add_argument('--config',type=Path,default=HERE/'fall.json')
    parser.add_argument('--overview',action='store_true')
    parser.add_argument('--scenario',choices=['A','B'],default='A')
    parser.add_argument('--variant')
    parser.add_argument('--geopackage',type=Path)
    parser.add_argument('--layer',default='massnahme')
    parser.add_argument('--grass',default=os.environ.get('MARBURG_GRASS','grass'))
    parser.add_argument('--itzi',default=os.environ.get('MARBURG_ITZI','itzi'))
    args=parser.parse_args()
    data=args.data.resolve()
    config=read_json(args.config)
    if config['epsg']!=25832 or config['record_minutes']!=5:
        raise ValueError('This teaching adapter uses EPSG:25832 and 5-minute records')
    if config['resolution_m']<=0 or config['model_width_m']%config['resolution_m']:
        raise ValueError('Model width must be a positive whole number of cells')
    if config['acquisition_width_m']<config['model_width_m']:
        raise ValueError('Acquisition must cover the complete model rectangle')
    if any(config[key]<=0 or config[key]%5 for key in ['rain_minutes','dry_minutes']):
        raise ValueError('Rain and dry periods must be positive multiples of 5 minutes')
    if any(config[key]<0 for key in ['rain_mm_h','initial_depth_m','infiltration_a_mm_h','infiltration_b_measure_mm_h']):
        raise ValueError('Water inputs and infiltration cannot be negative')
    if (data/'case.json').exists() and args.step not in ['bezug','vorbereiten']:
        if read_json(data/'case.json')['configuration']!=config:
            raise ValueError('Configuration changed after preparation. Create a new data directory.')
    if args.step=='bezug':acquire(data,config,args.overview)
    elif args.step=='vorbereiten':prepare(data,config)
    elif args.step=='massnahme':
        if not args.geopackage or not args.variant:parser.error('massnahme requires --geopackage and --variant')
        measure_variant(data,config,args.geopackage.resolve(),args.layer,args.variant)
    elif args.step=='lauf':
        if args.variant:
            if args.scenario!='B':parser.error('Use --scenario B for a measures variant')
            if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_-]*',args.variant):parser.error('Invalid variant name')
            folder=data/'variants'/args.variant
            manifest=read_json(folder/'variant.json')
            if any(digest(folder/'inputs'/name)!=value for name,value in manifest['files'].items()):raise ValueError('Variant input changed')
            run_case(data,config,args.scenario,data/'runs'/args.variant,args.grass,args.itzi,folder/'inputs')
        else:run_case(data,config,args.scenario,data/'runs'/args.scenario,args.grass,args.itzi)
    elif args.step=='abnahme':accept(data,config,args.grass,args.itzi)
    elif args.step=='vergleich':compare(data)
    elif args.step=='paket':
        if args.config.resolve() != HERE/'fall.json':
            parser.error('Use the separate packaging step for the 1-m comparison.')
        package(data)


if __name__=='__main__':
    main()
