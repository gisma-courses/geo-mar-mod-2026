#!/usr/bin/python3
"""Export Marburg inputs for RAS Mapper and optionally run a closed-rim Itzï control."""

import argparse
import csv
from fractions import Fraction
from pathlib import Path
import shutil

import numpy as np
from osgeo import gdal, ogr

from werkzeug import crs, digest, raster, read_json, run_case, write_json

BASE_INPUTS = ['dem_hydraulic', 'mask', 'manning', 'initial_depth', 'infiltration_A']


def export_layer(source, layer, target, rectangle=None):
    options = dict(format='ESRI Shapefile', layers=[layer], layerName=target.stem, dstSRS='EPSG:25832')
    if rectangle is not None:
        options['clipSrc'] = rectangle
    result = gdal.VectorTranslate(str(target), str(source), **options)
    if result.GetLayer(0).GetFeatureCount() == 0:
        raise ValueError(f'No vector objects exported from {layer}')
    result = None


def export(base, fine, target):
    base_info = read_json(base/'case.json')
    fine_info = read_json(fine/'case.json')
    config = base_info['configuration']
    rectangle = base_info['bounds']
    entries = [(base, base_info, 5), (fine, fine_info, 1)]
    if fine_info['bounds'] != rectangle or any(info['configuration']['resolution_m'] != step
                                               for _, info, step in entries):
        raise ValueError('Expected the aligned 5-m and 1-m reference cases')
    target.mkdir(parents=True, exist_ok=False)
    imports = target/'import'
    imports.mkdir()
    sources = {}
    for folder, info, step in entries:
        source = folder/'inputs/dem_hydraulic.tif'
        checksum = digest(source)
        if checksum != info['files']['inputs/dem_hydraulic.tif']:
            raise ValueError(f'Hydraulic terrain differs from model manifest: {source}')
        name = f'gelaende-mit-gebaeuden-{step}m.tif'
        shutil.copyfile(source, imports/name)
        sources[f'import/{name}'] = {'case': info['configuration']['id'], 'sha256': checksum}
    projection = crs()
    projection.MorphToESRI()
    (imports/'etrs89-utm32n.prj').write_text(projection.ExportToWkt()+'\n')
    reference = base/'referenz.gpkg'
    exports = [(reference,'modellgebiet','gebiet',None),
               (reference,'gebaeude','gebaeude',rectangle),
               (fine/'vergleich_5m/querschnitte.gpkg','querschnitte','querschnitte',None)]
    for source, layer, name, clip in exports:
        export_layer(source, layer, imports/f'{name}.shp', clip)
        sources[f'import/{name}.shp'] = {'source_file': source.name, 'layer': layer, 'source_sha256': digest(source)}

    interval = config['record_minutes']
    period = config['rain_minutes'] + config['dry_minutes']
    times = range(0, period+1, interval)
    rainfall = Fraction(config['rain_mm_h']*interval, 60)
    increments = [rainfall if 0 < time <= config['rain_minutes'] else Fraction(0) for time in times]
    depth_mm = float(sum(increments))
    formatted = [f'{float(amount):.12f}'.rstrip('0').rstrip('.') for amount in increments]
    with (imports/'regen-5min-mm.csv').open('w', newline='') as handle:
        writer = csv.writer(handle)
        writer.writerow(['minute','zuwachs_mm'])
        writer.writerows(zip(times, formatted))
    for decimal, suffix in [('.', 'punkt'), (',', 'komma')]:
        (imports/f'regen-5min-einfuegen-{suffix}.txt').write_text('\n'.join(v.replace('.',decimal) for v in formatted)+'\n')
    west, south, east, north = rectangle
    area = (east-west) * (north-south)
    write_json(target/'vergleichsfall.json', {
        'id': 'marburg_suedviertel_A_rand_geschlossen',
        'status': 'HEC-RAS input bundle; build and compute the RAS project in the desktop application',
        'epsg': 25832, 'height_reference': 'DHHN2016 NHN', 'bounds': rectangle, 'area_m2': area,
        'rainfall_rate_mm_h': config['rain_mm_h'], 'rain_minutes': config['rain_minutes'],
        'dry_minutes': config['dry_minutes'], 'rainfall_total_mm': depth_mm, 'rainfall_total_m3': area * depth_mm/1000,
        'record_interval_minutes': interval, 'initial_depth_m': 0, 'manning_n': config['manning_n'],
        'infiltration_mm_h': 0, 'boundary': 'closed; no external boundary lines in RAS, type 1 in Itzi',
        'imports': {str(p.relative_to(target)): digest(p) for p in sorted(imports.iterdir())}, 'origins': sources,
    })


def reference_run(base, target, solver):
    case = read_json(base/'case.json')
    config = {**case['configuration'], 'id': 'marburg_suedviertel_A_rand_geschlossen',
              'status': 'technical closed-rim comparison; not a hazard forecast',
              'boundary_type': 1, 'boundary': 'closed on all sides; no external inflow'}
    control = target/'itzi-referenz'
    inputs = control/'inputs'
    inputs.mkdir(parents=True)
    for name in BASE_INPUTS:
        source = base/'inputs'/f'{name}.tif'
        if digest(source) != case['files'][f'inputs/{name}.tif']:
            raise ValueError(f'Changed base input: {source}')
        shutil.copyfile(source, inputs/source.name)
    closed = np.ones(case['shape'], dtype=np.uint8)
    raster(inputs/'boundary_type.tif', closed, case['bounds'], config['resolution_m'], integer=True)
    write_json(control/'case.json', {'configuration': config, 'bounds': case['bounds'],
                                    'files': {str(p.relative_to(control)): digest(p) for p in sorted(inputs.glob('*.tif'))}})
    summary = run_case(control, config, 'A', control/'runs/A', solver/'bin/grass', solver/'bin/itzi')
    if abs(summary['fluxes_m3']['boundary_volume']) > 1e-6:
        raise ValueError('Closed Itzï control has boundary volume')


if __name__ == '__main__':
    gdal.UseExceptions()
    ogr.UseExceptions()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--basis', type=Path, required=True)
    parser.add_argument('--fein', type=Path, required=True)
    parser.add_argument('--data', type=Path, required=True)
    parser.add_argument('--solver', type=Path, help='optional GRASS/Itzï prefix for the closed-rim control')
    args = parser.parse_args()
    export(args.basis.resolve(), args.fein.resolve(), args.data.resolve())
    if args.solver:
        reference_run(args.basis.resolve(), args.data.resolve(), args.solver.resolve())
