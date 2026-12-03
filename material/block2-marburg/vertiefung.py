#!/usr/bin/python3
"""Separate work steps for the resolution comparison and the Mühlkanal survey."""

import argparse
import csv
import math
from pathlib import Path
import shutil
import urllib.parse
import xml.etree.ElementTree as ET
import zipfile

import numpy as np
from osgeo import gdal, ogr, osr

from werkzeug import HERE, add_layer, crs, digest, fetch, now, raster, read_json, rectangle_geometry, terrain, write_json

SURVEY = [483100, 5627075, 484250, 5628300]
ATKIS_WFS = 'https://www.gds.hessen.de/wfs2/aaa-suite/cgi-bin/atkis-bdlm/sf/wfs'
ATKIS_TYPES = {
    'achsen': 'AX_Gewaesserachse',
    'gewaesserflaechen': 'AX_Fliessgewaesser',
    'gewaesserbauwerke': 'AX_BauwerkImGewaesserbereich',
    'verkehrsbauwerke': 'AX_BauwerkImVerkehrsbereich',
}
GML = '{http://www.opengis.net/gml/3.2}'
XLINK = '{http://www.w3.org/1999/xlink}'
CANAL_WAY = '224919423'
PROFILES = [80, 175, 300]
STREET_SECTIONS = [
    ('S1', 'Frankfurter Straße', '8982308', (483465, 5627825), (483520, 5627825)),
    ('S2', 'Stresemannstraße', '9938311', (483300, 5627770), (483300, 5627810)),
    ('S3', 'Am Kupfergraben', '23201179', (483640, 5627785), (483640, 5627830)),
]
GAP_SAMPLE = (483387.5, 5627875.5)


def wgs84():
    result = osr.SpatialReference()
    result.ImportFromEPSG(4326)
    result.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
    return result


def acquire(data):
    west, south, east, north = SURVEY
    terrain(data, SURVEY, 1, 'fokus_dgm1')
    dop = 'https://www.gds-srv.hessen.de/cgi-bin/lika-services/ogc-free-images.ows?'
    dop += urllib.parse.urlencode(dict(SERVICE='WMS', VERSION='1.1.1', REQUEST='GetMap', LAYERS='he_dop20_rgb',
                                      STYLES='', FORMAT='image/jpeg', SRS='EPSG:25832', BBOX=','.join(map(str, SURVEY)),
                                      WIDTH=(east-west)*2, HEIGHT=(north-south)*2))
    fetch(data, 'raw/fokus_dop.jpg', dop)
    utm = 'urn:ogc:def:crs:EPSG::25832'
    for layer, kind in ATKIS_TYPES.items():
        query = urllib.parse.urlencode(dict(SERVICE='WFS', VERSION='2.0.0', REQUEST='GetFeature', TYPENAMES='adv:'+kind,
                                           BBOX=','.join(map(str, SURVEY))+','+utm, SRSNAME=utm, COUNT=1000))
        raw = fetch(data, f'raw/atkis/{layer}.gml', ATKIS_WFS+'?'+query,
                    metadata='https://opendata.hessen.de/dataset/atkis-basis-dlm')
        features = wfs_members(raw)
        print(f'ATKIS {kind}: {len(features)} Objekte', flush=True)
    transform = osr.CoordinateTransformation(crs(), wgs84())
    lonlat = [transform.TransformPoint(x, y)[:2] for x in [west, east] for y in [south, north]]
    lon, lat = zip(*lonlat)
    bbox = ','.join(map(str, [min(lon), min(lat), max(lon), max(lat)]))
    raw = fetch(data, 'raw/osm/fokus.osm', 'https://api.openstreetmap.org/api/0.6/map?bbox='+bbox,
                licence='© OpenStreetMap-Mitwirkende, ODbL', metadata='https://www.openstreetmap.org/copyright')
    if ET.parse(raw).getroot().tag != 'osm':
        raise ValueError(f'Keine OSM-Originalantwort: {raw}')
    write_json(data/'bezugsgebiet.json', {'epsg': 25832, 'bounds': SURVEY, 'osm_bbox': bbox, 'dgm_grid_m': 1,
                                        'image_grid_m': 0.5, 'status': 'Kartier- und Prüfgebiet, kein hydraulischer Modellrand'})


