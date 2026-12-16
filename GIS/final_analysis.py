"""Rebuild the final GIS screening from the supplied master plan and pilot GeoPackage.

Run with QGIS Python including GDAL, pyproj, Shapely 2, and matplotlib:
python final_analysis.py master_plan.gpkg nablus.gpkg NEW_OUTPUT_DIRECTORY
"""
import csv
import hashlib
import json
import sys
from collections import Counter
from pathlib import Path
from osgeo import ogr, osr
from pyproj import Transformer
from pyproj.transformer import TransformerGroup
from shapely import STRtree, from_wkb, make_valid, union_all
from shapely.geometry import MultiPolygon
from shapely.ops import transform
from matplotlib import pyplot as plt
from matplotlib.collections import LineCollection, PolyCollection
from matplotlib.lines import Line2D
from matplotlib.patches import Patch

source, pilot, dest = map(Path, sys.argv[1:4])
dest.mkdir(exist_ok=True, parents=True)
out_file = dest / "final.gpkg"
if out_file.exists():
    raise SystemExit("Choose a fresh output directory.")
ogr.UseExceptions()
accepted = {"تجاري", "تجاري محلي بأحكام خاصة", "تجاري محلي باحكام خاصة"}
for suffix in ["", " 2", " 3", " 4", " 5"]:
    accepted.add("تجاري طولي باحكام خاصة" + suffix)
    accepted.add("مركز تجاري رئيسي باحكام خاصة" + suffix)
transformer = TransformerGroup(28191, 32636, always_xy=True).transformers[0]
wgs = Transformer.from_crs(32636, 4326, always_xy=True)
source_db = ogr.Open(str(source))
pilot_db = ogr.Open(str(pilot))
plan = source_db.GetLayer(0)
source_total = plan.GetFeatureCount()
if not plan.GetSpatialRef().GetAuthorityCode(None) == "28191":
    raise ValueError("Unexpected plan CRS")
def read_geom(f):
    return from_wkb(bytes(f.GetGeometryRef().GetLinearGeometry().ExportToWkb()))
def polygons(g):
    if g.is_empty:
        return []
    if g.geom_type == "Polygon":
        return [g]
    if g.geom_type in ("GeometryCollection", "MultiPolygon"):
        return [p for part in g.geoms for p in polygons(part)]
    return []
def iter_rows(name):
    layer=pilot_db.GetLayerByName(name)
    layer.ResetReading()
    return [(read_geom(f),f.items()) for f in layer]
boundary = iter_rows("boundary")[0][0]
base = iter_rows("grid")
roads = iter_rows("roads")
cafes = iter_rows("cafes")
universities = iter_rows("universities")
named_pts = [g for g,a in universities if (a.get("name") or "").strip()]
input_count = Counter()
plan_rows = []
invalid_count = 0
plan.SetAttributeFilter("CommunityName_Arabic IN ('نابلس', 'مدينة نابلس')")
for f in plan:
    label = (f.GetField("LandUse_Arabic") or "").strip()
    ref = f.GetField("Ref_MOLG")
    year = f.GetField("ApprovalYear")
    input_count[(ref,year)] += 1
    geom = read_geom(f)
    geom = transform(transformer.transform,geom)
    if not geom.is_valid:
        invalid_count += 1
        geom = make_valid(geom)
    parts = polygons(geom.intersection(boundary))
    if not parts:
        continue
    plan_rows.append((MultiPolygon(parts),{"objectid":f.GetField("OBJECTID"),"zone_ar":label,"ref_molg":ref,"year":year,"commercial":int(label in accepted)}))
commercial = union_all([g for g,a in plan_rows if a["commercial"]])
other = union_all([g for g,a in plan_rows if not a["commercial"]])
clean = commercial.difference(other)
conflict = commercial.intersection(other)
plan_cover = commercial.union(other)
tree = STRtree([g for g,a in plan_rows])
results = []
for sq, b in base:
    p = sq.centroid
    zone_ids = tree.query(p,predicate="intersects")
    use = sorted({plan_rows[j][1]["zone_ar"] for j in zone_ids})
    com = any(z in accepted for z in use)
    noncom = any(z not in accepted for z in use)
    status = ("conflict" if noncom else "commercial") if com else ("other" if noncom else "uncovered")
    denom = sq.intersection(boundary).area
    fraction = sq.intersection(clean).area / denom
    lon,lat = wgs.transform(p.x,p.y)
    row = {"cell_id":b["cell_id"],"d_road_m":b["d_road_m"],"d_uni_m":b["d_uni_m"],"d_cafe_m":b["d_cafe_m"],"pass_count":b["pass_count"],"zone_status":status,"commercial_share":min(1.,max(0.,fraction)),"zone_ar":" | ".join(use),"qualified":int(b["pass_count"]==3 and status=="commercial"),"rank":0,"lon":lon,"lat":lat}
    results.append((sq,row))
