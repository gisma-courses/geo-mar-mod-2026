#!/usr/bin/python3
"""Write the actual teaching project with relative paths. No GUI is required."""

import argparse
import gc
import json
import os
import math
from pathlib import Path
from osgeo import gdal,ogr,osr

os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
from qgis.core import (Qgis,QgsApplication,QgsProject,QgsRasterLayer,QgsVectorLayer,
    QgsFillSymbol,QgsLineSymbol,QgsMarkerSymbol,QgsRasterShader,QgsColorRampShader,QgsSymbolLayer,QgsProperty,
    QgsSingleBandPseudoColorRenderer,QgsReferencedRectangle,QgsCoordinateReferenceSystem,QgsRectangle,
    QgsPalLayerSettings,QgsVectorLayerSimpleLabeling)
from qgis.PyQt.QtGui import QColor


def build(data):
    survey = (data/'gewaesser.gpkg').is_file()
    config = json.loads((data/('bezugsgebiet.json' if survey else 'case.json')).read_text())
    step = config.get('configuration', {}).get('resolution_m', 1)
    comparison = (data/'vergleich_5m/bericht.json').is_file()
    project=QgsProject.instance()
    project.setCrs(QgsCoordinateReferenceSystem('EPSG:25832'))
    project.setFilePathStorage(Qgis.FilePathType.Relative)
    project.setTitle('Block 2: Mühlkanal – Gewässer und Querprofile' if survey else
                     f'Block 2: Südviertel – idealisiertes Oberflächenexperiment auf {step} m')
    root=project.layerTreeRoot()
    result=root.addGroup('04 Simulationsergebnisse – erst nach der Hypothese einblenden')
    inputs=root.addGroup('03 Modelleingaben – Annahmen im Fallblatt')
    geometry=root.addGroup('02 Abgrenzung und fachliche Referenzen')
    maps=root.addGroup('01 Orientierung – Originaldaten')

    def raster(path,name,group,mode=None):
        layer=QgsRasterLayer(str(data/path),name)
        if not layer.isValid():raise ValueError(f'Invalid raster: {path}')
        if mode:
            shader=QgsRasterShader()
            ramp=QgsColorRampShader()
            ramp.setColorRampType(QgsColorRampShader.Interpolated)
            if mode == 'building_diff':
                ramp.setColorRampType(QgsColorRampShader.Exact)
                colours = [(-1,'#148058','Auf 1 m frei'), (1,'#9b4a1f','Auf 1 m Gebäude')]
            elif mode == 'difference':
                colours = [(-.1,'#2166ac','−0,1 m'), (0,'transparent','0 m'), (.1,'#b35806','+0,1 m')]
            else:
                colours = [(0,'transparent','0 m'), (.05,'#b6dce9','0,05 m'), (.2,'#398eb6','0,2 m'), (.5,'#16466c','0,5 m')]
            ramp.setColorRampItemList([
                QgsColorRampShader.ColorRampItem(value,QColor(255,255,255,0) if colour=='transparent' else QColor(colour),label)
                for value,colour,label in colours
            ])
            shader.setRasterShaderFunction(ramp)
            layer.setRenderer(QgsSingleBandPseudoColorRenderer(layer.dataProvider(),1,shader))
        project.addMapLayer(layer,False)
        return group.addLayer(layer)

    def vector(name,label,group,colour,filename='referenz.gpkg',arrows=False):
        layer=QgsVectorLayer(str(data/filename)+'|layername='+name,label,'ogr')
        if not layer.isValid():raise ValueError(f'Invalid vector: {name}')
        if layer.geometryType()==Qgis.GeometryType.Point:
            symbol=QgsMarkerSymbol.createSimple({'name':'circle','color':colour,'size':'2'})
            if arrows:
                symbol=QgsMarkerSymbol.createSimple({'name':'arrow','color':colour,'size':'2'})
                symbol.symbolLayer(0).setDataDefinedProperty(QgsSymbolLayer.PropertyAngle,QgsProperty.fromField('rotation'))
        elif layer.geometryType()==Qgis.GeometryType.Line:
            symbol=QgsLineSymbol.createSimple({'line_color':colour,'line_width':'.55'})
        else:
            symbol=QgsFillSymbol.createSimple({'color':'255,255,255,0','outline_color':colour,'outline_width':'.4'})
        layer.renderer().setSymbol(symbol)
        if name in {'profilachsen','querschnitte','engstelle'}:
            labels=QgsPalLayerSettings()
            labels.fieldName='id'
            layer.setLabeling(QgsVectorLayerSimpleLabeling(labels))
            layer.setLabelsEnabled(True)
        meta=layer.metadata()
        meta.setAbstract('Quellen und Aufbereitung stehen im mitgelieferten Kursmaterial und in sources.json.')
        layer.setMetadata(meta)
        project.addMapLayer(layer,False)
        return group.insertLayer(0, layer) if arrows else group.addLayer(layer)

    def finish(margin):
        w,s,e,n=config['bounds']
        project.viewSettings().setDefaultViewExtent(QgsReferencedRectangle(QgsRectangle(w-margin,s-margin,e+margin,n+margin),project.crs()))
        if not project.write(str(data/'marburg.qgz')):
            raise RuntimeError('QGIS project could not be saved')
        project.clear()

    if survey:
        root.removeChildNode(result)
        root.removeChildNode(inputs)
        geometry.setName('Gewässer, Bauwerke und Querprofile')
        maps.setName('DGM1 und Orthofoto')
        raster('luftbild.tif','HVBG-Orthofoto (0,5 m Ausgaberaster)',maps)
        raster('raw/terrain/fokus_dgm1.tif','HVBG DGM1 · 1 m',maps)
        database=ogr.Open(str(data/'gewaesser.gpkg'))
        names=[layer.GetName() for layer in database]
        database=None
        layers = [
            ('gepruefte_hoehenkorrekturen','Eigene geprüfte Höhenkorrekturen (leer)','#a01e3c'),
            ('profilachsen','Drei Querprofile am Mühlkanal','#e10082'),
            ('profilpunkte','DGM-Höhen der Profilpunkte','#e10082'),
            ('durchlass_endpunkte','Kartierte Endpunkte von Durchlasskandidaten','#b04425'),
            ('osm_gewaesser','Gewässer und Durchlasshinweise · © OpenStreetMap-Mitwirkende','#148058'),
            ('atkis_gewaesserbauwerke','ATKIS Gewässerbauwerke','#b04425'),
            ('atkis_achsen','ATKIS Gewässerachsen','#204fbb'),
            ('atkis_gewaesserflaechen','ATKIS Gewässerflächen','#204fbb'),
            ('atkis_verkehrsbauwerke','ATKIS Verkehrsbauwerke','#a06421'),
            ('kartiergebiet','Bezugsgebiet','#c65d22'),
        ]
        for prefix, label, colour in layers:
            for name in names:
                if name == prefix or name.startswith(prefix+'_'):
                    suffix = name.removeprefix(prefix).removeprefix('_')
                    vector(name, label + (f' ({suffix})' if suffix else ''), geometry, colour, 'gewaesser.gpkg')
                    if name == 'profilpunkte':
                        geometry.children()[-1].setItemVisibilityChecked(False)
        finish(25)
        return

    vector('auswertungsorte','P1–P3: schematische Auswertungsorte auf dem jeweiligen Raster',geometry,'#ba4a18')
    vector('massnahme','B: fiktive Entsiegelungsfläche; Gebäude ausgeschlossen',geometry,'#ce731b')
    vector('modellgebiet','Modellrand: idealisierte freie Drainage, h=0 auf Randzellen',geometry,'#a23737')
    vector('datenabdeckung','Datenabdeckung Fokus: 1 km²',geometry,'#617c8a')
    vector('gebaeude','Amtliche Gebäudegrundrisse',geometry,'#4e5864')
    vector('nutzung','Amtliche Nutzung; im ersten Lauf keine automatische Parametrisierung',geometry,'#709070')
    vector('stadtgebiet','Amtliche Gemeinde Marburg; kein Modellrand',geometry,'#3f596b')
    raster('luftbild.tif','HVBG-Orthofoto: WMS-Ausschnitt, 1 m Ausgaberaster',maps)
    if (data/'raw/terrain/city_overview_wcs5m.tif').exists():
        raster('raw/terrain/city_overview_wcs5m.tif','Stadtüberblick: DGM-WCS, serverseitig 5 m',maps)
    raster('inputs/massnahme_zellen.tif','Maßnahmenzellen für Variante B',inputs)
    raster('inputs/infiltration_B.tif','B: angenommene Versickerung in mm/h',inputs)
    raster('inputs/infiltration_A.tif','A: angenommene Versickerung in mm/h',inputs)
    raster('inputs/manning.tif','Konstante Manning-Rauheit: Lehrannahme',inputs)
    raster('inputs/dem_hydraulic.tif','Hydraulisches Gelände: DGM + fiktive Gebäudebarrieren',inputs)
    raster(f'inputs/dgm_{step}m.tif',f'Arbeits-DGM · {step} m',inputs)
    raster('inputs/gebaeude_zellen.tif',f'Gebäudemaske · {step} m',inputs)
    if comparison:
        ref='vergleich_5m/referenz_5m'
        raster('vergleich_5m/gebaeudemasken_aenderung.tif','Wo sich die Gebäudemasken unterscheiden',inputs,'building_diff')
        raster(f'{ref}/inputs/gebaeude_zellen.tif','Gebäudemaske · 5 m zum Vergleich',inputs)
        raster(f'{ref}/inputs/dgm_5m.tif','Arbeits-DGM · 5 m zum Vergleich',inputs)
        raster(f'{ref}/runs/A/maximum_water_depth_m.tif','A · 5 m · maximale Wassertiefe [m]',result,'depth').setItemVisibilityChecked(False)
        raster('vergleich_5m/differenz_1m_mittel_minus_5m.tif','A · 1 m gemittelt minus 5 m [m]',result,'difference').setItemVisibilityChecked(False)
        vector('querschnitte','Drei gemeinsame Fließquerschnitte',geometry,'#e10082','vergleich_5m/querschnitte.gpkg')
        sections = ogr.Open(str(data/'vergleich_5m/querschnitte.gpkg'))
        if sections.GetLayerByName('engstelle') is not None:
            vector('engstelle','E1: Gebäudelücke im Rastervergleich',geometry,'#008966','vergleich_5m/querschnitte.gpkg')
    for scenario in ['A','B']:
        if (data/f'runs/{scenario}/maximum_water_depth_m.tif').exists():
            raster(f'runs/{scenario}/maximum_water_depth_m.tif',f'{scenario} · {step} m · maximale Wassertiefe [m]',result,'depth')
    flow_file=data/'flow_vectors.gpkg'
    if flow_file.exists():flow_file.unlink()
    flow=ogr.GetDriverByName('GPKG').CreateDataSource(str(flow_file))
    srs=osr.SpatialReference();srs.ImportFromEPSG(25832)
    flow_sources = [(scenario, data/f'runs/{scenario}', step) for scenario in ['A','B']]
    if comparison:
        flow_sources.append(('referenz', data/'vergleich_5m/referenz_5m/runs/A', 5))
    for scenario, folder, spacing in flow_sources:
        path=folder/'v_at_rain_end.tif'
        if not path.exists():continue
        speed=gdal.Open(str(path));direction=gdal.Open(str(folder/'vdir_at_rain_end.tif'))
        values=speed.ReadAsArray();angles=direction.ReadAsArray();gt=speed.GetGeoTransform()
        layer=flow.CreateLayer('flow_'+scenario,srs,ogr.wkbPoint)
        for field in ['speed_m_s','direction_deg','rotation']:layer.CreateField(ogr.FieldDefn(field,ogr.OFTReal))
        stride=max(1, 10//spacing)
        for row in range(0,values.shape[0],stride):
            for col in range(0,values.shape[1],stride):
                if not math.isfinite(float(values[row,col])) or values[row,col]<=.001:continue
                point=ogr.Geometry(ogr.wkbPoint);point.AddPoint_2D(gt[0]+(col+.5)*gt[1],gt[3]+(row+.5)*gt[5])
                f=ogr.Feature(layer.GetLayerDefn());f.SetGeometry(point)
                f['speed_m_s']=float(values[row,col]);f['direction_deg']=float(angles[row,col]);f['rotation']=float((90-angles[row,col])%360)
                layer.CreateFeature(f)
    flow=None
    for scenario, folder, spacing in flow_sources:
        if (folder/'v_at_rain_end.tif').exists():
            label = 'A' if scenario == 'referenz' else scenario
            node=vector('flow_'+scenario,f'{label} · {spacing} m · Fließrichtung am Regenende',result,'#254f70','flow_vectors.gpkg',True)
            if scenario=='referenz':
                node.setItemVisibilityChecked(False)
    if (data/'runs/difference_max_depth_B_minus_A_m.tif').exists():
        raster('runs/difference_max_depth_B_minus_A_m.tif','Differenz max. Wassertiefe B − A [m]',result,'difference')
    result.setItemVisibilityChecked(False)
    inputs.setItemVisibilityChecked(False)
    finish(100)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--data',type=Path,required=True)
    args=parser.parse_args()
    app=QgsApplication([],False)
    app.initQgis()
    build(args.data.resolve())
    gc.collect()
    app.exitQgis()
    print('QGIS-Projekt gespeichert.')
