"""Phase 2. Lecture du JSON Overpass, calculs UTM et export GeoJSON CRS84."""
import argparse
import json
import math
import re
from pathlib import Path

from pyproj import Transformer
from shapely import from_wkt, normalize, make_valid
from shapely.geometry import Point, LineString, Polygon, mapping
from shapely.ops import linemerge, unary_union
import shapely
from shapely.errors import GEOSException
from config import RAW_DIR, ROOT

forward = Transformer.from_crs(4326, 32629, always_xy=True).transform
reverse = Transformer.from_crs(32629, 4326, always_xy=True).transform
classes = dict(trails='Trail', hiking_routes='Route', huts='Hut', water='WaterSource',
               peaks='Peak', villages='Village', park='ProtectedArea')
base = 'http://example.org/atlas/'


def transform(fn, geom):
    return shapely.transform(geom, fn, interleaved=False)


def xy(p):
    x, y = float(p['lon']), float(p['lat'])
    if not (-180 <= x <= 180 and -80 <= y <= 84):
        raise ValueError('coordonnées hors domaine UTM')
    return x, y


def merge(lines):
    if not lines:
        raise ValueError('aucun segment')
    network = unary_union(lines)
    return network if network.geom_type == 'LineString' else linemerge(network)


def area(parts):
    rings = merge(parts)
    polygons = []
    for ring in getattr(rings, 'geoms', [rings]):
        if not ring.is_closed:
            raise ValueError('limite ouverte')
        poly = make_valid(Polygon(ring))
        if poly.geom_type not in ('Polygon', 'MultiPolygon'):
            raise ValueError('anneau invalide')
        polygons.append(poly)
    return unary_union(polygons)


def geometry(layer, row):
    if layer not in ('trails', 'hiking_routes', 'park'):
        return transform(forward, Point(xy(row.get('center', row))))
    outer, inner = [], []
    for m in row.get('members', [row]):
        if m['type'] != 'way':
            continue
        coords = [xy(p) for p in m['geometry']]
        if len(coords) < 2:
            raise ValueError('segment incomplet')
        line = transform(forward, LineString(coords))
        if not line.length:
            raise ValueError('longueur nulle')
        (inner if layer == 'park' and m.get('role') == 'inner' else outer).append(line)
    if layer != 'park':
        return merge(outer)
    boundary = area(outer)
    return boundary.difference(area(inner)) if inner else boundary


def number(value):
    m = re.fullmatch(r'\s*([+-]?\d+(?:[.,]\d+)?)\s*m?\s*', str(value))
    return float(m[1].replace(',', '.')) if m else None


def feature(layer, row, g):
    if g.is_empty or not g.is_valid or not all(map(math.isfinite, g.bounds)):
        raise ValueError('géométrie vide ou invalide')
    tags = row.get('tags', {})
    uid = f"{row['type']}/{row['id']}"
    uri = base + classes[layer].lower() + '/' + uid
    props = {k:tags.get(k) for k in ('name','sac_scale','surface','wikidata','highway','ref')}
    props.update(osm_id=row['id'], osm_type=row['type'], elevation_m=number(tags.get('ele')),
                 uri=uri, atlas_class=classes[layer])
    if layer in ('trails','hiking_routes'):
        props.update(length_m=round(g.length, 2), parts=len(getattr(g, 'geoms', [g])))
    if layer == 'hiking_routes':
        props['way_ids'] = ','.join(str(m['ref']) for m in row['members'] if m['type']=='way')
    return dict(type='Feature', id=uri, properties=props, geometry=mapping(transform(reverse, g)))


def save(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, allow_nan=False, indent=2),encoding='utf8')


def run(raw, out):
    out.mkdir(parents=True, exist_ok=True)
    summary, rejected = {}, []
    wd = {}
    source = raw/'wikidata_entities.json'
    if source.exists():
        for b in json.loads(source.read_text(encoding='utf8'))['results']['bindings']:
            q = b['item']['value'].split('/')[-1]
            p = from_wkt(b['coord']['value'])
            if p.geom_type != 'Point' or p.is_empty:
                continue
            wd[q] = dict(type='Feature', id=q, geometry=mapping(p), properties=dict(
                wikidata=q, name=b['itemLabel']['value'], kind=b['typeLabel']['value'],
                elevation_m=number(b.get('altitude',{}).get('value'))))
    save(out/'wikidata.geojson',dict(type='FeatureCollection',features=list(wd.values())))
    for layer in classes:
        data = json.loads((raw/(layer+'.json')).read_text(encoding='utf8'))
        if data.get('remark'):
            raise RuntimeError(data['remark'])
        rows, features, ids, seen = data['elements'], [], set(), set()
        for row in rows:
            try:
                g = geometry(layer,row)
                f = feature(layer,row,g)
                p = f['properties']
                signature = (normalize(g).wkb, *(p[k] for k in ('name','sac_scale','surface','wikidata','ref','highway','elevation_m')))
                if f['id'] in ids or signature in seen:
                    raise ValueError('doublon')
                ids.add(f['id'])
                seen.add(signature)
                if p['wikidata'] in wd:
                    w = wd[p['wikidata']]['properties']
                    p.update(wd_name=w['name'], wd_elevation_m=w['elevation_m'])
                features.append(f)
            except (KeyError, TypeError, ValueError, GEOSException) as err:
                rejected.append(dict(layer=layer,id=row.get('id'),reason=str(err)))
        save(out/(layer+'.geojson'), dict(type='FeatureCollection', features=features))
        summary[layer] = dict(raw=len(rows),clean=len(features),excluded=len(rows)-len(features))
    save(out/'quality.json',dict(layers=summary,wikidata=len(wd),excluded=rejected))
    print(json.dumps(summary,indent=2))
    return summary


if __name__ == '__main__':
    cli = argparse.ArgumentParser()
    cli.add_argument('--raw',type=Path,default=RAW_DIR)
    cli.add_argument('--out',type=Path,default=ROOT/'data'/'clean')
    args = cli.parse_args()
    run(args.raw,args.out)