shortlist = sorted([(g,a) for g,a in results if a["qualified"]],key=lambda item:(-item[1]["commercial_share"],item[1]["d_uni_m"],item[1]["cell_id"]))
for rank,(_,row) in enumerate(shortlist,1):
    row["rank"]=rank
for square,row in shortlist:
    hits=tree.query(square.centroid,predicate="intersects")
    row["zone_objectids"]=",".join(str(plan_rows[k][1]["objectid"]) for k in hits)
    row["edge_dist_m"]=square.centroid.distance(clean.boundary)
cols=["rank","cell_id","d_road_m","d_uni_m","d_cafe_m","commercial_share","zone_ar","lon","lat","zone_objectids","edge_dist_m"]
with (dest/"shortlist.csv").open("w",encoding="utf-8-sig",newline="") as f:
    writer=csv.DictWriter(f,cols,extrasaction="ignore")
    writer.writeheader()
    writer.writerows(a for _,a in shortlist)
attr_counter = Counter(a["zone_status"] for _,a in results)
base_counts = Counter(a["zone_status"] for _,a in results if a["pass_count"]==3)
def count_for(cafe_gap, named=False):
    count=0
    for geom,a in results:
        uni=min(p.distance(geom.centroid) for p in named_pts) if named else a["d_uni_m"]
        if a["zone_status"]=="commercial" and a["d_road_m"]<=100 and uni<=800 and a["d_cafe_m"]>=cafe_gap:
            count+=1
    return count
metrics={"source_sha256":hashlib.file_digest(source.open("rb"),"sha256").hexdigest(),"master_plan_features":source_total,"selected_plans":{f"{r}_{y}":v for (r,y),v in input_count.items()},"selected_invalid_repaired":invalid_count,"clipped_features":len(plan_rows),"clipped_commercial_features":sum(a["commercial"] for _,a in plan_rows),"source_crs":28191,"analysis_crs":32636,"transform":transformer.description,"transform_accuracy_m":transformer.accuracy,"accepted_labels_ar":sorted(accepted),"distinct_local_uses":sorted({a["zone_ar"] for _,a in plan_rows}),"area_km2":{"locality":boundary.area/1e6,"plan_union":plan_cover.area/1e6,"exclusive_commercial":clean.area/1e6,"commercial_other_overlap":conflict.area/1e6},"plan_coverage_pct":100*plan_cover.area/boundary.area,"candidate_grid_cells":len(results),"base_qualifying":sum(base_counts.values()),"center_status_all":dict(attr_counter),"center_status_base":dict(base_counts),"final_count":len(shortlist),"base_any_exclusive_commercial_area":sum(a["pass_count"]==3 and a["commercial_share"]>0.0000001 for _,a in results),"base_majority_commercial":sum(a["pass_count"]==3 and a["commercial_share"]>=.5 for _,a in results),"final_majority_commercial":sum(a["commercial_share"]>=.5 for _,a in shortlist),"final_cafe_gap_sensitivity":{str(t):count_for(t) for t in [150,250,350]},"final_named_campuses_only":count_for(250,True),"final_named_and_350":count_for(350,True),"top3":[a for _,a in shortlist[:3]]}
(dest/"final_metrics.json").write_text(json.dumps(metrics,indent=2,ensure_ascii=False),encoding="utf-8")
print(json.dumps(metrics,ensure_ascii=True),flush=True)

output=ogr.GetDriverByName("GPKG").CreateDataSource(str(out_file))
srs=osr.SpatialReference()
srs.ImportFromEPSG(32636)
S,I,R=ogr.OFTString,ogr.OFTInteger,ogr.OFTReal
def write_layer(name,gtype,field_types,features):
    layer=output.CreateLayer(name,srs,gtype,options=["GEOMETRY_NAME=geom"])
    for field,t in field_types:
        layer.CreateField(ogr.FieldDefn(field,t))
    layer.StartTransaction()
    for geom,attrs in features:
        feature=ogr.Feature(layer.GetLayerDefn())
        for field,_ in field_types:
            feature.SetField(field,attrs[field])
        feature.SetGeometry(ogr.CreateGeometryFromWkb(geom.wkb))
        layer.CreateFeature(feature)
    layer.CommitTransaction()

