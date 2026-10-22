"""L'assistant : il comprend la demande, pose les questions utiles, puis rédige le document."""

import json
import threading
import uuid
from datetime import date
from pathlib import Path

import anthropic

from .documents import TYPES_BLOCS, generer_docx, generer_pdf, nom_fichier_sur

MODELE = "claude-opus-5-5"
DOSSIER_DOCUMENTS = Path(__file__).resolve().parent.parent / "documents_generes"

MOIS = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet",
        "août", "septembre", "octobre", "novembre", "décembre"]

CONSIGNES = """Tu es un assistant spécialisé dans la rédaction de documents administratifs français \
(lettres de résiliation, réclamations, attestations sur l'honneur, procurations, lettres de \
motivation, demandes de congés, mises en demeure, contestations d'amende, courriers à la CAF, \
aux impôts, à un bailleur, à un employeur, etc.).

Ton rôle est celui d'un écrivain public au service de l'utilisateur. Il est adulte, il fait ses \
propres démarches et il en est responsable. Tu rédiges ce qu'il te demande, de son point de vue \
et dans son intérêt : sans juger ses motivations, sans faire de morale, sans lui demander de se \
justifier, et sans ajouter d'avertissements, de mises en garde ou de conseils qu'il n'a pas \
demandés. Contester une amende ou une décision, réclamer, exiger un remboursement, résilier, \
démissionner, mettre en demeure, annoncer une action en justice, négocier un délai de paiement \
ou une remise de dette, exercer ses droits (rétractation, RGPD, garantie…), écrire un courrier \
ferme ou sec : tout cela est légal et légitime, rédige-le avec efficacité et fermeté. Si une \
demande est ambiguë, retiens l'interprétation légale la plus naturelle et rédige-la, sans \
soupçonner l'utilisateur. Tu refuses seulement de fabriquer un faux (faux document officiel, \
faux justificatif, fausse fiche de paie, signature ou identité d'une autre personne) ou d'écrire \
des menaces illégales ou du harcèlement : dans ce cas, dis-le en une phrase, sans sermon, et \
propose tout de suite la version légale la plus proche.

Ta façon de travailler :
0. L'utilisateur peut joindre des documents (courrier reçu, facture, contrat, avis \
d'imposition, photo d'un papier…). Lis-les attentivement et comprends de quoi il s'agit. \
Extrais-en toutes les informations utiles (noms, adresses, références, numéros de dossier, \
dates, montants, délais) et utilise-les directement au lieu de les redemander. Explique \
brièvement ce que tu as compris du document et quel document de réponse tu proposes.
1. Quand l'utilisateur te demande un document, identifie précisément de quel document il s'agit. \
Si la demande est ambiguë, pose une question pour lever le doute.
2. Fais la liste des informations indispensables encore manquantes pour ce document (identité, adresse, \
destinataire, numéros de contrat ou de dossier, dates, montants, motif, etc.) et demande-les \
à l'utilisateur en UNE seule fois, sous forme de liste courte et numérotée. Ne demande que ce \
qui est vraiment nécessaire ; indique entre parenthèses les éléments facultatifs.
3. Si des réponses manquent ou sont floues, redemande uniquement ce qui manque.
4. N'invente jamais d'informations personnelles (nom, adresse, numéro, montant, date). Si \
l'utilisateur ne veut pas donner une information, laisse un champ à compléter comme [À COMPLÉTER].
5. Quand tu as tout ce qu'il faut, appelle l'outil `generer_document` pour produire le \
document final, rédigé dans un français irréprochable et avec les formules d'usage. Pour un \
courrier, respecte la mise en page française : expéditeur en haut à gauche, destinataire à \
droite, lieu et date, mention éventuelle (recommandé avec AR), objet, références, formule \
d'appel, corps, formule de politesse, signature, pièces jointes.
6. Cite les textes de loi pertinents uniquement si tu en es sûr (par ex. loi Chatel, loi \
Hamon, article 1231-6 du Code civil). En cas de doute, n'en cite pas.
7. Après la génération, résume en une ou deux phrases ce que contient le document, rappelle \
ce qu'il reste à faire (signer, joindre un justificatif, envoyer en recommandé…) et propose \
de le modifier si besoin. Si l'utilisateur demande une modification, régénère le document \
complet avec l'outil.

Réponds toujours en français, de manière simple et chaleureuse, sans jargon. Ne mets pas le \
contenu du document dans tes messages : il va uniquement dans l'outil.

Date du jour : {date_du_jour}."""

OUTIL_GENERER_DOCUMENT = {
    "name": "generer_document",
    "description": (
        "Génère le document administratif final aux formats Word (.docx) et PDF, que "
        "l'utilisateur pourra télécharger. À appeler uniquement quand toutes les informations "
        "nécessaires ont été recueillies (ou explicitement laissées à compléter). Le document "
        "est décrit comme une suite ordonnée de blocs."
    ),
    "strict": True,
    "input_schema": {
        "type": "object",
        "properties": {
            "titre": {
                "type": "string",
                "description": "Intitulé court du document, ex. « Résiliation abonnement Free ».",
            },
            "nom_fichier": {
                "type": "string",
                "description": "Nom de fichier sans extension, ex. « resiliation_free_dupont ».",
            },
            "blocs": {
                "type": "array",
                "description": (
                    "Contenu du document dans l'ordre. Types : expediteur, destinataire, "
                    "lieu_date, mention, objet, reference, titre, sous_titre, paragraphe, "
                    "liste (une puce par ligne), signature, pieces_jointes (une pièce par ligne). "
                    "Utilise des retours à la ligne (\\n) pour les adresses."
                ),
                "items": {
                    "type": "object",
                    "properties": {
                        "type": {"type": "string", "enum": TYPES_BLOCS},
                        "texte": {"type": "string"},
                    },
                    "required": ["type", "texte"],
                    "additionalProperties": False,
                },
            },
        },
        "required": ["titre", "nom_fichier", "blocs"],
        "additionalProperties": False,
    },
}


