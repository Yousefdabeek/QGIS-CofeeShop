"""Build the Nablus pilot from a Geofabrik PBF and the supplied locality GeoJSON.
Usage: python analyze.py regional.osm.pbf locality.geojson output_folder
Requires GDAL with OSM/GPKG drivers, shapely >=2, pyproj, numpy and matplotlib.
On Windows the QGIS python-qgis-ltr.bat launcher supplies these packages.
"""
import sys, json, math, tempfile, hashlib, re, zlib, struct
from datetime import datetime, timezone
from collections import Counter
from pathlib import Path
from osgeo import ogr, osr, gdal
from pyproj import Transformer
from shapely import STRtree, make_valid, from_wkb
from shapely.geometry import shape, box, Point, MultiLineString, MultiPolygon
from shapely.ops import transform
from matplotlib import pyplot as plt
from matplotlib.collections import LineCollection, PolyCollection
from matplotlib.lines import Line2D
from matplotlib.patches import Patch

pbf, source, dest = map(Path,sys.argv[1:4])
dest.mkdir(parents=True,exist_ok=True)
target=dest/'nablus.gpkg'
if target.exists(): raise SystemExit('Choose a new output folder to protect the existing GeoPackage.')
gdal.UseExceptions()
ogr.UseExceptions()
project=Transformer.from_crs(4326,32636,always_xy=True).transform
geo=Transformer.from_crs(32636,4326,always_xy=True).transform
boundary=transform(project,shape(json.loads(source.read_text(encoding='utf-8-sig'))['features'][0]['geometry']))
if not boundary.is_valid: boundary=make_valid(boundary)
context=boundary.buffer(1500)
# Margin around context ensures small features crossing its edge can be assembled.
extent=transform(geo,context.buffer(3000)).bounds
streets={'primary','secondary','tertiary','unclassified','residential','living_street','pedestrian'}
bad_geometry=Counter()
layers={name:[] for name in ['roads','buildings','cafes','universities','osm_boundaries']}
def add(layer, geom, ident, name, kind):
    layers[layer].append((geom,ident,name or '',kind))

with tempfile.TemporaryDirectory() as tmp:
    # OSM driver default point schema puts amenity in other_tags.
    local=Path(tmp)/'subset.gpkg'
    gdal.VectorTranslate(str(local),str(pbf),format='GPKG',spatFilter=extent,layers=['points','lines','multipolygons'],options=['-gt','50000'])
    ds=ogr.Open(str(local))
    for layer_name in ['points','lines','multipolygons']:
        for feat in ds.GetLayerByName(layer_name):
            attrs=feat.items()
            amenity=attrs.get('amenity')
            if not amenity:
                match=re.search(r'"amenity"=>"([^"]+)"',attrs.get('other_tags') or '')
                amenity=match.group(1) if match else ''
            street=attrs.get('highway') in streets and layer_name=='lines'
            building=attrs.get('building') not in (None,'','no') and layer_name=='multipolygons'
            poi=amenity in ('cafe','university') and layer_name!='lines'
            admin=(attrs.get('boundary')=='administrative' and ('Nablus' in (attrs.get('name') or '') or 'نابلس' in (attrs.get('name') or '')))
            if not any((street,building,poi,admin)): continue
            if not feat.GetGeometryRef(): continue
            raw=from_wkb(bytes(feat.GetGeometryRef().ExportToWkb()),on_invalid='ignore')
            if raw is None:
                bad_geometry[layer_name]+=1
                continue
            g=transform(project,raw)
            if not g.is_valid: g=make_valid(g)
            if g.is_empty or not g.intersects(context): continue
            typ='n' if layer_name=='points' else ('w' if layer_name=='lines' or attrs.get('osm_way_id') else 'r')
            ident=typ+str(attrs.get('osm_way_id') or attrs['osm_id'])
            name=attrs.get('name')
            if poi:
                pt=g.representative_point()
                if context.covers(pt): add('cafes' if amenity=='cafe' else 'universities',pt,ident,name,amenity)
            if street or building or admin:
                clipped=g.intersection(context)
                components=list(getattr(clipped,'geoms',[clipped]))
                polygons=[p for p in components if p.geom_type=='Polygon' and p.area>0]
                lines=[p for p in components if p.geom_type=='LineString' and p.length>0]
                if street and lines: add('roads',MultiLineString(lines),ident,name,attrs['highway'])
                if building and polygons: add('buildings',MultiPolygon(polygons),ident,name,attrs['building'])
                if admin and polygons: add('osm_boundaries',MultiPolygon(polygons),ident,name,attrs.get('admin_level') or 'unknown')
    feat=None
    ds=None

