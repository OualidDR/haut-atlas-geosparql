"""Phase 4 : data/clean/*.geojson -> rdf/atlas.ttl

Usage : python scripts/build_rdf.py
"""
import csv
import json
import re
from decimal import Decimal

from pyproj import Transformer
from rdflib import Graph, Literal, Namespace, URIRef
from rdflib.namespace import OWL, RDF, RDFS, SKOS, XSD
import shapely
from shapely import wkt
from shapely.geometry import Point, shape

from config import ROOT

ATLAS = Namespace("http://example.org/atlas/")
GEO = Namespace("http://www.opengis.net/ont/geosparql#")
WD = Namespace("http://www.wikidata.org/entity/")

LAYERS = ("trails", "hiking_routes", "huts", "water", "peaks", "villages", "park")
LINEAR = {"Trail", "Route"}
LANDMARKS = {"Hut", "Peak", "Village", "WaterSource"}
# décisions de data/manual/hut_review.csv qui sortent un objet de la classe :Hut
HUT_CLASSES = {"keep": ATLAS.Hut, "lodging": ATLAS.Lodging,
               "ruin": ATLAS.Ruin, "duplicate": GEO.Feature}
# une extrémité de sentier à moins de CONNECT_M mètres d'un lieu le "dessert"
CONNECT_M = 50
to_metres = Transformer.from_crs(4326, 32629, always_xy=True).transform


def read_layer(root, layer):
    path = root / "data" / "clean" / f"{layer}.geojson"
    return json.loads(path.read_text(encoding="utf-8"))["features"]


def read_csv(root, name):
    path = root / "data" / "manual" / name
    if not path.exists():
        return []
    with path.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def decimal(value):
    return Literal(Decimal(f"{value:.2f}"), datatype=XSD.decimal)


def add_geometry(graph, subject, node, geometry):
    """WKT en CRS84 (longitude latitude), CRS par défaut de GeoSPARQL."""
    text = wkt.dumps(geometry, rounding_precision=7, trim=True)
    graph.add((subject, GEO.hasGeometry, node))
    graph.add((subject, GEO.hasDefaultGeometry, node))
    graph.add((node, RDF.type, GEO.Geometry))
    graph.add((node, GEO.asWKT, Literal(text, datatype=GEO.wktLiteral)))


def add_wikidata_items(graph, root):
    for feature in read_layer(root, "wikidata"):
        p = feature["properties"]
        item = WD[p["wikidata"]]
        graph.add((item, RDF.type, ATLAS.WikidataItem))
        # un "nom" du type Q123 signifie que Wikidata n'a pas de libellé
        if p.get("name") and not re.fullmatch(r"Q\d+", p["name"]):
            graph.add((item, RDFS.label, Literal(p["name"])))
        if p.get("kind"):
            graph.add((item, ATLAS.wikidataKind, Literal(p["kind"])))
        if p.get("elevation_m") is not None:
            graph.add((item, ATLAS.wikidataElevation, decimal(p["elevation_m"])))
        node = ATLAS[f"wikidata/{p['wikidata']}/geometry"]
        add_geometry(graph, item, node, shape(feature["geometry"]))


