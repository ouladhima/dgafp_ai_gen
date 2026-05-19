# DGAFP - IA Générative

Ce projet met en place une application d'assistance utilisant un LLM (modèle de langage) pour répondre à des questions d'utilisateurs, en s'appuyant sur des données contextuelles internes. L'application est déployée via une image Docker et nécessite une base de données PostgreSQL avec l'extension PGVector.

## Préparation de la Base de Données

Avant de lancer l'application, assurez-vous de :

1. **Disposer d'une base de données PostgreSQL avec l'extension PGVector**  
   Cette extension est requise pour le stockage vectoriel et l'indexation des embeddings utilisés par le modèle.  
   Consultez la documentation PGVector : [ici](https://github.com/pgvector/pgvector?tab=readme-ov-file#docker).

2. **Créer le schéma et les tables nécessaires**  
   Un [script](./sql/01_create_tables.sql) SQL est disponible dans le répertoire `sql`. Exécutez-le sur votre base de données pour créer les schémas et tables requis.

3. **Configurer le dossier `.streamlit`**  
   Créez un dossier `.streamlit` à la racine du projet. Dans ce dossier, créez ou modifier le fichier `secrets.toml` contenant les identifiants et mots de passe nécessaires pour l'application.

## Construction de l'Image Docker

Assurez-vous d'être dans le répertoire racine du projet, où se trouve le répertoire `docker/` et le `Dockerfile`.

**Commande :**
```bash
docker build -f ./docker/Dockerfile -t streamlit-dgafp:latest .
```

## Configuration via Variables d'Environnement

L'application requiert un ensemble de variables d'environnement pour fonctionner correctement. Créez un fichier `.env` à la racine du projet et renseignez-y les variables suivantes :

- **Paramètres Email et Serveur Mail :**
  - `EMAIL_POP_HOST`
  - `EMAIL_POP_SSL_PORT`
  - `EMAIL_IMAP_SSL_PORT`
  - `EMAIL_SMTP_HOST`
  - `EMAIL_SMTP_TLS_PORT`
  - `ROBOT_REPORTER_EMAIL_ADDRESS`

- **Comptes Email :**
  - `CANDIDATE_EMAIL_ACCOUNT`
  - `CANDIDATE_EMAIL_PASSWORD`
  - `EMPLOYER_EMAIL_ACCOUNT`
  - `EMPLOYER_EMAIL_PASSWORD`

- **Destinataires et Mots de Passe :**
  - `RECIPIENT_EMAIL_ACCOUNTS`
  - `RECIPIENT_EMAIL_PASSWORD`

- **Base de Données PostgreSQL :**
  - `POSTGRES_HOST`
  - `POSTGRES_PORT`
  - `POSTGRES_USER`
  - `POSTGRES_PASSWORD`
  - `POSTGRES_DB`
  - `POSTGRES_DB_SCHEMA`

- **Tables de la Base de Données :**
  - `POSTGRES_CANDIDATE_EMAIL_TABLE`
  - `POSTGRES_CANDIDATE_RESPONSE_TABLE`
  - `POSTGRES_EMPLOYER_EMAIL_TABLE`
  - `POSTGRES_EMPLOYER_RESPONSE_TABLE`

- **API Replicate (Modèle LLM) :**
  - `REPLICATE_API_TOKEN`
  - `REPLICATE_MODEL_ENDPOINT`

- **Niveau de Log :**
  - `LOGLEVEL` (ex : `INFO`, `DEBUG`)

## Lancement du Conteneur

Une fois l'image construite et le fichier `.env` correctement renseigné, lancez le conteneur :

**Commande :**
```bash
docker run --rm -it -p 8501:8501 --env-file .env streamlit-dgafp:latest
```

Une fois lancé, l'application Streamlit sera disponible sur :

[http://localhost:8501](http://localhost:8501)