def wfs_members(path):
    root = ET.parse(path).getroot()
    if root.tag != '{http://www.opengis.net/wfs/2.0}FeatureCollection':
        raise ValueError(f'Keine WFS-Objektantwort: {path}')
    objects = [next(iter(member)) for member in root.findall('./{*}member')]
    matched = root.get('numberMatched')
    if len(objects) != int(root.attrib['numberReturned']) or len(objects) >= 1000 or root.get('next'):
        raise ValueError(f'Unvollständige WFS-Abfrage: {path}')
    if matched != 'unknown' and int(matched) != len(objects):
        raise ValueError(f'Trefferzahl stimmt nicht: {path}')
    return objects


def atkis_features(path):
    geometry_types = {'Point', 'MultiPoint', 'LineString', 'Curve', 'MultiCurve', 'Polygon', 'Surface', 'MultiSurface'}
    for obj in wfs_members(path):
        geometry = next((element for element in obj.iter() if element.tag.startswith(GML)
                         and element.tag.split('}')[-1] in geometry_types), None)
        if geometry is None:
            raise ValueError(f'Keine Geometrie in {path} für {obj.attrib[GML+"id"]}')
        shape = ogr.CreateGeometryFromGML(ET.tostring(geometry, encoding='unicode'))
        attributes = {'id': obj.attrib[GML+'id']}
        for key in ['name', 'funktion', 'breiteDesGewaessers', 'bauwerksfunktion', 'fliessrichtung',
                    'hydrologischesMerkmal', 'hatDirektUnten', 'inversZu_hatDirektUnten', 'istTeilVon']:
            val = obj.find('./{*}'+key)
            if val is not None:
                attributes[key] = val.text or val.get(XLINK+'href') or ''
        yield shape, attributes


def osm_features(path):
    root = ET.parse(path).getroot()
    transform = osr.CoordinateTransformation(wgs84(), crs())
    nodes = {n.get('id'): (float(n.attrib['lon']), float(n.attrib['lat'])) for n in root.findall('node')}
    for way in root.findall('way'):
        tags = {t.attrib['k']: t.attrib['v'] for t in way.findall('tag')}
        if 'waterway' not in tags and tags.get('tunnel') != 'culvert':
            continue
        geometry = ogr.Geometry(ogr.wkbLineString)
        for node in way.findall('nd'):
            x, y, _ = transform.TransformPoint(*nodes[node.attrib['ref']])
            geometry.AddPoint_2D(x, y)
        yield geometry, {'id': way.attrib['id'], **{key: tags.get(key, '') for key in
                    ['name', 'waterway', 'tunnel', 'layer', 'width', 'intermittent']}, 'version': way.get('version', '')}


def cross_section(line, distance):
    centre = np.array(line.Value(distance).GetPoint_2D())
    tangent = np.array(line.Value(distance+2).GetPoint_2D()) - line.Value(distance-2).GetPoint_2D()
    dx, dy = tangent / np.linalg.norm(tangent)
    perpendicular = np.array([-dy, dx])
    return [centre + offset * perpendicular for offset in range(-20, 21)]


def read_height(dataset, x, y):
    west, dx, _, north, _, dy = dataset.GetGeoTransform()
    col = math.floor((x-west)/dx)
    row = math.floor((y-north)/dy)
    if not (0 <= col < dataset.RasterXSize and 0 <= row < dataset.RasterYSize):
        raise ValueError('Profil verlässt die DGM-Abdeckung')
    band = dataset.GetRasterBand(1)
    value = float(band.ReadAsArray(col, row, 1, 1)[0, 0])
    if not math.isfinite(value) or value == band.GetNoDataValue():
        raise ValueError(f'DGM-Lücke bei {x}, {y}')
    return value


def write_culvert_inventory(data, dataset, atkis, osm):
    features = []
    sources = [('ATKIS', atkis, 'bauwerksfunktion', '2010'), ('OSM', osm, 'tunnel', 'culvert')]
    with (data/'durchlaesse.csv').open('w', newline='') as handle:
        writer = csv.writer(handle)
        writer.writerow(['quelle','id','kartierte_laenge_m','anfang_e','anfang_n','ende_e','ende_n',
                         'einlaufsohle_m_nhn','auslaufsohle_m_nhn','querschnitt','masse_m','beleg','status'])
        for source, objects, field, value in sources:
            for shape, attrs in objects:
                if attrs.get(field) != value or ogr.GT_Flatten(shape.GetGeometryType()) not in {
                        ogr.wkbLineString, ogr.wkbCurve, ogr.wkbCircularString, ogr.wkbCompoundCurve}:
                    continue
                line = shape.GetLinearGeometry()
                endpoints = [line.GetPoint_2D(0), line.GetPoint_2D(line.GetPointCount()-1)]
                writer.writerow([source, attrs['id'], round(line.Length(), 2),
                                 *(round(value, 2) for xy in endpoints for value in xy),
                                 '', '', '', '', '', 'Kartierhinweis; Endpunkte und Bauwerksmaße prüfen'])
                for idx, (x, y) in enumerate(endpoints, 1):
                    point = ogr.Geometry(ogr.wkbPoint)
                    point.AddPoint_2D(x, y)
                    features.append((point, {'id': attrs['id'], 'quelle': source, 'ende': idx}))
    add_layer(dataset, 'durchlass_endpunkte', ogr.wkbPoint, features, ['id','quelle','ende'])