ref=osr.SpatialReference()
ref.ImportFromEPSG(32636)
out=ogr.GetDriverByName('GPKG').CreateDataSource(str(target))
def write(name,typ,fields,rows):
    layer=out.CreateLayer(name,ref,typ,options=['GEOMETRY_NAME=geom'])
    for key,t in fields: layer.CreateField(ogr.FieldDefn(key,t))
    layer.StartTransaction()
    for geom,*values in rows:
        f=ogr.Feature(layer.GetLayerDefn())
        for (key,_),v in zip(fields,values): f.SetField(key,v)
        f.SetGeometry(ogr.CreateGeometryFromWkb(geom.wkb))
        layer.CreateFeature(f)
    layer.CommitTransaction()
s,i,d=ogr.OFTString,ogr.OFTInteger,ogr.OFTReal
write('boundary',ogr.wkbUnknown,[('loccode',s),('name',s)],[(boundary,'11150920','Nablus')])
for name,rows in layers.items():
    typ=ogr.wkbMultiLineString if name=='roads' else ogr.wkbPoint if name in ['cafes','universities'] else ogr.wkbMultiPolygon
    write(name,typ,[('osm_id',s),('name',s),('kind',s)],rows)
trees={n:STRtree([row[0] for row in layers[n]]) for n in ('roads','universities','cafes')}
def distance(pt,n):
    tree=trees[n]
    return pt.distance(tree.geometries[tree.nearest(pt)])
grid=[]
minx,miny,maxx,maxy=boundary.bounds
for x in range(math.floor(minx/200)*200,math.ceil(maxx/200)*200,200):
    for y in range(math.floor(miny/200)*200,math.ceil(maxy/200)*200,200):
        pt=Point(x+100,y+100)
        if not boundary.contains(pt): continue
        road,uni,cafe=(distance(pt,n) for n in trees)
        count=int(road<=100)+int(uni<=800)+int(cafe>=250)
        grid.append((box(x,y,x+200,y+200),f'{x}_{y}',road,uni,cafe,count))
write('grid',ogr.wkbPolygon,[('cell_id',s),('d_road_m',d),('d_uni_m',d),('d_cafe_m',d),('pass_count',i)],grid)
out=None

# Recover Geofabrik replication timestamp from the OSMHeader protobuf (field 32).
with pbf.open('rb') as stream:
    n=struct.unpack('>I',stream.read(4))[0]
    stream.read(n)
    packed=stream.read(4096)
    header=zlib.decompress(packed[packed.index(b'\x78\x9c'):])
    idx=header.index(b'\x80\x02')+2
    stamp=0
    for shift,byte in enumerate(header[idx:]):
        stamp|=(byte&127)<<(7*shift)
        if byte<128: break
stats={'excluded_unreadable_geometries_in_bbox':dict(bad_geometry),'pbf_sha256':hashlib.file_digest(pbf.open('rb'),'sha256').hexdigest(),'pbf_replication_utc':datetime.fromtimestamp(stamp,timezone.utc).isoformat(),'boundary_sha256':hashlib.file_digest(source.open('rb'),'sha256').hexdigest(),'crs':'EPSG:32636','area_km2':boundary.area/1e6,'counts_context':{k:len(v) for k,v in layers.items()},'counts_intersect_locality':{k:sum(boundary.intersects(r[0]) for r in v) for k,v in layers.items()},'grid_cells':len(grid),'pass_count':dict(sorted(Counter(row[-1] for row in grid).items())),'pass_road':sum(r[2]<=100 for r in grid),'pass_uni':sum(r[3]<=800 for r in grid),'pass_cafe':sum(r[4]>=250 for r in grid),'all_three_by_cafe_threshold':{str(t):sum(r[2]<=100 and r[3]<=800 and r[4]>=t for r in grid) for t in (150,250,350)},'universities':[(r[1],r[2]) for r in layers['universities']],'osm_boundaries':[(r[1],r[2],r[3]) for r in layers['osm_boundaries']]}
named_universities=[row[0] for row in layers['universities'] if row[2].strip()]
stats['all_three_named_universities_only']=sum(
    road<=100 and cafe>=250 and any(square.centroid.distance(point)<=800 for point in named_universities)
    for square,cell_id,road,uni,cafe,passes in grid
)
(dest/'metrics.json').write_text(json.dumps(stats,indent=2,ensure_ascii=False),encoding='utf-8')
print(json.dumps(stats,ensure_ascii=True))
def paths(n):
    return [list(g.coords) for row in layers[n] for g in row[0].geoms]