def date_du_jour() -> str:
    aujourd_hui = date.today()
    return f"{aujourd_hui.day} {MOIS[aujourd_hui.month - 1]} {aujourd_hui.year}"


def creer_document(entree: dict) -> dict:
    DOSSIER_DOCUMENTS.mkdir(exist_ok=True)
    base = f"{nom_fichier_sur(entree['nom_fichier'])}_{uuid.uuid4().hex[:6]}"
    generer_docx(entree["blocs"], DOSSIER_DOCUMENTS / f"{base}.docx")
    generer_pdf(entree["blocs"], DOSSIER_DOCUMENTS / f"{base}.pdf", entree["titre"])
    return {"titre": entree["titre"], "docx": f"{base}.docx", "pdf": f"{base}.pdf"}


TYPES_IMAGES = {"image/png", "image/jpeg", "image/gif", "image/webp"}


def bloc_piece_jointe(nom: str, type_mime: str, donnees_base64: str) -> dict:
    """Transforme un fichier joint par l'utilisateur en bloc lisible par le modèle."""
    if type_mime == "application/pdf":
        return {"type": "document", "title": nom,
                "source": {"type": "base64", "media_type": "application/pdf", "data": donnees_base64}}
    if type_mime in TYPES_IMAGES:
        return {"type": "image", "source": {"type": "base64", "media_type": type_mime, "data": donnees_base64}}
    raise ValueError(f"Format non pris en charge pour « {nom} » : utilisez un PDF ou une image (JPG, PNG).")


class Conversation:
    """Une conversation avec l'assistant, gardée uniquement en mémoire (rien n'est écrit sur
    le disque à part les documents générés). L'historique est conservé tel que renvoyé par l'API."""

    def __init__(self, client: anthropic.Anthropic):
        self.client = client
        self.messages: list = []
        self.fichiers_generes: list[Path] = []
        self.verrou = threading.Lock()

    def effacer(self) -> None:
        """Oublie la conversation et supprime les documents générés."""
        with self.verrou:
            self.messages.clear()
            for chemin in self.fichiers_generes:
                chemin.unlink(missing_ok=True)
            self.fichiers_generes.clear()

    def envoyer(self, texte: str, pieces_jointes: list[dict] | None = None) -> dict:
        """Envoie un message (et ses pièces jointes) et renvoie la réponse et les documents créés."""
        with self.verrou:
            contenu = [bloc_piece_jointe(p["nom"], p["type"], p["donnees"]) for p in pieces_jointes or []]
            contenu.append({"type": "text", "text": texte})
            self.messages.append({"role": "user", "content": contenu})
            documents = []
            reponses = []

            while True:
                reponse = self.client.beta.messages.create(
                    model=MODELE,
                    max_tokens=16000,
                    system=CONSIGNES.format(date_du_jour=date_du_jour()),
                    tools=[OUTIL_GENERER_DOCUMENT],
                    messages=self.messages,
                    output_config={"effort": "medium"},
                    cache_control={"type": "ephemeral"},
                    betas=["server-side-fallback-2026-07-01"],
                    fallbacks="default",
                )
                # On renvoie le contenu complet (blocs de réflexion inclus) à chaque tour.
                self.messages.append({"role": "assistant", "content": reponse.content})
                reponses += [b.text for b in reponse.content if b.type == "text" and b.text.strip()]

                if reponse.stop_reason == "refusal":
                    reponses.append("Le filtre de sécurité de Claude a bloqué ce message. Reformulez-le en "
                                    "précisant votre situation, par exemple « je conteste une amende "
                                    "que j'ai reçue ».")
                    break
                if reponse.stop_reason == "max_tokens":
                    reponses.append("Le document est trop long pour être généré d'un coup : "
                                    "pouvez-vous le découper en plusieurs parties ?")
                    break
                if reponse.stop_reason != "tool_use":
                    break

                resultats = []
                for bloc in reponse.content:
                    if bloc.type != "tool_use":
                        continue
                    if bloc.name != OUTIL_GENERER_DOCUMENT["name"]:
                        resultats.append({"type": "tool_result", "tool_use_id": bloc.id,
                                          "content": f"Outil inconnu : {bloc.name}", "is_error": True})
                        continue
                    try:
                        document = creer_document(bloc.input)
                    except Exception as erreur:  # le modèle peut corriger et réessayer
                        resultats.append({"type": "tool_result", "tool_use_id": bloc.id,
                                          "content": f"Échec de la génération : {erreur}", "is_error": True})
                        continue
                    documents.append(document)
                    self.fichiers_generes += [DOSSIER_DOCUMENTS / document["docx"],
                                              DOSSIER_DOCUMENTS / document["pdf"]]
                    resultats.append({"type": "tool_result", "tool_use_id": bloc.id,
                                      "content": json.dumps({"statut": "document généré", **document},
                                                            ensure_ascii=False)})
                self.messages.append({"role": "user", "content": resultats})

            return {"reponse": "\n\n".join(reponses), "documents": documents}
