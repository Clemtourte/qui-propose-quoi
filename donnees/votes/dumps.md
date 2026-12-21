# Dumps open data (index et contrôle, jamais cités)

Les zips ne sont pas versionnés (51 Mo) : `uv run python donnees/votes/outils/index_an.py` reconstruit
`index/an-<leg>.csv` après téléchargement. Le CSV du Sénat, petit, est versionné.

| Fichier | URL | Téléchargé le | SHA-256 |
|---|---|---|---|
| dumps/an-15-scrutins.json.zip | http://data.assemblee-nationale.fr/static/openData/repository/15/loi/scrutins/Scrutins_XV.json.zip | 2026-12-21 | ca00f314b6957c9b0f32951a79d393f35a6cfd9f09626a11730984c94985084b |
| dumps/an-16-scrutins.json.zip | http://data.assemblee-nationale.fr/static/openData/repository/16/loi/scrutins/Scrutins.json.zip | 2026-12-21 | adc5e57d3ad5904fd11e176b531b3d525d4ecfdf78db9587f93a14452601126b |
| dumps/an-17-scrutins.json.zip | http://data.assemblee-nationale.fr/static/openData/repository/17/loi/scrutins/Scrutins.json.zip | 2026-12-21 | 27a03dd6dc732cb7811ecc3e99654080faaa6573e15c74457d944988dcb5eda7 |
| dumps/senat/ODSEN_HISTOGROUPES.csv | https://data.senat.fr/data/senateurs/ODSEN_HISTOGROUPES.csv | 2026-12-21 | 343505d5b62614236cef42965b124d78cd97e59ff34bb61d0833910ec871c870 |

Le CSV du Sénat (historique des groupes et des fonctions de groupe, encodage ISO-8859-1) est une publication
officielle du Sénat : il peut être cité, comme pour la présidence de groupe de Bruno Retailleau.
