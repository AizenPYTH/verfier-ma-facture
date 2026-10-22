"""Mise en forme des documents administratifs en Word (.docx) et PDF."""

import re
import unicodedata
from pathlib import Path

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Cm, Pt
from reportlab.lib.enums import TA_CENTER, TA_JUSTIFY, TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import cm
from reportlab.platypus import ListFlowable, ListItem, Paragraph, SimpleDocTemplate, Spacer
from xml.sax.saxutils import escape

# Types de blocs que l'IA peut utiliser pour décrire un document.
TYPES_BLOCS = [
    "expediteur",    # coordonnées de l'expéditeur (en haut à gauche)
    "destinataire",  # coordonnées du destinataire (à droite)
    "lieu_date",     # « Fait à Paris, le 22 octobre 2026 » (à droite)
    "mention",       # ex. « Lettre recommandée avec accusé de réception »
    "objet",         # ligne « Objet : ... »
    "reference",     # références : n° de contrat, n° client, etc.
    "titre",         # titre centré (attestation, contrat, ...)
    "sous_titre",    # intertitre (Article 1, ...)
    "paragraphe",    # texte courant
    "liste",         # une puce par ligne
    "signature",     # bloc signature (à droite)
    "pieces_jointes",  # liste des pièces jointes, une par ligne
]


def nom_fichier_sur(nom: str) -> str:
    """Transforme un nom libre en nom de fichier sans accents ni caractères spéciaux."""
    nom = unicodedata.normalize("NFKD", nom).encode("ascii", "ignore").decode()
    nom = re.sub(r"[^A-Za-z0-9_-]+", "_", nom).strip("_")
    return (nom or "document")[:80]


def _lignes(texte: str) -> list[str]:
    return [ligne for ligne in texte.splitlines() if ligne.strip()]


def generer_docx(blocs: list[dict], chemin: Path) -> None:
    doc = Document()
    section = doc.sections[0]
    section.page_height, section.page_width = Cm(29.7), Cm(21)
    for marge in ("left_margin", "right_margin", "top_margin", "bottom_margin"):
        setattr(section, marge, Cm(2.5))

    style = doc.styles["Normal"]
    style.font.name = "Calibri"
    style.font.size = Pt(11)

    def paragraphe(texte="", alignement=None, gras=False, taille=None, apres=6, retrait_gauche=None):
        p = doc.add_paragraph()
        lignes = texte.split("\n")
        for i, ligne in enumerate(lignes):
            run = p.add_run(ligne)
            run.bold = gras
            if taille:
                run.font.size = Pt(taille)
            if i < len(lignes) - 1:
                run.add_break()
        if alignement is not None:
            p.alignment = alignement
        if retrait_gauche is not None:
            p.paragraph_format.left_indent = retrait_gauche
        p.paragraph_format.space_after = Pt(apres)
        return p

    for bloc in blocs:
        type_bloc, texte = bloc["type"], bloc["texte"].strip()
        if type_bloc == "expediteur":
            paragraphe(texte, apres=18)
        elif type_bloc == "destinataire":
            paragraphe(texte, retrait_gauche=Cm(9), apres=18)
        elif type_bloc == "lieu_date":
            paragraphe(texte, alignement=WD_ALIGN_PARAGRAPH.RIGHT, apres=18)
        elif type_bloc == "mention":
            paragraphe(texte, gras=True, apres=12)
        elif type_bloc == "objet":
            if not texte.lower().startswith("objet"):
                texte = f"Objet : {texte}"
            paragraphe(texte, gras=True, apres=12)
        elif type_bloc == "reference":
            paragraphe(texte, apres=12)
        elif type_bloc == "titre":
            paragraphe(texte.upper(), alignement=WD_ALIGN_PARAGRAPH.CENTER, gras=True, taille=16, apres=18)
        elif type_bloc == "sous_titre":
            paragraphe(texte, gras=True, taille=12, apres=6)
        elif type_bloc == "liste":
            for ligne in _lignes(texte):
                p = doc.add_paragraph(ligne.lstrip("-•* ").strip(), style="List Bullet")
                p.paragraph_format.space_after = Pt(2)
        elif type_bloc == "pieces_jointes":
            paragraphe("Pièces jointes :", gras=True, apres=2)
            for ligne in _lignes(texte):
                p = doc.add_paragraph(ligne.lstrip("-•* ").strip(), style="List Bullet")
                p.paragraph_format.space_after = Pt(2)
        elif type_bloc == "signature":
            doc.add_paragraph()
            paragraphe(texte, retrait_gauche=Cm(9), apres=48)
        else:  # paragraphe
            paragraphe(texte, alignement=WD_ALIGN_PARAGRAPH.JUSTIFY)

    doc.save(chemin)


def generer_pdf(blocs: list[dict], chemin: Path, titre: str) -> None:
    base = ParagraphStyle("base", fontName="Helvetica", fontSize=11, leading=15, spaceAfter=6)
    styles = {
        "expediteur": ParagraphStyle("exp", parent=base, spaceAfter=18),
        "destinataire": ParagraphStyle("dest", parent=base, leftIndent=9 * cm, spaceAfter=18),
        "lieu_date": ParagraphStyle("date", parent=base, alignment=TA_RIGHT, spaceAfter=18),
        "mention": ParagraphStyle("mention", parent=base, fontName="Helvetica-Bold", spaceAfter=12),
        "objet": ParagraphStyle("objet", parent=base, fontName="Helvetica-Bold", spaceAfter=12),
        "reference": ParagraphStyle("ref", parent=base, spaceAfter=12),
        "titre": ParagraphStyle(
            "titre", parent=base, fontName="Helvetica-Bold", fontSize=16, leading=20,
            alignment=TA_CENTER, spaceAfter=18,
        ),
        "sous_titre": ParagraphStyle("st", parent=base, fontName="Helvetica-Bold", fontSize=12, spaceBefore=6),
        "paragraphe": ParagraphStyle("p", parent=base, alignment=TA_JUSTIFY),
        "signature": ParagraphStyle("sig", parent=base, leftIndent=9 * cm, spaceBefore=18, spaceAfter=48),
    }
    gras = ParagraphStyle("gras", parent=base, fontName="Helvetica-Bold", spaceAfter=2)

    def html(texte: str) -> str:
        return escape(texte).replace("\n", "<br/>")

    def puces(texte: str) -> ListFlowable:
        elements = [ListItem(Paragraph(html(l.lstrip("-•* ").strip()), base)) for l in _lignes(texte)]
        return ListFlowable(elements, bulletType="bullet", leftIndent=14)

    contenu = []
    for bloc in blocs:
        type_bloc, texte = bloc["type"], bloc["texte"].strip()
        if type_bloc == "liste":
            contenu.append(puces(texte))
        elif type_bloc == "pieces_jointes":
            contenu += [Paragraph("Pièces jointes :", gras), puces(texte)]
        else:
            if type_bloc == "objet" and not texte.lower().startswith("objet"):
                texte = f"Objet : {texte}"
            if type_bloc == "titre":
                texte = texte.upper()
            contenu.append(Paragraph(html(texte), styles.get(type_bloc, styles["paragraphe"])))
        contenu.append(Spacer(1, 2))

    SimpleDocTemplate(
        str(chemin), pagesize=A4, title=titre,
        leftMargin=2.5 * cm, rightMargin=2.5 * cm, topMargin=2.5 * cm, bottomMargin=2.5 * cm,
    ).build(contenu)
