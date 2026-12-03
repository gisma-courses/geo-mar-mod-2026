#!/usr/bin/python3
"""Draw the course figures from the saved model rasters and the actual INI file."""

import argparse
import configparser
from pathlib import Path

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import matplotlib.patheffects as path_effects
from matplotlib.colors import LinearSegmentedColormap, ListedColormap, Normalize
import numpy as np
from osgeo import gdal, ogr

HERE = Path(__file__).resolve().parent
WATER = LinearSegmentedColormap.from_list('water', ['#e7f4f4', '#78bbca', '#24788f', '#153851'])
TERRAIN = LinearSegmentedColormap.from_list('terrain', ['#5b7d76', '#bbc7a8', '#f4e3ba', '#9c846a'])
BUILDINGS = ListedColormap(['#d0cdc1', '#565959'])
INK = '#233945'
ORANGE = '#c95b24'


def raster(path):
    ds = gdal.Open(str(path))
    w, dx, _, n, _, dy = ds.GetGeoTransform()
    extent = (w, w + ds.RasterXSize * dx, n + ds.RasterYSize * dy, n)
    return ds.ReadAsArray(), extent


def coordinates(array, extent):
    w, e, s, n = extent
    dx, dy = (e-w)/array.shape[1], (n-s)/array.shape[0]
    return w + (np.arange(array.shape[1])+.5)*dx, n - (np.arange(array.shape[0])+.5)*dy


def draw_water(ax, depth, extent, limit, buildings=None):
    ax.set_facecolor('#f1eee8')
    hidden = (~np.isfinite(depth)) | (depth < .003)
    if buildings is not None:
        hidden |= buildings
    image = ax.imshow(np.ma.masked_where(hidden, 100*depth), extent=extent, interpolation='nearest',
                      cmap=WATER, norm=Normalize(0, limit), zorder=2)
    if buildings is not None:
        ax.imshow(np.ma.masked_where(~buildings, buildings), extent=extent, interpolation='nearest',
                  cmap=BUILDINGS, vmin=0, vmax=1, zorder=3)
    return image


def arrows(ax, folder, area, spacing, threshold=.008, buildings=None, length=5):
    speed, extent = raster(folder/'v_at_rain_end.tif')
    direction, _ = raster(folder/'vdir_at_rain_end.tif')
    x, y = coordinates(speed, extent)
    x, y = np.meshgrid(x, y)
    radians = np.deg2rad(direction)
    inside = (x > area[0]) & (x < area[1]) & (y > area[2]) & (y < area[3])
    take = np.zeros(speed.shape, dtype=bool)
    take[::spacing, ::spacing] = True
    take &= inside & np.isfinite(speed) & (speed > threshold)
    if buildings is not None:
        take &= ~buildings
    ax.quiver(x[take], y[take], length*np.cos(radians[take]), length*np.sin(radians[take]),
              angles='xy', scale_units='xy', scale=1, width=.004, color=INK, zorder=4,
              path_effects=[path_effects.withStroke(linewidth=.55, foreground='#f6f7ee')])


def basemap(ax, area):
    ax.set(xlim=area[:2], ylim=area[2:], aspect='equal', xticks=[], yticks=[])
    for spine in ax.spines.values():
        spine.set_color('#d6d5ca')


def save(fig, directory, name):
    fig.savefig(directory/f'{name}.png', dpi=175, facecolor='white')
    plt.close(fig)


