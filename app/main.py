"""Serveur web : page de discussion + téléchargement des documents générés."""

import uuid
from pathlib import Path

import anthropic
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from .agent import DOSSIER_DOCUMENTS, Conversation

DOSSIER_STATIQUE = Path(__file__).resolve().parent / "static"

app = FastAPI(title="Mon assistant administratif")
client = anthropic.Anthropic()
conversations: dict[str, Conversation] = {}


TAILLE_MAX_PIECES_JOINTES = 25 * 1024 * 1024  # en base64


class PieceJointe(BaseModel):
    nom: str
    type: str
    donnees: str  # contenu du fichier encodé en base64


class Message(BaseModel):
    conversation_id: str | None = None
    texte: str
    pieces_jointes: list[PieceJointe] = []


class Effacement(BaseModel):
    conversation_id: str


@app.post("/api/message")
def message(entree: Message):
    texte = entree.texte.strip() or "Voici le document joint."
    if not entree.texte.strip() and not entree.pieces_jointes:
        raise HTTPException(400, "Message vide")
    if sum(len(p.donnees) for p in entree.pieces_jointes) > TAILLE_MAX_PIECES_JOINTES:
        raise HTTPException(413, "Pièces jointes trop lourdes (18 Mo maximum au total).")
    conversation_id = entree.conversation_id or uuid.uuid4().hex
    conversation = conversations.setdefault(conversation_id, Conversation(client))
    try:
        resultat = conversation.envoyer(texte, [p.model_dump() for p in entree.pieces_jointes])
    except ValueError as erreur:
        raise HTTPException(400, str(erreur))
    except anthropic.AuthenticationError:
        raise HTTPException(500, "Clé API Anthropic invalide ou manquante (ANTHROPIC_API_KEY).")
    except anthropic.RateLimitError:
        raise HTTPException(429, "Trop de demandes, réessayez dans un instant.")
    except anthropic.APIConnectionError:
        raise HTTPException(503, "Impossible de joindre le service d'IA. Vérifiez votre connexion.")
    except anthropic.APIStatusError as erreur:
        raise HTTPException(502, f"Erreur du service d'IA : {erreur.message}")
    return {"conversation_id": conversation_id, **resultat}


@app.post("/api/effacer")
def effacer(entree: Effacement):
    conversation = conversations.pop(entree.conversation_id, None)
    if conversation:
        conversation.effacer()
    return {"ok": True}


@app.get("/documents/{nom}")
def telecharger(nom: str):
    chemin = (DOSSIER_DOCUMENTS / nom).resolve()
    if chemin.parent != DOSSIER_DOCUMENTS or not chemin.is_file():
        raise HTTPException(404, "Document introuvable")
    return FileResponse(chemin, filename=nom)


app.mount("/", StaticFiles(directory=DOSSIER_STATIQUE, html=True), name="static")