def prepare_profiles(data):
    target = data/'gewaesser.gpkg'
    if target.exists():
        raise FileExistsError(target)
    area = rectangle_geometry(SURVEY)
    dataset = ogr.GetDriverByName('GPKG').CreateDataSource(str(target))
    add_layer(dataset, 'kartiergebiet', ogr.wkbPolygon, [(area, {'id': 'Muehlkanal und Umfeld'})])
    for layer in ATKIS_TYPES:
        records = list(atkis_features(data/f'raw/atkis/{layer}.gml'))
        keys = ['id'] + sorted(set().union(*(row.keys() for _, row in records)) - {'id'})
        for suffix, ogr_type, dimension in [('punkt', ogr.wkbMultiPoint, 0), ('linie', ogr.wkbMultiLineString, 1),
                                            ('flaeche', ogr.wkbMultiPolygon, 2)]:
            group = [(ogr.ForceTo(shape, ogr_type), attrs) for shape, attrs in records if shape.GetDimension() == dimension]
            if group:
                add_layer(dataset, f'atkis_{layer}_{suffix}', ogr_type, group, keys)
    osm = list(osm_features(data/'raw/osm/fokus.osm'))
    add_layer(dataset, 'osm_gewaesser', ogr.wkbLineString, osm, list(osm[0][1]))
    canal = next(geometry for geometry, attrs in osm if attrs['id'] == CANAL_WAY)
    dem = gdal.Open(str(data/'raw/terrain/fokus_dgm1.tif'))
    w, s, e, n = SURVEY
    gdal.Translate(str(data/'luftbild.tif'), str(data/'raw/fokus_dop.jpg'), outputSRS='EPSG:25832',
                   outputBounds=[w, n, e, s], creationOptions=['TILED=YES', 'COMPRESS=DEFLATE'])
    lines, points = [], []
    with (data/'querprofile.csv').open('w', newline='') as handle:
        writer = csv.writer(handle)
        writer.writerow(['profil', 'station_osm_m', 'offset_m', 'easting', 'northing', 'dgm_m'])
        for idx, distance in enumerate(PROFILES, start=1):
            label = f'Q{idx}'
            section = cross_section(canal, distance)
            line = ogr.Geometry(ogr.wkbLineString)
            for offset, (x, y) in zip(range(-20, 21), section):
                height = read_height(dem, x, y)
                writer.writerow([label, distance, offset, round(x, 3), round(y, 3), height])
                line.AddPoint_2D(x, y)
                point = ogr.Geometry(ogr.wkbPoint)
                point.AddPoint_2D(x, y)
                points.append((point, {'id': label, 'offset_m': offset, 'dgm_m': height}))
            lines.append((line, {'id': label, 'station_osm_m': distance}))
    add_layer(dataset, 'profilachsen', ogr.wkbLineString, lines, ['id', 'station_osm_m'])
    add_layer(dataset, 'profilpunkte', ogr.wkbPoint, points, ['id', 'offset_m', 'dgm_m'])
    write_culvert_inventory(data, dataset, list(atkis_features(data/'raw/atkis/gewaesserbauwerke.gml')), osm)
    # An empty layer lets students record proposed corrections separately from the DEM.
    edits = dataset.CreateLayer('gepruefte_hoehenkorrekturen', crs(), ogr.wkbPolygon)
    for name in ['id', 'objekt', 'beleg', 'entscheidung']:
        edits.CreateField(ogr.FieldDefn(name, ogr.OFTString))
    edits.CreateField(ogr.FieldDefn('zielhoehe_m', ogr.OFTReal))
    dataset = None
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    fig, panels = plt.subplots(1, len(PROFILES), sharey=True, figsize=(10, 3.4), layout='constrained')
    with (data/'querprofile.csv').open() as handle:
        rows = list(csv.DictReader(handle))
    for index, panel in enumerate(panels, 1):
        samples = [row for row in rows if row['profil'] == f'Q{index}']
        panel.plot([int(row['offset_m']) for row in samples], [float(row['dgm_m']) for row in samples], color='#154b63')
        panel.axvline(0, color='#885b27', linestyle='--', linewidth=1)
        panel.set_title(f'Q{index} · Station {PROFILES[index-1]} m')
        panel.grid(axis='y', alpha=.3)
        panel.set_xlabel('Abstand zur OSM-Achse [m]')
    panels[0].set_ylabel('DGM-Höhe [m NHN]')
    fig.suptitle('Mühlkanal · Geländequerprofile aus dem DGM1')
    fig.savefig(data/'querprofile.png', dpi=160)
    plt.close(fig)
    write_json(data/'profilherstellung.json', {'created_utc': now(), 'code_sha256': digest(Path(__file__)),
              'osm_way': CANAL_WAY, 'reference': 'Station ab erstem OSM-Knoten, unabhängig von der Fließrichtung',
              'station_m': PROFILES, 'samples_m': [-20, 20, 1], 'height_rule': 'DGM1-Wert der enthaltenden Zelle',
              'height_datum': 'DHHN2016 NHN', 'surface_note': 'DGM-Oberfläche, keine vermessene Gewässersohle',
              'source_hashes': {str(p.relative_to(data)): digest(p) for p in (data/'raw').rglob('*')
                                if p.is_file() and p.suffix in {'.tif', '.gml', '.osm', '.jpg'}},
              'products': {name: digest(data/name) for name in
                           ['gewaesser.gpkg','querprofile.csv','querprofile.png','durchlaesse.csv','luftbild.tif']}})
    (data/'profil_quellstand').mkdir(exist_ok=True)
    for source in [Path(__file__), HERE/'werkzeug.py']:
        shutil.copyfile(source, data/'profil_quellstand'/source.name)
    print('Querprofile Q1–Q3 und QGIS-Layer vorbereitet.', flush=True)