fields=[("cell_id",S),("d_road_m",R),("d_uni_m",R),("d_cafe_m",R),("pass_count",I),("zone_status",S),("commercial_share",R),("zone_ar",S),("qualified",I),("rank",I),("lon",R),("lat",R)]
write_layer("final_grid",ogr.wkbPolygon,fields,results)
write_layer("shortlist",ogr.wkbPolygon,fields,shortlist)
write_layer("study_plan",ogr.wkbMultiPolygon,[("objectid",I),("zone_ar",S),("ref_molg",S),("year",S),("commercial",I)],plan_rows)
write_layer("boundary",ogr.wkbUnknown,[("name",S)],[(boundary,{"name":"Nablus"})])
for name,rows,typ in [("roads",roads,ogr.wkbMultiLineString),("cafes",cafes,ogr.wkbPoint),("universities",universities,ogr.wkbPoint)]:
    write_layer(name,typ,[("osm_id",S),("name",S),("kind",S)],rows)
output=None

# Keep polygon holes visible by using a compound Matplotlib path.
from matplotlib.path import Path as MapPath
from matplotlib.patches import PathPatch
from shapely.geometry.polygon import orient
def poly_patch(ax,g,color,**kwargs):
    pathlist=[]
    for part in polygons(g):
        p=orient(part,sign=1.)
        for ring in [p.exterior,*p.interiors]:
            coords=list(ring.coords)
            pathlist.append(MapPath(coords,[MapPath.MOVETO]+[MapPath.LINETO]*(len(coords)-2)+[MapPath.CLOSEPOLY]))
    if pathlist:
        ax.add_patch(PathPatch(MapPath.make_compound_path(*pathlist),facecolor=color,edgecolor="none",**kwargs))
def make_map(name,title,sub):
    fig,ax=plt.subplots(figsize=(11.7,7.0),facecolor="#faf9f5")
    ax.set_facecolor("#faf9f5")
    short=name=="shortlist_map"
    poly_patch(ax,boundary,"#eae8df")
    poly_patch(ax,plan_cover,"#e5ece4")
    poly_patch(ax,clean,"#f3bd65")
    if not short:
        poly_patch(ax,conflict,"#bb4948")
    if short:
        for square,a in results:
            if a["pass_count"]==3:
                poly_patch(ax,square.intersection(boundary),"#bed8e2",alpha=.85)
        for square,a in shortlist:
            poly_patch(ax,square.intersection(boundary),"#007866",alpha=.9)
            ax.scatter(square.centroid.x,square.centroid.y,s=6,c="#f8f7ed",zorder=3)
    ax.add_collection(LineCollection([list(line.coords) for g,a in roads for line in g.geoms],colors="#67746d",linewidths=.2,alpha=.5))
    for p in polygons(boundary):
        for ring in [p.exterior,*p.interiors]: ax.plot(*ring.xy,color="#424b46",linewidth=.75)
    if short:
        for g,a in universities:
            ax.scatter(g.x,g.y,marker="^",c="#4c477c",s=35,edgecolors="#ffffff",linewidths=.45,zorder=4)
        for j,(g,a) in enumerate(shortlist[:3]):
            ax.annotate(str(a["rank"]),xy=(g.centroid.x,g.centroid.y),xytext=[(17,17),(-21,20),(-20,-19)][j],textcoords="offset points",ha="center",va="center",fontsize=9,weight="bold",color="#ffffff",bbox=dict(boxstyle="circle,pad=.26",fc="#183d35",ec="white",lw=.8),arrowprops=dict(arrowstyle="-",lw=.9,color="#183d35"),zorder=6)
    x0,y0,x1,y1=boundary.bounds
    ax.set(xlim=(x0-260,x1+260),ylim=(y0-250,y1+300),aspect="equal")
    ax.axis("off")
    ax.text(.98,.94,"N\n↑",transform=ax.transAxes,ha="center",weight="bold",color="#233e34")
    ax.plot([x0+200,x0+1200],[y0+60,y0+60],lw=3,color="#233e34")
    ax.text(x0+700,y0+190,"1 km",ha="center",fontsize=9)
    handles=[Patch(color="#f3bd65",label="Exclusively commercial area")]
    if short:
        handles.extend([Patch(color="#bed8e2",label="Distance screen only"),Patch(color="#007866",label="Shortlisted cell"),Line2D([],[],marker="^",ls="",color="#4c477c",label="University feature")])
    else:
        handles.extend([Patch(color="#bb4948",label="Commercial + other overlap"),Patch(color="#e5ece4",label="Other mapped plan area"),Patch(color="#eae8df",label="Outside selected plans")])
    fig.legend(handles=handles,loc="lower center",bbox_to_anchor=(.5,.07),frameon=False,ncol=4,fontsize=9)
    fig.text(.05,.94,title,ha="left",fontsize=23,weight="bold",color="#163a2e")
    fig.text(.05,.895,sub,ha="left",fontsize=11,color="#466053")
    fig.text(.05,.03,"GeoMOLG supplied plan, N019 (2013) and N001 (2023) · © OpenStreetMap contributors (ODbL) · UNDP-hosted locality · UTM 36N",fontsize=9,color="#46594f")
    fig.subplots_adjust(left=.05,right=.95,bottom=.16,top=.87)
    fig.savefig(dest/(name+".png"),dpi=190)
    plt.close(fig)
