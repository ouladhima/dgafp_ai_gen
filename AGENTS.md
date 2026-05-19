# AGENTS.md

## Objectif du projet

Ce projet est une application d'assistance pour la DGAFP autour de la plateforme "Choisir le Service Public" (CSP). Son role est d'aider des agents humains a traiter les emails entrants en proposant une reponse generee par IA, que l'utilisateur peut relire, modifier, evaluer, envoyer, mettre en attente ou classer comme ne necessitant pas de reponse.

L'application ne doit pas etre consideree comme un systeme d'envoi automatique sans controle humain. La ligne directrice du projet est de conserver une validation humaine obligatoire avant tout envoi.

## Fonctionnement general

Le projet gere deux boites d'assistance distinctes :

- Assistance Candidat
- Assistance Employeur

Le flux principal est le suivant :

1. Recuperation des nouveaux emails depuis les boites IMAP.
2. Nettoyage et structuration des messages.
3. Generation d'une proposition de reponse via un systeme RAG.
4. Enregistrement des emails et reponses dans PostgreSQL.
5. Affichage des messages dans l'interface Streamlit.
6. Relecture humaine, modification eventuelle et evaluation de la reponse IA.
7. Envoi de la reponse, mise en attente, suppression/classement, ou restauration.

## Architecture

### Interface Streamlit

Fichier principal : `app/streamlit_app.py`

Responsabilites :

- authentification simple via `st.secrets`;
- choix de la boite d'assistance candidat ou employeur;
- affichage des emails par statut;
- edition des reponses generees;
- evaluation de la qualite de la reponse IA;
- envoi des reponses par SMTP;
- mise a jour des statuts en base;
- declenchement manuel du script de recuperation des nouveaux emails.

Les statuts fonctionnels sont portes par les colonnes `send_date`, `delete_date` et `is_reviewed_later` dans les tables de reponses.

### Recuperation des emails

Fichiers :

- `app/check_newmails.py`
- `app/emailbox/emailaccount.py`

Responsabilites :

- connexion IMAP aux boites configurees;
- recuperation des emails non lus;
- exclusion de certains messages techniques;
- extraction des champs utiles : UID, expediteur, destinataire, objet, date, texte, pieces jointes, reference d'offre;
- detection des messages venant du Robot Reporter;
- nettoyage du corps de mail pour supprimer les salutations et formules de politesse;
- marquage des emails comme lus apres ingestion;
- generation immediate d'une reponse IA pour chaque nouvel email;
- insertion des emails et reponses en base.

La tache planifiee Docker lance `app/check_newmails.py` via cron deux fois par jour, a `00:30` et `12:30`.

### Generation IA et RAG

Fichier principal : `app/ai/ai_model.py`

Responsabilites :

- charger les FAQ Excel depuis `app/data`;
- construire des embeddings Hugging Face avec `sentence-transformers/all-MiniLM-L6-v2`;
- indexer les questions de FAQ dans PGVector;
- retrouver les reponses types les plus proches;
- appeler un modele Replicate configure par variables d'environnement;
- appliquer des prompts differencies pour les candidats et les employeurs.

Les fichiers FAQ actuels sont :

- `app/data/20240229_FAQ_candidat.xlsx`
- `app/data/20240229_FAQ_employeur.xlsx`
- `app/data/20250218_FAQ_candidat.xlsx`

Attention : la configuration actuelle pointe vers `20240229_FAQ_candidat.xlsx` pour le flux candidat. La source de reference cible est `20250218_FAQ_candidat.xlsx`, qui doit etre modifiee et integree progressivement dans les prochaines evolutions.

### Base de donnees

Fichiers :

- `app/database/postgres.py`
- `sql/01_create_tables.sql`

Le projet utilise PostgreSQL avec PGVector. Les tables metier principales sont :

- `assistance_candidat_email`
- `assistance_candidat_response`
- `assistance_employer_email`
- `assistance_employer_response`

Les tables PGVector/LangChain attendues sont creees dans le schema `public` par la bibliotheque PGVector.

Points importants :

- `uid` est la cle de rapprochement entre email et reponse.
- Les insertions evitent les doublons via `ON CONFLICT (uid) DO NOTHING`.
- Les emails traites ont une `send_date`.
- Les emails classes comme "ne pas repondre" ont une `delete_date`.
- Les emails en attente ont `is_reviewed_later = True`.

### Docker et execution

Fichiers :

- `docker/Dockerfile`
- `app/cron/start_cron.sh`
- `app/cron/execute_cron.sh`
- `app/cron/crontab_script`

Commandes documentees dans le README :

```bash
docker build -f ./docker/Dockerfile -t streamlit-dgafp:latest .
docker run --rm -it -p 8501:8501 --env-file .env streamlit-dgafp:latest
```

L'application Streamlit ecoute ensuite sur :

```text
http://localhost:8501
```

## Configuration

La configuration repose sur :

- un fichier `.env` a la racine;
- un dossier `.streamlit`;
- un fichier `.streamlit/secrets.toml` pour les mots de passe applicatifs Streamlit.

Ne jamais consigner dans ce fichier les secrets reels, tokens, mots de passe, comptes email ou chaines de connexion completes.

Categories de variables attendues :

- serveurs IMAP/SMTP;
- comptes email candidat/employeur;
- destinataires de test;
- connexion PostgreSQL;
- noms de schema et tables;
- token et endpoint Replicate;
- niveau de logs.

## Regles de travail pour les agents

### Avant de modifier

