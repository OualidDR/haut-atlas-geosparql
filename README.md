# haut-atlas-geosparql


## Phases 4 et 5 : RDF et GraphDB

```bash
python scripts/build_rdf.py      # data/clean -> rdf/atlas.ttl
python scripts/test_rdf.py       # contrôles sans GraphDB
docker compose up -d             # puis charger la licence : http://localhost:7200
python scripts/load_graphdb.py   # dépôt "atlas", import, GeoSPARQL, requêtes
```

Les résultats des requêtes de `queries/` sont écrits dans `queries/results/`.

Deux fichiers se modifient à la main, puis on relance `build_rdf.py` :

- `data/manual/hut_review.csv` : `keep`, `lodging`, `ruin` ou `duplicate` pour les
  refuges OSM douteux (les objets restent dans le graphe).
- `data/manual/wikidata_links.csv` : mettre `accept=yes` après vérification pour
  ajouter un `owl:sameAs` absent d'OSM.