def build(root=ROOT):
    graph = Graph()
    for prefix, ns in (("", ATLAS), ("geo", GEO), ("wd", WD), ("owl", OWL),
                       ("rdfs", RDFS), ("skos", SKOS), ("xsd", XSD)):
        graph.bind(prefix, ns, override=True, replace=True)

    review = {row["feature"]: row for row in read_csv(root, "hut_review.csv")}
    lines, landmarks, trails, routes, seen = [], [], {}, [], {}

    for layer in LAYERS:
        for feature in read_layer(root, layer):
            p = feature["properties"]
            subject = URIRef(p["uri"])
            kind = p["atlas_class"]
            ref = f"{p['osm_type']}/{p['osm_id']}"
            if p["uri"] in seen:
                raise ValueError(f"URI en double : {p['uri']}")
            seen[p["uri"]] = subject
            geometry = shape(feature["geometry"])
            if geometry.is_empty or not geometry.is_valid:
                raise ValueError(f"géométrie vide ou invalide : {p['uri']}")

            rdf_class = ATLAS[kind]
            if kind == "Hut" and ref in review:
                row = review.pop(ref)
                decision = row["decision"].strip()
                if decision not in HUT_CLASSES:
                    raise ValueError(f"hut_review.csv : décision inconnue {decision!r}")
                rdf_class = HUT_CLASSES[decision]
                graph.add((subject, ATLAS.reviewNote, Literal(row["reason"], lang="fr")))
                if decision == "duplicate":
                    target = ATLAS[f"hut/{row['same_as']}"]
                    graph.add((subject, ATLAS.duplicateOf, target))
                    if p.get("name"):
                        graph.add((target, SKOS.altLabel, Literal(p["name"])))
            graph.add((subject, RDF.type, rdf_class))
            add_geometry(graph, subject, URIRef(p["uri"] + "/geometry"), geometry)
            graph.add((subject, RDFS.seeAlso,
                       URIRef(f"https://www.openstreetmap.org/{ref}")))

            if p.get("name"):
                graph.add((subject, RDFS.label, Literal(p["name"])))
            if p.get("elevation_m") is not None:
                graph.add((subject, ATLAS.elevation, decimal(p["elevation_m"])))
            if p.get("wd_elevation_m") is not None:
                graph.add((subject, ATLAS.wikidataElevation, decimal(p["wd_elevation_m"])))
            for qid in (p.get("wikidata") or "").split(";"):
                if re.fullmatch(r"Q\d+", qid.strip()):
                    graph.add((subject, OWL.sameAs, WD[qid.strip()]))

            if kind in LINEAR:
                if p.get("sac_scale"):
                    graph.add((subject, ATLAS.difficulty, Literal(p["sac_scale"])))
                if p.get("surface"):
                    graph.add((subject, ATLAS.surface, Literal(p["surface"])))
                if p.get("length_m") is not None:
                    graph.add((subject, ATLAS.length, decimal(p["length_m"])))
                lines.append((subject, geometry))
            if kind == "Trail" and p["osm_type"] == "way":
                trails[str(p["osm_id"])] = subject
            if kind == "Route":
                routes.append((subject, p))
            if kind in LANDMARKS and rdf_class == ATLAS[kind]:
                landmarks.append((subject, shapely.transform(geometry, to_metres, interleaved=False)))

    if review:
        raise ValueError(f"hut_review.csv : refuges introuvables {sorted(review)}")
    for row in read_csv(root, "hut_review.csv"):
        if row["decision"].strip() == "duplicate":
            target = ATLAS[f"hut/{row['same_as']}"]
            if (target, RDF.type, ATLAS.Hut) not in graph:
                raise ValueError(f"hut_review.csv : {row['same_as']} n'est pas un refuge gardé")

    # itinéraire -> sentiers membres présents dans les données
    for subject, p in routes:
        for way in filter(None, (p.get("way_ids") or "").split(",")):
            if way.strip() in trails:
                graph.add((subject, ATLAS.hasTrail, trails[way.strip()]))
            else:
                print(f"  {p['name']} : way {way} absent des sentiers")

    # :connects seulement : le sens de parcours n'est pas connu, donc pas de startsAt/endsAt
    for subject, geometry in lines:
        parts = getattr(geometry, "geoms", [geometry])
        ends = [shapely.transform(Point(part.coords[i]), to_metres, interleaved=False) for part in parts for i in (0, -1)]
        for landmark, point in landmarks:
            if min(end.distance(point) for end in ends) <= CONNECT_M:
                graph.add((subject, ATLAS.connects, landmark))

    # liens Wikidata ajoutés à la main, une fois vérifiés
    for row in read_csv(root, "wikidata_links.csv"):
        if row["accept"].strip().lower() == "yes":
            uri = str(ATLAS) + row["feature"]
            if uri not in seen:
                raise ValueError(f"wikidata_links.csv : objet introuvable {row['feature']}")
            graph.add((seen[uri], OWL.sameAs, WD[row["qid"].strip()]))

    add_wikidata_items(graph, root)
    return graph


def main():
    graph = build()
    target = ROOT / "rdf" / "atlas.ttl"
    graph.serialize(target, format="turtle", encoding="utf-8")
    print(f"{len(graph)} triplets -> {target.relative_to(ROOT)}")
    for name in ("Trail", "Route", "Hut", "Lodging", "Ruin", "Peak", "Village",
                 "WaterSource", "ProtectedArea", "WikidataItem"):
        print(f"  {name:14}{len(set(graph.subjects(RDF.type, ATLAS[name]))):5}")
    for predicate in (OWL.sameAs, ATLAS.connects, ATLAS.hasTrail):
        print(f"  {predicate.split('#')[-1].rsplit('/', 1)[-1]:14}"
              f"{len(list(graph.triples((None, predicate, None)))):5}")


if __name__ == "__main__":
    main()