- Lire le module concerne avant d'intervenir.
- Eviter les refontes larges sans besoin clair.
- Respecter le flux humain de validation avant envoi.
- Ne pas lire ni exposer les secrets contenus dans `.env` ou `.streamlit/secrets.toml`.
- Preserver les donnees personnelles et le contenu des emails.

### IA et prompts

- La priorite fonctionnelle du projet est la qualite des reponses IA.
- Toute modification de prompt peut changer le comportement metier : la documenter et la tester sur des exemples candidat et employeur.
- Les reponses doivent rester en francais.
- Les reponses doivent respecter les consignes de salutation et signature definies dans les prompts.
- Ne pas ajouter de nouvelles URL dans les reponses IA si elles ne proviennent pas du contexte valide.
- Favoriser les reponses types de FAQ lorsque le contexte les rend pertinentes.
- Le fournisseur LLM cible reste Replicate.

### Email

- Etre prudent avec toute modification de `reply`, `delete`, `_append_to_folder` et `get_emails`.
- Les actions email ont des effets externes : envoi SMTP, deplacement vers `SENT`, deplacement vers `Trash`, marquage en lu.
- Tester les changements de parsing sur plusieurs formats : email simple, email HTML, Robot Reporter, message avec pieces jointes, image inline.

### Base de donnees

- Verifier l'impact des changements SQL sur les quatre tables metier.
- Conserver la logique `uid` comme cle de jointure.
- Ne pas changer les noms de tables ou schemas sans adapter les variables d'environnement et le SQL.
- Tenir compte du fait que PGVector cree et utilise aussi des tables LangChain.

### Interface

- L'interface est un outil operationnel de traitement d'emails, pas une page marketing.
- Les actions doivent rester explicites : regenerer, repondre, mettre en attente, ne pas repondre, restaurer.
- Toute action irreversible ou externe doit etre claire pour l'utilisateur.
- Les messages d'erreur doivent etre compréhensibles pour un agent metier.

## Points de vigilance identifies

- Le README et plusieurs fichiers semblent avoir des caracteres accentues mal interpretes dans certains affichages console. Avant une correction globale d'encodage, verifier l'encodage reel des fichiers et l'impact sur l'execution.
- Le script Streamlit lance `python3 app/check_newmails.py`, ce qui peut poser probleme hors environnement Linux/Docker si `python3` n'est pas disponible.
- La configuration candidat utilise actuellement la FAQ `20240229_FAQ_candidat.xlsx` alors qu'un fichier `20250218_FAQ_candidat.xlsx` existe aussi.
- La classe `AIGenerative` reconstruit le vectorstore avec `pre_delete_collection=True`, ce qui peut recreer l'index a chaque initialisation.
- Les appels email et Replicate dependent de services externes et ne sont pas de bons candidats pour des tests automatises sans mock.
- Le projet contient des dossiers `__pycache__` et des logs : eviter de les modifier manuellement.

## Tests et verification

Il n'y a pas de suite de tests automatisee visible dans le projet.

Verifications utiles apres modification :

- importer les modules Python concernes;
- lancer l'application Streamlit en local si l'environnement est configure;
- verifier la connexion PostgreSQL si une base de test est disponible;
- tester le parsing email sur des exemples anonymises;
- tester la generation IA sur au moins un cas candidat et un cas employeur;
- eviter les tests d'envoi reel sans accord explicite.

## Questions ouvertes pour la ligne directrice

Ces questions doivent guider les prochaines evolutions du projet :

1. Comment structurer la future categorisation des tickets : categories fixes, sous-categories, priorites, motifs de reponse, ou combinaison de ces axes ?
2. Quelles statistiques sont prioritaires : volume de tickets, taux de validation IA, taux de modification humaine, temps de traitement, categories recurrentes, emails purges ?
3. Quelle politique de purge BDD faut-il appliquer : duree de conservation, statut concerne, anonymisation ou suppression definitive ?
4. Comment verifier la qualite des reponses IA pendant les modifications de FAQ : jeux d'exemples, evaluation humaine, tests de non-regression, ou tableau de suivi ?
5. Faut-il optimiser d'abord le temps de generation IA, le temps d'envoi email, ou la fluidite d'interface apres clic sur "Repondre" ?
6. Pour l'envoi asynchrone, quel niveau de garantie est attendu : file d'attente locale, statut "en cours d'envoi", retry automatique, journal des echecs ?
7. Le projet doit-il etre durci pour un usage production : tests automatises, CI, logs structures, monitoring, gestion d'erreurs utilisateur ?
8. Faut-il separer davantage les environnements local, test et production ?
9. Le traitement des pieces jointes doit-il rester un simple affichage de liens, ou devenir une vraie analyse/extraction de contenu ?

## Direction provisoire recommandee

La direction retenue a ce stade est :

- conserver une validation humaine obligatoire avant envoi;
- prioriser la qualite des reponses IA;
- rester sur Replicate comme fournisseur LLM;
- basculer progressivement la reference candidat vers `20250218_FAQ_candidat.xlsx`;
- faire evoluer l'interface sur les statistiques, la purge BDD et la categorisation des tickets;
- etudier l'optimisation de la vitesse d'envoi et un fonctionnement asynchrone pour ne pas bloquer le traitement du ticket suivant;
- ajouter des tests sur les fonctions sans effet externe;
- isoler les integrations externes derriere des interfaces testables;
- renforcer la tracabilite des reponses generees, modifiees, envoyees ou ecartees.
