# Job Bot — Prompt Claude Code

## Contexte

Tu vas construire un job bot Python qui tourne sur GitHub Actions (gratuit) et envoie un digest email des nouvelles offres d'emploi pertinentes deux fois par jour.

Le projet est déjà partiellement défini. Voici les fichiers de référence dans ce repo :
- `companies.yaml` — liste des boîtes cibles avec URLs et ATS
- `main.py` — version draft du scraper (à compléter/corriger)
- `requirements.txt` — dépendances Python
- `.github/workflows/job_bot.yml` — workflow GitHub Actions

---

## Profil de recherche (ne pas modifier sans instruction)

- **Rôles cibles** : Forward Deployed Engineer, Solutions Engineer, Software Engineer / Developer
- **Localisation** : Paris, Île-de-France, remote France
- **Contrat** : CDI uniquement
- **Niveau** : Junior à Mid (0–6 ans) — exclure Senior, Lead, VP, Director, Head of, Principal
- **Salaire minimum** : 45 000 € brut/an (ignorer si non mentionné dans l'offre)
- **Bonus** : offres Greentech ou BCorp remontent en priorité dans le digest, badgées 🌱

---

## Ce que tu dois construire

### 1. Corriger et finaliser `main.py`

Le fichier draft existe déjà. Tes tâches :

**a) Ajouter le support Ashby ATS**
Les boîtes HappyRobots et Dust utilisent Ashby, qui rend les pages en JS côté client (pas scrappable avec BeautifulSoup). Utilise l'API JSON publique d'Ashby à la place :
```
GET https://jobs.ashbyhq.com/{company-slug}/jobs.json
```
Exemple : `https://jobs.ashbyhq.com/happyrobot.ai/jobs.json`
La réponse contient un tableau `jobs` avec `title`, `location`, `jobUrl`, `employmentType`.

**b) Ajouter le support Workable ATS**
Hugging Face utilise Workable. Leur API publique :
```
GET https://apply.workable.com/api/v1/widget/accounts/{slug}/jobs
```
Exemple : `https://apply.workable.com/api/v1/widget/accounts/hugging-face/jobs`
Retourne `results[]` avec `title`, `city`, `country`, `url`.

**c) Robustesse générale**
- Ajouter un retry avec backoff exponentiel (max 3 tentatives) sur chaque requête HTTP
- Logger proprement chaque boîte : `[OK] NomBoite: N offre(s)` ou `[SKIP] NomBoite: erreur`
- Ne pas crasher si une boîte est inaccessible — continuer les suivantes
- Timeout à 15s par requête

**d) Déduplication**
- `seen_jobs.json` stocke les IDs des offres déjà vues
- L'ID est la clé de déduplication : `"{company}::{title}::{location}"`
- Sauvegarder après chaque run (même si 0 nouvelles offres)

**e) Email HTML**
- Digest propre, lisible sur mobile
- Offres Greentech/BCorp en premier, badge 🌱
- Chaque offre : titre cliquable, nom de boîte, localisation, type de contrat si disponible
- Objet email : `[Job Bot] N offre(s) [🌱×M] — DD/MM HH:MM`
- Ne pas envoyer d'email si 0 nouvelles offres

### 2. Vérifier `companies.yaml`

Parcours le fichier et assure-toi que :
- Chaque entrée a `name`, `careers_url`, `ats` (valeurs : `lever`, `greenhouse`, `ashby`, `workable`, `custom`)
- Les boîtes avec `ats: lever` utilisent bien `https://jobs.lever.co/{slug}`
- Les boîtes avec `ats: greenhouse` utilisent bien `https://boards.greenhouse.io/{slug}`

### 3. Vérifier `.github/workflows/job_bot.yml`

Le workflow doit :
- Tourner à `0 7 * * 1-5` et `0 15 * * 1-5` (UTC → 8h et 16h Paris en hiver, décaler d'1h en été si besoin)
- Permettre un run manuel (`workflow_dispatch`)
- Passer les secrets `GMAIL_USER`, `GMAIL_APP_PASSWORD`, `RECIPIENT_EMAIL` en variables d'env
- Committer `seen_jobs.json` après chaque run avec `[skip ci]` dans le message

### 4. Écrire les tests (`test_bot.py`)

Couvrir avec `pytest` :
- `test_is_relevant_fde` : "Forward Deployed Engineer" à Paris → relevant=True
- `test_is_relevant_senior_excluded` : "Senior Software Engineer" → relevant=False
- `test_is_relevant_cdd_excluded` : titre OK + contrat CDD → relevant=False
- `test_bonus_greentech` : "Solutions Engineer" chez une boîte avec "carbon" dans le contexte → bonus=True
- `test_seen_jobs_dedup` : une offre déjà vue ne doit pas réapparaître
- `test_ashby_parser` : mocker la réponse JSON Ashby et vérifier le parsing
- `test_lever_parser` : mocker une page HTML Lever et vérifier l'extraction

Utilise `pytest` + `unittest.mock` uniquement, pas de dépendances externes pour les tests.

---

## Contraintes techniques

- Python 3.11+
- Dépendances : `requests`, `beautifulsoup4`, `pyyaml`, `lxml` (déjà dans `requirements.txt`)
- Pas de framework async — `requests` synchrone suffit
- Pas de base de données — `seen_jobs.json` est la seule persistance
- Pas de variables d'env en dur dans le code — toujours via `os.environ`
- Le code doit tourner dans un environnement GitHub Actions Ubuntu standard

---

## Ordre d'exécution suggéré

1. Lire tous les fichiers existants du repo (`companies.yaml`, `main.py`, `requirements.txt`, workflow)
2. Corriger `main.py` en ajoutant Ashby, Workable, retry, et les ajustements listés ci-dessus
3. Vérifier et corriger `companies.yaml` si nécessaire
4. Vérifier et corriger le workflow GitHub Actions si nécessaire
5. Écrire `test_bot.py` et lancer `pytest` pour valider
6. Afficher un résumé de ce qui a été fait et ce qui reste à tester manuellement

---

## Test manuel final

Une fois le code prêt, indique-moi exactement comment tester localement avec :
```bash
GMAIL_USER=xxx GMAIL_APP_PASSWORD=xxx RECIPIENT_EMAIL=xxx python main.py
```
Et ce que je dois observer dans les logs pour confirmer que tout fonctionne.