def compare_resolution(data, reference):
    new = read_json(data/'case.json')
    base = read_json(reference/'case.json')
    controlled_params = set(new['configuration']) - {'id', 'resolution_m', 'status'}
    if (new['bounds'] != base['bounds'] or new['configuration']['resolution_m'] != 1 or
            base['configuration']['resolution_m'] != 5 or
            any(new['configuration'][k] != base['configuration'][k] for k in controlled_params)):
        raise ValueError('Vergleich benötigt denselben 500-m-Fall und dieselben Parameter auf 1 m und 5 m')
    def source_hashes(folder):
        paths = [folder/'raw/terrain/focus_dgm1.tif', *sorted((folder/'raw/GebaeudeBauwerk').glob('*.gml'))]
        if len(paths) < 2:
            raise ValueError(f'ALKIS-Gebäudeantworten fehlen: {folder}')
        return {str(path.relative_to(folder)): digest(path) for path in paths}
    old_hashes = (source_hashes(reference) if (reference/'raw').is_dir() else read_json(reference/'rohquellen.json'))
    if source_hashes(data) != old_hashes:
        raise ValueError('Die DGM1- oder ALKIS-Originalantworten weichen vom 5-m-Datenstand ab')
    folder = data/'vergleich_5m'
    reference_copy = folder/'referenz_5m'
    fine_run, coarse_run = data/'runs/A', reference/'runs/A'
    report_1m, report_5m = [read_json(p/'summary.json') for p in [fine_run, coarse_run]]
    if not all(report.get('passed') for report in [report_1m, report_5m]):
        raise ValueError('Beide Läufe müssen die Bilanzprüfung bestanden haben')
    shutil.copytree(coarse_run, reference_copy/'runs/A')
    shutil.copytree(reference/'inputs', reference_copy/'inputs')
    write_json(reference_copy/'rohquellen.json', old_hashes)
    for name in ['case.json','preparation.json','parameter.csv']:
        shutil.copyfile(reference/name, reference_copy/name)
    if (reference/'preparation_source').is_dir():
        shutil.copytree(reference/'preparation_source', reference_copy/'preparation_source')
    name = 'maximum_water_depth_m.tif'
    fine = gdal.Open(str(fine_run/name)).ReadAsArray().astype(np.float64)
    coarse = gdal.Open(str(coarse_run/name)).ReadAsArray()
    pooled = fine.reshape(coarse.shape[0], 5, coarse.shape[1], 5).mean(axis=(1,3))
    delta = pooled - coarse
    raster(folder/'mittel_1m_auf_5m.tif', pooled, new['bounds'], 5)
    raster(folder/'differenz_1m_mittel_minus_5m.tif', delta, new['bounds'], 5)
    coarse_buildings = gdal.Open(str(reference/'inputs/gebaeude_zellen.tif')).ReadAsArray().astype(np.int8)
    fine_buildings = gdal.Open(str(data/'inputs/gebaeude_zellen.tif')).ReadAsArray().astype(np.int8)
    mask_change = fine_buildings - coarse_buildings.repeat(5, axis=0).repeat(5, axis=1)
    mask_change_raster = np.where(mask_change == 0, -9999, mask_change)
    raster(folder/'gebaeudemasken_aenderung.tif', mask_change_raster, new['bounds'], 1)
    write_street_sections(folder, new['bounds'], fine_run, coarse_run, mask_change)
    report = {'created_utc': now(), 'code_sha256': digest(Path(__file__)),
              'definition': 'Mittel der 25 lokalen zeitlichen Maxima auf 1 m minus zeitliches Maximum der passenden 5-m-Zelle',
              'map_statistics_m': {'min': float(delta.min()), 'max': float(delta.max()), 'mean': float(delta.mean())},
              'building_mask_m2': {'1m': new['building_cells'], '5m': base['building_cells'] * 25},
              'building_mask_change_m2': {'open_on_1m_only': int(np.count_nonzero(mask_change == -1)),
                                          'occupied_on_1m_only': int(np.count_nonzero(mask_change == 1))},
              'reports': {'1m': report_1m, '5m': report_5m},
              'input_max_depth_sha256': {grid: digest(path/name) for grid,path in [('1m', fine_run),('5m', coarse_run)]}}
    write_json(folder/'bericht.json', report)
    shutil.copyfile(Path(__file__), folder/'vertiefung_quellstand.py')
    print('Vergleich 1 m / 5 m hergestellt.', flush=True)


