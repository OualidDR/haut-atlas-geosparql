"""Phase 5 : crée le dépôt GraphDB, charge les .ttl, active GeoSPARQL, vérifie.

Usage : docker compose up -d   (licence GraphDB Free déjà chargée)
        python scripts/load_graphdb.py
Le script peut être relancé : chaque fichier remplace son graphe nommé.
"""
import argparse
import csv
import io
import sys

import requests

from config import ROOT

FILES = {
    "ontology.ttl": "http://example.org/atlas/graph/ontology",
    "atlas.ttl": "http://example.org/atlas/graph/data",
}
ENABLE_GEOSPARQL = """
PREFIX geoSparql: <http://www.ontotext.com/plugins/geosparql#>
INSERT DATA { [] geoSparql:enabled "true" . }
"""
TIMEOUT = 300


def check(response, action):
    if not response.ok:
        sys.exit(f"Échec ({action}) : HTTP {response.status_code}\n{response.text[:1000]}")
    return response


def create_repository(session, url, repo):
    listing = check(session.get(f"{url}/rest/repositories",
                                headers={"Accept": "application/json"},
                                timeout=TIMEOUT), "liste des dépôts").json()
    if any(item["id"] == repo for item in listing):
        print(f"Dépôt '{repo}' déjà présent (sa configuration n'est pas modifiée)")
        return
    config = (ROOT / "graphdb" / "atlas-config.ttl").read_text(encoding="utf-8")
    config = config.replace('rep:repositoryID "atlas"', f'rep:repositoryID "{repo}"')
    files = {"config": ("atlas-config.ttl", config.encode("utf-8"), "text/turtle")}
    check(session.post(f"{url}/rest/repositories", files=files, timeout=TIMEOUT),
          "création du dépôt")
    print(f"Dépôt '{repo}' créé")


def load_files(session, endpoint):
    for name, graph in FILES.items():
        data = (ROOT / "rdf" / name).read_bytes()
        check(session.put(f"{endpoint}/rdf-graphs/service", params={"graph": graph},
                          data=data, timeout=TIMEOUT,
                          headers={"Content-Type": "text/turtle; charset=utf-8"}),
              f"import de {name}")
        print(f"{name} chargé dans <{graph}>")


def run_query(session, endpoint, path):
    response = check(session.post(endpoint, data={"query": path.read_text(encoding="utf-8")},
                                  headers={"Accept": "text/csv"}, timeout=TIMEOUT),
                     path.name)
    response.encoding = "utf-8"
    results = ROOT / "queries" / "results"
    results.mkdir(exist_ok=True)
    (results / f"{path.stem}.csv").write_bytes(response.content)
    return list(csv.reader(io.StringIO(response.text)))


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--url", default="http://localhost:7200")
    parser.add_argument("--repo", default="atlas")
    args = parser.parse_args()
    url = args.url.rstrip("/")
    endpoint = f"{url}/repositories/{args.repo}"
    session = requests.Session()
    session.trust_env = False  # serveur local : ignorer un éventuel proxy

    try:
        create_repository(session, url, args.repo)
        load_files(session, endpoint)
        check(session.post(f"{endpoint}/statements", data=ENABLE_GEOSPARQL.encode("utf-8"),
                           headers={"Content-Type": "application/sparql-update"},
                           timeout=TIMEOUT), "activation de GeoSPARQL")
        print("Plugin GeoSPARQL activé")

        rows = {}
        for path in sorted((ROOT / "queries").glob("0*.rq")):
            rows[path.name] = run_query(session, endpoint, path)
            print(f"\n== {path.name}")
            for row in rows[path.name]:
                print("  " + " | ".join(cell[:60] for cell in row))
    except requests.ConnectionError:
        sys.exit(f"GraphDB injoignable sur {url} (docker compose up -d, puis patienter)")

    # la première ligne de chaque résultat est l'en-tête
    problems = []
    if len(rows["01_refuges.rq"]) < 2:
        problems.append("aucun refuge renvoyé")
    distance = rows["03_distance_imlil_toubkal.rq"]
    if len(distance) < 2 or not distance[1][0]:
        problems.append("geof:distance ne renvoie rien")
    if len(rows["04_controle_geometries.rq"]) > 1:
        problems.append("des objets ont plusieurs géométries (owl:sameAs actif ?)")
    if problems:
        sys.exit("\nÀ vérifier : " + " ; ".join(problems))
    print("\nPhase 5 OK")


if __name__ == "__main__":
    main()
