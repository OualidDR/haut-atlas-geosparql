"""Alternative à Overpass. Entrée : extrait OSM Maroc au format .osm.pbf."""
import json
import sys
from pathlib import Path
import osmium as osm
from config import BBOX, RAW_DIR

south, west, north, east = BBOX
layers = {k: [] for k in 'huts peaks water villages trails hiking_routes park'.split()}
parks = {'national_park', 'protected_area'}


def inside(p):
    return west <= p.lon <= east and south <= p.lat <= north


def point(p):
    return dict(lon=p.lon, lat=p.lat)


def record(obj, kind, **fields):
    return dict(type=kind, id=obj.id, tags=dict(obj.tags), **fields)


def extract(path, output):
    # Premier passage sur les relations pour repérer les chemins à conserver.
    members, relations = {}, []
    for r in osm.FileProcessor(path, osm.osm.RELATION):
        if r.tags.get('route') == 'hiking':
            key = 'hiking_routes'
        elif r.tags.get('boundary') in parks:
            key = 'park'
        else:
            continue
        ways = [dict(type='way', ref=m.ref, role=m.role) for m in r.members if m.type == 'w']
        members.update({m['ref']: None for m in ways})
        relations.append((key, record(r, 'relation', members=ways)))

    proc = osm.FileProcessor(path, osm.osm.NODE | osm.osm.WAY).with_locations('sparse_mem_array')
    for obj in proc:
        t = obj.tags
        if obj.is_node():
            if not t or not inside(obj.location):
                continue
            for key, match in [('huts', t.get('tourism') == 'alpine_hut'),
                               ('peaks', t.get('natural') == 'peak'),
                               ('water', t.get('natural') == 'spring' or t.get('amenity') == 'drinking_water'),
                               ('villages', t.get('place') in ('village', 'hamlet'))]:
                if match:
                    layers[key].append(record(obj, 'node', **point(obj.location)))
            continue
        hut = t.get('tourism') == 'alpine_hut'
        park = t.get('boundary') in parks
        trail = t.get('highway') in ('path', 'footway', 'track')
        member = obj.id in members
        if not (hut or park or trail or member):
            continue
        nodes = list(obj.nodes)
        if not nodes or not all(n.location.valid() for n in nodes):
            continue
        local = any(inside(n.location) for n in nodes)
        if not local and not member:
            continue
        coords = [point(n.location) for n in nodes]
        if member:
            members[obj.id] = (local, coords)
        if local:
            if hut:
                center = {k: (min(p[k] for p in coords)+max(p[k] for p in coords))/2 for k in ('lon','lat')}
                layers['huts'].append(record(obj,'way',center=center))
            if park or trail:
                layers['park' if park else 'trails'].append(record(obj,'way',geometry=coords))
    for key, r in relations:
        if any(members[m['ref']] and members[m['ref']][0] for m in r['members']):
            for m in r['members']:
                if members[m['ref']]:
                    m['geometry'] = members[m['ref']][1]
            layers[key].append(r)
    output.mkdir(parents=True, exist_ok=True)
    for key, rows in layers.items():
        print(key, len(rows))
        (output / (key+'.json')).write_text(json.dumps({'elements':rows},ensure_ascii=False),encoding='utf8')


if __name__ == '__main__':
    extract(sys.argv[1], Path(sys.argv[2]) if len(sys.argv)>2 else RAW_DIR)