def write_street_sections(folder, bounds, fine_run, coarse_run, mask_change):
    database = ogr.GetDriverByName('GPKG').CreateDataSource(str(folder/'querschnitte.gpkg'))
    features = []
    with (folder/'querschnitte_regenende.csv').open('w', newline='') as handle:
        writer = csv.writer(handle)
        writer.writerow(['id', 'strasse', 'osm_way', 'raster_m', 'positiv_richtung', 'richtung_pos_m3_s',
                         'richtung_neg_m3_s', 'netto_m3_s', 'anzahl_zellkanten'])
        for key, label, way, start, end in STREET_SECTIONS:
            x1, y1 = start
            x2, y2 = end
            west, _, _, north = bounds
            section = ogr.CreateGeometryFromWkt(f'LINESTRING ({x1} {y1},{x2} {y2})')
            axis = 'x' if x1 == x2 else 'y'
            direction = 'Ost' if axis == 'x' else 'Süd'
            features.append((section, {'id': key, 'name': label, 'osm_way': way, 'positiv_richtung': direction}))
            for step, run in [(1, fine_run), (5, coarse_run)]:
                # qx is on the eastern cell edge, qy is on the southern cell edge.
                dataset = gdal.Open(str(run/f'q{axis}_at_rain_end.tif'))
                if dataset.GetGeoTransform() != (west, step, 0, north, 0, -step):
                    raise ValueError(f'Unexpected flow grid: {run}')
                flow = dataset.ReadAsArray()
                if axis == 'x':
                    values = flow[(north-y2)//step:(north-y1)//step, (x1-west)//step-1]
                else:
                    values = flow[(north-y1)//step-1, (x1-west)//step:(x2-west)//step]
                length = abs(x1-x2) + abs(y1-y2)
                if len(values) * step != length or not np.isfinite(values).all() or np.any(values == -9999):
                    raise ValueError(f'Invalid cells for {key} at {step} m')
                positive = values[values > 0].sum(dtype=np.float64)
                negative = values[values < 0].sum(dtype=np.float64)
                writer.writerow([key, label, way, step, direction, positive, negative, positive+negative, len(values)])
    add_layer(database, 'querschnitte', ogr.wkbLineString, features, ['id','name','osm_way','positiv_richtung'])
    x, y = GAP_SAMPLE
    west, _, _, north = bounds
    if mask_change[int(north-y), int(x-west)] == -1:
        geom = ogr.Geometry(ogr.wkbPoint)
        geom.AddPoint_2D(x, y)
        add_layer(database, 'engstelle', ogr.wkbPoint,
                  [(geom, {'id': 'E1', 'status': 'Auf 1 m freie Zelle, auf 5 m Gebäudezelle'})])
    database = None


def package(data, kind):
    required = ['marburg.qgz']
    if kind == 'suedviertel-1m':
        required += ['case.json', 'preparation.json', 'vergleich_5m/bericht.json', 'runs/A/summary.json',
                     'runs/A/v_at_rain_end.tif', 'runs/A/vdir_at_rain_end.tif', 'flow_vectors.gpkg']
    else:
        required += ['bezugsgebiet.json', 'profilherstellung.json', 'gewaesser.gpkg', 'querprofile.csv', 'durchlaesse.csv']
    for name in required:
        if not (data/name).is_file():
            raise FileNotFoundError(data/name)
    sources = []
    for path in sorted((data/'raw').rglob('*.source.json')):
        original = path.with_name(path.name.removesuffix('.source.json'))
        metadata = read_json(path)
        if digest(original) != metadata['sha256']:
            raise ValueError(f'Originalantwort geändert: {original}')
        sources.append({'file': str(original.relative_to(data)), **metadata})
    write_json(data/'sources.json', sources)
    for name in ['werkzeug.py','vertiefung.py','run_grass.sh','qgis_projekt.py','schritt.sh','runtime-einrichten.sh','modell-starten.sh',
                 'graben-lehrfall.py','abbildungen-erzeugen.py','fall.json','fall-1m.json',
                 'START.qmd','FALLBLATT.qmd','ABNAHME.qmd','herstellung.qmd',
                 'itzi-start.qmd','itzi-workflow.qmd','suedviertel-1m.qmd','muehlkanal.qmd']:
        if (HERE/name).resolve() != (data/name).resolve():
            shutil.copyfile(HERE/name, data/name)
    if (HERE/'runtime').resolve() != (data/'runtime').resolve():
        shutil.copytree(HERE/'runtime', data/'runtime', dirs_exist_ok=True)
    if (HERE/'abbildungen').resolve() != (data/'abbildungen').resolve():
        shutil.copytree(HERE/'abbildungen', data/'abbildungen', dirs_exist_ok=True)
    bootstrap = data.parent/'micromamba-2.3.3-linux-64.tar.bz2'
    if kind == 'suedviertel-1m' and bootstrap.is_file():
        shutil.copyfile(bootstrap, data/'runtime'/bootstrap.name)
    files = {str(p.relative_to(data)): digest(p) for p in sorted(data.rglob('*'))
             if p.is_file() and p.name != 'manifest.json' and p.suffix not in {'.gfs','.pyc','.partial'}
             and not p.name.endswith(('.aux.xml','.qgz~','-wal','-shm'))}
    write_json(data/'manifest.json', {'kind': kind, 'created_utc': now(), 'files': files})
    archive = data.parent/f'marburg-{kind}-v1.zip'
    temporary = archive.with_suffix('.partial')
    with zipfile.ZipFile(temporary, 'w', zipfile.ZIP_DEFLATED, compresslevel=5) as handle:
        for name in ['manifest.json', *files]:
            handle.write(data/name, f'{kind}/{name}')
    temporary.replace(archive)
    archive.with_suffix('.zip.sha256').write_text(f'{digest(archive)}  {archive.name}\n')
    print(archive, flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('step', choices=['bezug', 'profile', 'vergleich', 'paket'])
    parser.add_argument('--data', type=Path, required=True)
    parser.add_argument('--referenz-5m', type=Path)
    parser.add_argument('--art', choices=['suedviertel-1m','muehlkanal'])
    args = parser.parse_args()
    data = args.data.resolve()
    if args.step == 'bezug':
        acquire(data)
    elif args.step == 'profile':
        prepare_profiles(data)
    elif args.step == 'vergleich':
        if not args.referenz_5m:
            parser.error('vergleich requires --referenz-5m')
        compare_resolution(data, args.referenz_5m.resolve())
    else:
        if not args.art:
            parser.error('paket requires --art')
        package(data, args.art)


if __name__ == '__main__':
    main()
