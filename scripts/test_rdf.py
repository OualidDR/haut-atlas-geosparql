"""Tests de la phase 4. Usage : python scripts/test_rdf.py"""
import unittest

from rdflib import Graph
from rdflib.compare import isomorphic
from rdflib.namespace import OWL, RDF
from shapely import wkt

from build_rdf import ATLAS, GEO, LAYERS, WD, build, read_layer
from config import ROOT


class Atlas(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.graph = build()
        cls.full = cls.graph + Graph().parse(ROOT / "rdf" / "ontology.ttl")

    def test_every_feature_is_converted(self):
        for layer in LAYERS:
            for feature in read_layer(ROOT, layer):
                uri = feature["properties"]["uri"]
                self.assertIn(uri, {str(s) for s in self.graph.subjects(GEO.hasGeometry)})

    def test_geometries(self):
        literals = list(self.graph.objects(None, GEO.asWKT))
        self.assertEqual(len(literals), len(set(self.graph.subjects(GEO.hasGeometry))))
        for literal in literals:
            self.assertEqual(literal.datatype, GEO.wktLiteral)
            west, south, east, north = wkt.loads(str(literal)).bounds
            # longitude avant latitude
            self.assertTrue(-9 < west <= east < -7 and 30 < south <= north < 32)

    def test_links(self):
        toubkal = ATLAS["peak/node/87828608"]
        self.assertIn((toubkal, OWL.sameAs, WD.Q503433), self.graph)
        route = ATLAS["route/relation/13517133"]
        self.assertIn((route, ATLAS.connects, toubkal), self.graph)
        for trail in self.graph.objects(route, ATLAS.hasTrail):
            self.assertIn((trail, RDF.type, ATLAS.Trail), self.graph)
        for target in self.graph.objects(None, ATLAS.connects):
            kinds = set(self.graph.objects(target, RDF.type))
            self.assertTrue(kinds & {ATLAS.Hut, ATLAS.Peak, ATLAS.Village, ATLAS.WaterSource})

    def test_queries(self):
        huts = list(self.full.query((ROOT / "queries" / "01_refuges.rq").read_text("utf-8")))
        self.assertEqual(len(huts), len(set(self.graph.subjects(RDF.type, ATLAS.Hut))))
        self.assertTrue(huts)
        bad = self.full.query((ROOT / "queries" / "04_controle_geometries.rq").read_text("utf-8"))
        self.assertEqual(len(list(bad)), 0)

    def test_committed_file_is_up_to_date(self):
        saved = Graph().parse(ROOT / "rdf" / "atlas.ttl")
        self.assertTrue(isomorphic(saved, self.graph), "relancer scripts/build_rdf.py")


if __name__ == "__main__":
    unittest.main()
