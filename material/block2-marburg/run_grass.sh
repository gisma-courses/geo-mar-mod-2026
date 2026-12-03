#!/usr/bin/env bash
# Explicit GRASS/Itzi execution; adapted from the Burgwald pilot workflow.
set -euo pipefail
inputs=$1
itzi=$2
scenario=$3
rain_rate=$4
coordinates=$5
rain_end=$6
for name in dem_hydraulic mask manning initial_depth boundary_type; do
  r.in.gdal --quiet input="$inputs/$name.tif" output="$name"
done
if [[ -f "$inputs/boundary_value.tif" ]]; then
  r.in.gdal --quiet input="$inputs/boundary_value.tif" output=boundary_value
fi
r.in.gdal --quiet input="$inputs/infiltration_$scenario.tif" output=infiltration
g.region raster=dem_hydraulic
r.mask --quiet raster=mask
r.mapcalc --quiet expression="rain_wet = double($rain_rate)"
r.mapcalc --quiet expression="rain_dry = double(0)"
for name in rain_wet rain_dry; do
  r.out.gdal -cm --quiet input="$name" output="$name.tif" type=Float64 nodata=-9999 createopt=COMPRESS=DEFLATE
done
t.create --quiet output=precipitation type=strds temporaltype=absolute title="Lehrregen" description="Explicit synthetic classroom input"
t.register --quiet type=raster input=precipitation separator=pipe file=register.txt
t.rast.list input=precipitation columns=name,start_time,end_time > forcing_used.txt
"$itzi" run -q itzi.ini
r.out.gdal -cm --quiet input=marburg_water_depth_max output=maximum_water_depth_m.tif type=Float32 nodata=-9999 createopt=COMPRESS=DEFLATE
t.rast.list -u input=marburg_water_surface_elevation columns=name,start_time order=start_time separator=pipe > depth_maps.txt
printf 'time,x,y,category,depth_m\n' > point_depths.csv
mkdir -p depth_series
printf 'start_utc,raster\n' > depth_series/index.csv
frame=0
while IFS='|' read -r map time; do
  r.mapcalc --quiet --overwrite expression="depth_export = max(double($map) - dem_hydraulic, 0)"
  printf -v filename 'depth_%03d_m.tif' "$frame"
  r.out.gdal -cm --quiet input=depth_export output="depth_series/$filename" type=Float64 nodata=-9999 createopt=COMPRESS=DEFLATE
  printf '%s,%s\n' "$time" "$filename" >> depth_series/index.csv
  ((frame+=1))
  r.what --quiet map=depth_export coordinates="$coordinates" separator=comma null_value=nan | while IFS= read -r row; do
    printf '%s,%s\n' "$time" "$row" >> point_depths.csv
  done
done < depth_maps.txt
r.out.gdal -cm --quiet input=depth_export output=final_depth_m.tif type=Float64 nodata=-9999 createopt=COMPRESS=DEFLATE
r.out.gdal -cm --quiet input=marburg_v_max output=maximum_speed_m_s.tif type=Float32 nodata=-9999 createopt=COMPRESS=DEFLATE
for variable in qx qy v vdir; do
  t.rast.list -u input="marburg_$variable" columns=name,start_time order=start_time separator=pipe > "${variable}_maps.txt"
  map=$(awk -F '|' -v stamp="$rain_end" '$2 == stamp {print $1}' "${variable}_maps.txt")
  if [[ -z "$map" ]]; then
    echo "Missing $variable at rain end $rain_end" >&2
    exit 1
  fi
  r.mapcalc --quiet --overwrite expression="flow_export = if(isnull($map), 0, double($map))"
  r.out.gdal -cm --quiet input=flow_export output="${variable}_at_rain_end.tif" type=Float64 nodata=-9999 createopt=COMPRESS=DEFLATE
done
