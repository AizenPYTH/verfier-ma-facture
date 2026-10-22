# Mon assistant administratif

Une IA qui rédige vos documents administratifs à votre place.

1. Vous lui dites ce qu'il vous faut : *« crée-moi une lettre de résiliation de ma box internet »*.
2. Elle comprend de quel document il s'agit et vous demande les informations nécessaires
   (nom, adresse, numéro client, date…).
3. Vous répondez, et elle génère le document prêt à imprimer, en **Word (.docx)** et en **PDF**.

Vous pouvez aussi **joindre un document** (📎) : un courrier reçu, une facture, un contrat, un avis
d'imposition, en PDF ou en photo. L'IA le lit, comprend ce qu'il contient, récupère toute seule les
références, dates et montants, puis prépare le document de réponse.

Exemples : lettre de résiliation, réclamation, mise en demeure, attestation sur l'honneur,
procuration, demande de congés, lettre de démission, contestation d'amende, courrier à la CAF,
aux impôts ou à un propriétaire…

## Version artefact (sans installation)

`artefact/assistant-administratif.html` est la même assistante sous forme d'artefact Claude :
elle s'ouvre dans claude.ai (ordinateur ou téléphone), sans installation ni clé API, et utilise
votre compte Claude. Rien n'y est enregistré : la conversation et le document n'existent que dans
la page ouverte, et la fermer efface tout.

## Installation (version à lancer sur son ordinateur)

Il faut Python 3.10 ou plus récent et une clé API Anthropic (à créer sur
https://console.anthropic.com).

```bash
python -m venv .venv
source .venv/bin/activate        # Windows : .venv\Scripts\activate
pip install -r requirements.txt
```

## Lancement

```bash
export ANTHROPIC_API_KEY="sk-ant-..."     # Windows : set ANTHROPIC_API_KEY=sk-ant-...
uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Ouvrez ensuite http://127.0.0.1:8000 dans votre navigateur.

## Confidentialité

- **L'application tourne sur votre ordinateur.** Avec `--host 127.0.0.1`, elle n'est accessible que
  depuis votre machine.
- **Les conversations ne sont gardées qu'en mémoire.** Elles disparaissent quand vous arrêtez
  l'application. Rien n'est enregistré sur le disque, à part les documents que vous faites générer.
- **Les documents générés sont enregistrés dans `documents_generes/`, sur votre ordinateur.** Ce
  dossier est exclu de Git (`.gitignore`) : il ne sera jamais envoyé sur GitHub.
- **Le bouton « Tout effacer »** oublie la conversation et supprime les documents qu'elle a générés.
- **Les documents que vous joignez ne sont jamais enregistrés sur le disque.** Ils sont seulement
  transmis à l'IA pour qu'elle les lise.

Pour comprendre vos demandes et vos documents, l'application envoie leur contenu au service d'IA
d'Anthropic (Claude), via votre propre clé API. Par défaut, Anthropic n'utilise pas les données
envoyées par l'API pour entraîner ses modèles. Elles peuvent néanmoins être conservées un temps
limité. Consultez la politique de confidentialité d'Anthropic pour les détails.

## Organisation du code

| Fichier | Rôle |
|---|---|
| `app/agent.py` | L'assistant : consignes données à l'IA, dialogue, outil de génération du document |
| `app/documents.py` | Mise en page du document en Word et en PDF |
| `app/main.py` | Serveur web : discussion, pièces jointes, téléchargement, effacement |
| `app/static/index.html` | La page de discussion |
