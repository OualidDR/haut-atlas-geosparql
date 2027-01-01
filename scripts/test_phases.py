import unittest
import json
from rdflib import Graph, Namespace, RDF, RDFS, OWL
from shapely.geometry import shape
from prepare import transform
from prepare import geometry, feature, classes, forward, base, ROOT

def way(*xs, role=''):
    return dict(type='way', id=8, role=role, geometry=[dict(lon=-7.95+x*.001,lat=31.1) for x in xs])


class Checks(unittest.TestCase):
    def test_duplicates(self):
        from tempfile import TemporaryDirectory
        from pathlib import Path
        from prepare import run
        import contextlib, io
        with TemporaryDirectory() as directory:
            raw = Path(directory)
            for k in classes:
                rows = [way(0,1),dict(way(1,0),id=9),way(0,2)] if k == 'trails' else []
                (raw/(k+'.json')).write_text(json.dumps({'elements':rows}),encoding='utf8')
            with contextlib.redirect_stdout(io.StringIO()):
                stats = run(raw,raw/'out')
            self.assertEqual(stats['trails']['excluded'],2)

    def test_merge(self):
        g = geometry('hiking_routes',dict(members=[way(0,1),way(2,1),way(0,1)]))
        self.assertEqual(g.geom_type,'LineString')
        self.assertAlmostEqual(g.length,190.8,delta=1)

    def test_gap(self):
        g = geometry('hiking_routes',dict(members=[way(0,1),way(2,3)]))
        self.assertEqual(len(g.geoms),2)

    def test_reject(self):
        for layer,row in [('park',way(0,1)),('trails',way()),('trails',way(1,1))]:
            with self.assertRaises(ValueError):
                geometry(layer,row)

    def test_hole(self):
        def ring(offset, size, role):
            return dict(type="way",role=role,geometry=[dict(lon=-7.95+offset+x*size,lat=31.1+offset+y*size) for x,y in [(0,0),(1,0),(1,1),(0,1),(0,0)]])
        poly=geometry("park",dict(members=[ring(0,.01,"outer"),ring(.002,.003,"inner")]))
        self.assertEqual(len(poly.interiors),1)

    def test_center(self):
        row = dict(type='way',id=4,center=dict(lon=-7.9,lat=31.1))
        f = feature('huts',row,geometry('huts',row))
        self.assertAlmostEqual(f['geometry']['coordinates'][0],-7.9)

    def test_ontology(self):
        g = Graph().parse(ROOT/'rdf/ontology.ttl')
        a = Namespace(base)
        for name in classes.values():
            self.assertIn((a[name], RDFS.subClassOf, Namespace('http://www.opengis.net/ont/geosparql#').Feature),g)
        for name in ('difficulty','length','elevation','surface','connects','startsAt','endsAt','hasTrail'):
            self.assertIn((a[name], RDF.type, OWL.DatatypeProperty if name in ('difficulty','length','elevation','surface') else OWL.ObjectProperty),g)
            for prop in (RDFS.domain, RDFS.range):
                self.assertTrue(g.value(a[name],prop))

    def test_files(self):
        folder=ROOT/'data/clean'
        stats=json.loads((folder/'quality.json').read_text(encoding='utf8'))
        for key in [*classes,'wikidata']:
            rows=json.loads((folder/(key+'.geojson')).read_text(encoding='utf8'))['features']
            self.assertEqual(len(rows),len({f['id'] for f in rows}))
            self.assertEqual(len(rows),stats['wikidata'] if key=='wikidata' else stats['layers'][key]['clean'])
            for f in rows:
                g=shape(f['geometry'])
                self.assertTrue(g.is_valid and not g.is_empty)
                if 'length_m' in f['properties']:
                    self.assertAlmostEqual(transform(forward,g).length,f['properties']['length_m'],delta=.006)

if __name__=='__main__':
    unittest.main(verbosity=2)
