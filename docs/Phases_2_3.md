# Haut Atlas • SIG et GeoSPARQL — phases 2 et 3

Les exports propres de la zone Imlil–Toubkal sont inclus. Depuis la racine du dépôt, avec Python 3.11 ou 3.12, sous Windows PowerShell :

```powershell
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements-phases-2-3.txt
.venv\Scripts\python.exe scripts/test_phases.py
```

Sous Linux/macOS, remplacer la commande de l’interpréteur virtuel par `.venv/bin/python`. Les tests utilisent les couches déjà préparées. Pour régénérer les couches après collecte des sept fichiers OSM dans data/raw, lancer `python scripts/prepare.py`. Pour les seules phases 2 et 3, shapely>=2.1, pyproj>=3.5 et rdflib>=7 suffisent.

## Données et exécution

- Les 7 fichiers JSON OSM de data/raw ont la structure Overpass (elements). Le fichier SPARQL JSON wikidata_entities.json est facultatif. Le script réécrit les exports. Pour choisir des dossiers distincts, utiliser `python scripts/prepare.py --raw data/raw --out data/essai`. Les tests d’intégration lisent data/clean.
- Glisser les GeoJSON de data/clean dans QGIS. Longitude puis latitude en WGS84. Pour mesurer, choisir EPSG:32629 dans QGIS et la mesure planimétrique. quality.json donne les volumes et les motifs de rejet.
- trails conserve chaque chemin OSM. hiking_routes fusionne les chemins par relation. parts > 1 signale plusieurs composantes ou branches. La longueur mesure le réseau unique sans compter deux fois un aller-retour. Les membres routiers ou hors zone peuvent ne pas figurer dans trails. Ne pas créer de lien hasTrail sans vérifier way_ids contre osm_id.
- Le dossier rdf contient le schéma OWL en Turtle. Ouvrir ontology.ttl avec Protégé ou RDFLib. Pour la phase 4, utiliser properties.uri, une géométrie distincte (URI de l’objet suivie de /geometry) et geo:asWKT en CRS84. Ne pas déduire le sens d’une randonnée de l’ordre produit par linemerge.
- La couche wikidata est un référentiel séparé. Le rapprochement utilise uniquement un QID explicite. Les champs wd_elevation_m et elevation_m distinguent les sources. Les valeurs absentes restent nulles.

## Renouveler les sources (facultatif)

Les scripts 01 et 02 de départ sont conservés. 01 interroge Overpass et limite les parcs aux ways national_park. Pour reproduire la sélection étendue du rapport, télécharger [l’extrait du Maroc](https://download.geofabrik.de/africa/morocco-latest.osm.pbf) et utiliser un dossier séparé :

```bash
python -m pip install osmium
python scripts/extract_pbf.py morocco-latest.osm.pbf data/nouveau
```

Copier wikidata_entities.json dans data/nouveau si nécessaire. Le script 02 peut actualiser ce fichier dans data/raw. Relancer prepare.py avec --raw data/nouveau. Les sources évoluent. Le .gitignore initial exclut les données du suivi Git. Seuls les résultats de référence dans data/clean sont inclus dans cette contribution.

## Sources

© les contributeurs d’OpenStreetMap, [ODbL 1.0](https://www.openstreetmap.org/copyright). Extrait Geofabrik Maroc, réplication UTC 2026-12-31T21:24:20Z, SHA-256 du PBF 54b8c793a7e778786185908c8c9017fa755d9c32cedf27ee257053c7727e8273. Données dérivées OSM sous ODbL. [Wikidata](https://query.wikidata.org/) sous CC0. [Standard GeoSPARQL](https://www.ogc.org/standard/geosparql/).