def building_figure(data, directory):
    area = (483353, 483430, 5627832, 5627905)
    fig, panels = plt.subplots(1, 2, figsize=(9.0, 4.7), layout='constrained')
    for ax, grid, folder in zip(panels, [5, 1], [data/'marburg', data/'suedviertel-1m']):
        run = folder/'runs/A'
        depth, extent = raster(run/'maximum_water_depth_m.tif')
        buildings, _ = raster(folder/'inputs/gebaeude_zellen.tif')
        buildings = buildings.astype(bool)
        image = draw_water(ax, depth, extent, 15, buildings)
        arrows(ax, run, area, max(1, 4//grid), buildings=buildings, length=3.0)
        x, y = 483387.5, 5627875.5
        ax.scatter(x, y, s=27, c=ORANGE, edgecolor='white', linewidth=.8, zorder=5)
        ax.annotate('E1', (x, y), (5, 5), textcoords='offset points', color='#833713', fontsize=9, weight='bold',
                    bbox={'fc':'white','alpha':.88,'ec':'none','pad':1}, zorder=6)
        ax.plot([483357,483367],[5627836,5627836],color=INK,linewidth=2,zorder=6)
        ax.text(483362,5627837.5,'10 m',ha='center',color=INK,fontsize=8,zorder=6)
        basemap(ax, area)
        ax.set_title(f'{grid} m', loc='left', weight='bold')
    fig.colorbar(image, ax=panels, shrink=.72, label='Maximale Wassertiefe [cm]', extend='max')
    fig.suptitle('Südviertel · Oberflächenwasser an Gebäudelücke E1', fontsize=15)
    save(fig, directory, 'suedviertel-wasser-gebaeude')


def configuration_figure(data, directory):
    base = data/'marburg'
    config = configparser.ConfigParser()
    config.read(base/'runs/A/itzi.ini')
    fig = plt.figure(figsize=(10.5, 4.8), layout='constrained')
    grid = fig.add_gridspec(2, 2, width_ratios=(1.03,1), height_ratios=(1,1.65))
    code = fig.add_subplot(grid[:,0]); code.set_axis_off()
    entries = {'time':['start_time','end_time','record_step'], 'input':['dem','friction','infiltration','bctype','bcval','rain'],
               'output':['values']}
    lines = []
    for section, keys in entries.items():
        lines.append('['+section+']')
        for key in keys:
            value = config[section][key]
            if key == 'values':
                lines += ['values = water_depth,', '         water_surface_elevation,', '         qx, qy, v, vdir']
            else:
                lines.append(f'{key} = {value}')
        lines.append('')
    code.text(.04,.94,'itzi.ini · Auszug aus Fall A', transform=code.transAxes, weight='bold',color=INK,fontsize=11)
    code.text(.04,.88,'\n'.join(lines), va='top',transform=code.transAxes, family='monospace',fontsize=9.0,
              color=INK,bbox={'fc':'#eef2ee','ec':'none','pad':10})
    rain = fig.add_subplot(grid[0,1])
    rain.step([0,60,120],[40,0,0],where='post',color='#24788f',linewidth=2)
    rain.fill_between([0,60,120],[40,0,0],step='post',color='#a6d0d9',alpha=.6)
    rain.set(xlim=(0,120),ylim=(0,50),xlabel='Zeit [min]',ylabel='Regen [mm/h]',xticks=[0,60,120],yticks=[0,40])
    rain.set_title('precipitation · Regen als zwei Zeitabschnitte',loc='left',fontsize=10)
    ax = fig.add_subplot(grid[1,1])
    dem, extent = raster(base/'inputs/dem_hydraulic.tif')
    border, _ = raster(base/'inputs/boundary_type.tif')
    image = ax.imshow(dem,extent=extent,cmap=TERRAIN,interpolation='nearest')
    ax.imshow(np.ma.masked_where(border!=4, border),extent=extent,cmap=ListedColormap([ORANGE]),interpolation='nearest')
    basemap(ax,extent)
    fig.colorbar(image,ax=ax,label='Höhe [m NHN]',shrink=.82)
    ax.set_title('dem_hydraulic · orange: Randzellen mit h = 0',loc='left',fontsize=9.8)
    save(fig,directory,'itzi-konfiguration')


def ditch_figure(data, directory):
    site = data/'graben-lehrfall'
    fig, panels = plt.subplots(1,3,figsize=(11.4,3.8),layout='constrained',gridspec_kw={'width_ratios':[.95,1.15,1.15]})
    profile = panels[0]
    for variant, name, color in [('ohne','ohne Graben','#a28054'),('mit','mit Graben','#24788f')]:
        dem, extent = raster(site/variant/'inputs/dem_hydraulic.tif')
        _, y = coordinates(dem, extent)
        profile.plot(y-30,dem[:,40]-100,color=color,label=name,linewidth=2)
    profile.set(xlim=(-9,9),xlabel='Abstand zur Grabenachse [m]',ylabel='Geländehöhe relativ zu 100 m [m]')
    profile.grid(axis='y',linewidth=.5,alpha=.4)
    profile.legend(frameon=False,fontsize=8)
    profile.set_title('Gelände am Querschnitt',loc='left')
    for ax, variant in zip(panels[1:], ['ohne','mit']):
        run = site/variant/'result'
        depth, extent = raster(run/'depth_series/depth_006_m.tif')
        image=draw_water(ax,depth,extent,5)
        ax.axhline(30,color='#a77b54',linestyle='--',linewidth=.8,zorder=2.5)
        arrows(ax,run,extent,6,threshold=.006,length=3.2)
        basemap(ax,extent)
        ax.set_title(f'{variant.capitalize()} Graben · Minute 30',loc='left')
    fig.colorbar(image,ax=panels[1:], shrink=.7, label='Wassertiefe [cm]')
    fig.suptitle('Künstlicher Lehrhang · Itzï auf 1 m',fontsize=14)
    save(fig,directory,'graben-konfiguration-und-wasser')


def muehlkanal_figure(data, directory):
    place = data/'muehlkanal'
    photo,_ = raster(place/'luftbild.tif')
    ds = ogr.Open(str(place/'gewaesser.gpkg'))
    _, extent = raster(place/'luftbild.tif')
    fig,ax = plt.subplots(figsize=(5.4,6.6),layout='constrained')
    ax.imshow(np.moveaxis(photo,0,-1),extent=extent)
    for feature in ds.GetLayerByName('osm_gewaesser'):
        identity = feature.GetField('id')
        if identity not in ['224919423','224919425']:
            continue
        points = np.array(feature.GetGeometryRef().GetPoints())
        ax.plot(points[:,0],points[:,1],linestyle='--' if identity.endswith('425') else '-',linewidth=2,
                color='#ffbd60' if identity.endswith('425') else '#59e2df',
                label='Kartierter kurzer Durchlass' if identity.endswith('425') else 'Offener Mühlkanal (OSM)')
    for feature in ds.GetLayerByName('profilachsen'):
        line=feature.GetGeometryRef()
        points=np.array(line.GetPoints())
        pos=points[0]
        ax.plot(points[:,0],points[:,1],linewidth=2,color='white')
        ax.annotate(feature.GetField('id'),pos,xytext=(-4,2),textcoords='offset points',color='white',fontsize=9,weight='bold',
                    bbox={'fc':'#263a43','ec':'none','alpha':.9,'pad':2})
    basemap(ax,(483640,483950,5627750,5628205))
    ax.legend(loc='upper left',facecolor='#233945',labelcolor='white',framealpha=.95,fontsize=8)
    ax.set_title('Mühlkanal · Luftbild\nProfile und kartierter Anschluss',loc='left',fontsize=12)
    ax.text(.99,.015,'Orthofoto: HVBG · Gewässerachse: © OpenStreetMap-Mitwirkende',ha='right',va='bottom',
            transform=ax.transAxes,color='white',fontsize=7,bbox={'fc':'#233945','ec':'none','alpha':.9,'pad':2})
    save(fig,directory,'muehlkanal-luftbild-profile')


if __name__ == '__main__':
    gdal.UseExceptions()
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--data-local',type=Path,required=True)
    parser.add_argument('--output',type=Path,default=HERE/'abbildungen')
    parser.add_argument('figure',choices=['gebaeude','konfiguration','muehlkanal','graben'])
    args=parser.parse_args()
    args.output.mkdir(parents=True,exist_ok=True)
    figures={'gebaeude':building_figure,'konfiguration':configuration_figure,
             'muehlkanal':muehlkanal_figure,'graben':ditch_figure}
    figures[args.figure](args.data_local,args.output)