palette=['#e4e7e6','#d8e0de','#b3cbc3','#08795e']
for mode in ['input','screen']:
    fig,ax=plt.subplots(figsize=(10.6,7.2))
    fig.patch.set_facecolor('#faf9f6')
    ax.set_facecolor('#faf9f6')
    if mode=='screen':
        ax.add_collection(PolyCollection([list(r[0].exterior.coords) for r in grid],facecolors=[palette[r[-1]] for r in grid],edgecolors='white',linewidth=.12))
    else:
        ax.add_collection(PolyCollection([list(g.exterior.coords) for r in layers['buildings'] for g in r[0].geoms],facecolors='#bcc3bd',edgecolors='none'))
    ax.add_collection(LineCollection(paths('roads'),colors='#8c9692' if mode=='input' else '#85918a',linewidths=.37 if mode=='input' else .18))
    for p in getattr(boundary,'geoms',[boundary]):
        ax.plot(*p.exterior.xy,color='#33423c',linewidth=1)
        for hole in p.interiors: ax.plot(*hole.xy,color='#33423c',linewidth=.7)
    handles=[Line2D([],[],color='#33423c',label='Locality boundary')]
    if mode=='input':
        handles.extend([Line2D([],[],color='#8c9692',label='Street'),Patch(color='#bcc3bd',label='Building')])
    else:
        handles.extend([Patch(color=palette[j],label=str(j)+' of 3') for j in range(4)])
    for n,color,marker,label in [('cafes','#ae4b26','o','Mapped café'),('universities','#493d88','^','University feature')]:
        points=[r[0] for r in layers[n]]
        ax.scatter([p.x for p in points],[p.y for p in points],s=13 if n=='cafes' else 45,marker=marker,c=color,edgecolors='white',linewidths=.5,zorder=5)
        handles.append(Line2D([],[],marker=marker,color=color,linestyle='none',label=label))
    ax.set(xlim=(minx-350,maxx+350),ylim=(miny-300,maxy+450),aspect='equal')
    ax.set_axis_off()
    ax.text(.975,.97,'N\n↑',transform=ax.transAxes,ha='center',va='top',fontweight='bold')
    xx,yy=minx+220,miny-80
    ax.plot([xx,xx+1000],[yy,yy],color='#243b31',linewidth=3)
    ax.text(xx+500,yy+105,'1 km',fontsize=9,ha='center')
    title='Mapped cafés and university features' if mode=='input' else 'Where the three pilot criteria overlap'
    fig.text(.06,.94,title,fontsize=23,weight='bold',color='#23382f')
    sub='Selected streets and building footprints provide context.' if mode=='input' else 'Each 200 m square is classified using straight-line distances from its center.'
    fig.text(.06,.898,'Nablus, Palestine  |  '+sub,fontsize=11,color='#4a5f53')
    fig.legend(handles=handles,loc='lower center',bbox_to_anchor=(.5,.07),ncol=4 if mode=='screen' else 5,frameon=False,fontsize=9)
    fig.text(.06,.02,'© OpenStreetMap contributors (ODbL) · Geofabrik extract · UNDP-hosted Nablus locality · UTM 36N',fontsize=9,color='#485950')
    fig.subplots_adjust(left=.045,right=.955,top=.87,bottom=.19 if mode=='screen' else .15)
    fig.savefig(dest/(mode+'_map.png'),dpi=180,facecolor=fig.get_facecolor())
    plt.close(fig)