make_map("zoning_map","Where the Nablus plan designates commercial land","Gold shows commercial designations after removing areas that also carry a noncommercial use.")
make_map("shortlist_map","Coffee-shop field-check shortlist",f"{len(shortlist)} of {metrics['base_qualifying']} distance-screened centers pass the additional plan test. The numbered marker identifies the field-check cell.")

if shortlist:
    square,row=shortlist[0]
    p=square.centroid
    fig,ax=plt.subplots(figsize=(9.3,6.8),facecolor="#faf9f5")
    view=p.buffer(240).envelope
    ax.set_facecolor("#f6f3ec")
    poly_patch(ax,plan_cover.intersection(view),"#e5ece4")
    poly_patch(ax,clean.intersection(view),"#e8b361")
    poly_patch(ax,conflict.intersection(view),"#c87972")
    near_roads=[line for g,a in roads if g.intersects(view) for line in g.geoms]
    ax.add_collection(LineCollection([list(x.coords) for x in near_roads],colors="#616d69",linewidths=1.2))
    ax.plot(*square.exterior.xy,color="#127b68",lw=2.7,ls="--")
    ax.scatter(p.x,p.y,s=55,color="#183f34",edgecolor="white",zorder=5)
    ax.annotate("Screened center",xy=(p.x,p.y),xytext=(15,20),textcoords="offset points",weight="bold",fontsize=10,bbox={"boxstyle":"round,pad=.26","facecolor":"white","edgecolor":"none"},arrowprops={"arrowstyle":"-","color":"#183f34"})
    ax.set(xlim=(p.x-220,p.x+220),ylim=(p.y-155,p.y+155),aspect="equal")
    ax.axis("off")
    ax.text(.97,.91,"N\n↑",transform=ax.transAxes,ha="center",weight="bold")
    ax.plot([p.x-208,p.x-158],[p.y-140,p.y-140],lw=3,color="#183f34")
    ax.text(p.x-183,p.y-133,"50 m",ha="center",fontsize=9)
    fig.text(.05,.94,"A narrow commercial strip crosses the candidate cell",fontsize=20,weight="bold",color="#183f34")
    fig.text(.05,.885,f"Cell {row['cell_id']}  ·  {row['commercial_share']:.1%} exclusive commercial coverage  ·  center {row['edge_dist_m']:.1f} m from its edge",fontsize=11,color="#405448")
    handles=[Line2D([],[],color="#127b68",ls="--",lw=2,label="200 m cell"),Patch(color="#e8b361",label="Exclusively commercial"),Patch(color="#e5ece4",label="Other plan area"),Line2D([],[],color="#616d69",label="OSM street")]
    fig.legend(handles=handles,loc="lower center",bbox_to_anchor=(.5,.065),frameon=False,ncol=4,fontsize=9)
    fig.text(.05,.035,"GeoMOLG supplied master plan · © OpenStreetMap contributors (ODbL) · EPSG:32636 · Schematic field-check location",fontsize=9,color="#46594f")
    fig.subplots_adjust(left=.05,right=.95,bottom=.16,top=.84)
    fig.savefig(dest/"candidate_detail.png",dpi=190)
    plt.close(fig)
