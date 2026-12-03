#!/usr/bin/python3
"""Run a controlled Itzï comparison on an idealised slope, with and without a ditch."""

import argparse
import os
from pathlib import Path
import shutil

import numpy as np

from werkzeug import HERE, digest, raster, read_json, run_case, write_json

BOUNDS = [0, 0, 80, 60]


def run(output, solver):
    output.mkdir(parents=True, exist_ok=False)
    reference = read_json(HERE / 'fall-1m.json')
    shared = ['rain_mm_h', 'manning_n', 'dtinf_seconds', 'cfl', 'grass_version', 'itzi_version',
              'budget_absolute_tolerance_m3', 'budget_relative_tolerance']
    config = {key: reference[key] for key in shared}
    config.update(id='graben_lehrfall', status='synthetic teaching site', resolution_m=1,
                  domain_width_m=80, domain_height_m=60, rain_minutes=30, dry_minutes=15,
                  dtmax_seconds=0.25, boundary_type=4, boundary_depth_m=0,
                  initial_depth_m=0, infiltration_mm_h=0)
    shutil.copyfile(__file__, output / 'herstellung.py')
    northing, easting = np.indices((60, 80), dtype=float)
    northing = 59.5 - northing
    easting += 0.5
    slope = 100.0 - 0.012 * easting + 0.018 * northing
    ditch = np.clip((3.0 - np.abs(northing - 30.0)) / 2.0, 0, 1) * 0.25
    edges = np.ones(slope.shape, dtype=np.uint8)
    edges[[0, -1], :] = 4
    edges[:, [0, -1]] = 4
    summaries = {}
    for variant, dem in [('ohne', slope), ('mit', slope - ditch)]:
        folder = output / variant
        inputs = folder / 'inputs'
        arrays = {
            'dem_hydraulic': dem,
            'mask': np.ones(slope.shape, dtype=np.uint8),
            'manning': np.full(slope.shape, config['manning_n']),
            'initial_depth': np.zeros(slope.shape),
            'boundary_type': edges,
            'boundary_value': np.zeros(slope.shape),
            'infiltration_A': np.zeros(slope.shape),
        }
        for name, array in arrays.items():
            raster(inputs / f'{name}.tif', array, BOUNDS, 1, array.dtype == np.uint8)
        write_json(folder / 'case.json', {'configuration': config, 'bounds': BOUNDS,
                    'files': {str(p.relative_to(folder)): digest(p) for p in inputs.glob('*.tif')}})
        summaries[variant] = run_case(folder, config, 'A', folder / 'result',
                                      solver / 'bin/grass', solver / 'bin/itzi')
    write_json(output / 'vergleich.json', {'synthetic': True, 'bounds': BOUNDS, 'cell_size_m': 1,
              'ditch_axis_northing_m': 30, 'ditch_depth_m': 0.25, 'ditch_width_at_top_m': 6,
              'preparation_sha256': digest(output / 'herstellung.py'), 'runs': summaries})


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--data', type=Path, required=True)
    parser.add_argument('--solver', type=Path, default=Path(os.environ.get(
        'MARBURG_SOLVER_PREFIX', str(Path.home() / '.local/share/marburg/itzi-26.6'))))
    args = parser.parse_args()
    run(args.data.resolve(), args.solver.resolve())
