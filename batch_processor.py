"""batch_processor.py : gestionnaire de contexte pour traiter un CSV par lots."""

import csv
from contextlib import ExitStack
from datetime import datetime


class BatchError(Exception):
    """Erreur de lecture, d'écriture ou d'ouverture de fichier pendant le traitement."""


class BatchProcessor:
    def __init__(self, chemin_csv, chemin_journal="journal.log"):
        self.chemin_csv = chemin_csv
        self.chemin_journal = chemin_journal
        self.traitees = 0
        self._ligne_courante = 0

    # ------------------------------------------------------------------
    # Entrée dans le bloc with : ouverture des deux fichiers
    # ------------------------------------------------------------------
    def __enter__(self):
        try:
            # ExitStack garantit que le CSV est refermé si l'ouverture du
            # journal échoue (car __exit__ n'est pas appelé si __enter__ plante).
            with ExitStack() as pile:
                self._csv = pile.enter_context(
                    open(self.chemin_csv, "r", newline="", encoding="utf-8"))
                self._journal = pile.enter_context(
                    open(self.chemin_journal, "a", encoding="utf-8"))
                self._pile = pile.pop_all()
        except FileNotFoundError as e:
            raise BatchError(f"Fichier introuvable : {e.filename}") from e
        except OSError as e:
            raise BatchError(f"Impossible d'ouvrir {e.filename} : {e.strerror}") from e

        self._lecteur = csv.reader(self._csv)
        try:
            self._ecrire("INFO", f"Début du traitement de {self.chemin_csv}")
        except BatchError:
            self._pile.close()
            raise
        return self

    # ------------------------------------------------------------------
    # Sortie du bloc with : journal de fin + fermeture, même en cas d'erreur
    # ------------------------------------------------------------------
    def __exit__(self, exc_type, exc_value, traceback):
        try:
            if exc_type:
                lieu = (f"à la ligne {self._ligne_courante}" if self._ligne_courante
                        else "avant la première ligne")
                self._ecrire("ERROR",
                             f"Traitement interrompu {lieu} : {exc_type.__name__} — {exc_value}")
            self._ecrire("INFO", f"Fin du traitement ({self.traitees} ligne(s) traitée(s))")
        finally:
            self._pile.close()  # ferme le journal puis le CSV, quoi qu'il arrive
        return False  # l'exception éventuelle n'est pas masquée

    @property
    def fermes(self):
        return self._csv.closed and self._journal.closed

    # ------------------------------------------------------------------
    # Journal
    # ------------------------------------------------------------------
    def _ecrire(self, niveau, message):
        horodatage = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        try:
            self._journal.write(f"[{horodatage}] {niveau} {message}\n")
            self._journal.flush()  # le journal n'est pas perdu en cas de plantage
        except OSError as e:
            raise BatchError(f"Erreur d'écriture dans {self.chemin_journal} : {e}") from e

    # ------------------------------------------------------------------
    # Traitement ligne par ligne
    # ------------------------------------------------------------------
    def traiter(self, fonction):
        """Applique fonction(ligne) à chaque ligne non vide et renvoie les résultats."""
        resultats = []
        lignes = enumerate(self._lecteur, start=1)
        while True:
            try:
                numero, ligne = next(lignes)
            except StopIteration:
                break
            except (csv.Error, UnicodeDecodeError, OSError) as e:
                raise BatchError(f"Erreur de lecture du CSV : {e}") from e

            if not ligne:  # ligne vide : ignorée
                continue
            self._ligne_courante = numero
            self._ecrire("INFO", f"Début ligne {numero} : {ligne}")
            resultats.append(fonction(ligne))
            self.traitees += 1
            self._ecrire("INFO", f"Fin ligne {numero}")
        return resultats


# ---------------------------------------------------------------------------
# Traitement simulé d'une opération
# ---------------------------------------------------------------------------
def executer(ligne):
    nom, *args = ligne
    if nom == "addition":
        return int(args[0]) + int(args[1])
    if nom == "multiplication":
        return int(args[0]) * int(args[1])
    if nom == "division":
        return int(args[0]) / int(args[1])
    if nom == "affichage":
        return " ".join(args)
    raise ValueError(f"Opération inconnue : {nom}")


# ---------------------------------------------------------------------------
# Démonstration
# ---------------------------------------------------------------------------
def creer_csv(chemin, lignes):
    with open(chemin, "w", newline="", encoding="utf-8") as f:
        csv.writer(f).writerows(lignes)


if __name__ == "__main__":
    open("journal.log", "w").close()  # repart d'un journal vide

    print("=== 1. Traitement normal ===")
    creer_csv("operations.csv", [
        ["addition", "2", "3"],
        ["multiplication", "4", "5"],
        [],  # ligne vide : ignorée
        ["affichage", "Bonjour", "le", "monde"],
    ])
    with BatchProcessor("operations.csv") as lot:
        resultats = lot.traiter(executer)
    print("Résultats :", resultats)
    print("Fichiers fermés :", lot.fermes)

    print("\n=== 2. Erreur pendant le traitement ===")
    creer_csv("erreurs.csv", [["addition", "1", "1"], ["division", "1", "0"]])
    try:
        with BatchProcessor("erreurs.csv") as lot:
            lot.traiter(executer)
    except ZeroDivisionError as e:
        print("Erreur propagée :", e)
    print("Fichiers fermés :", lot.fermes)

    print("\n=== 3. Fichier CSV introuvable ===")
    try:
        with BatchProcessor("inexistant.csv"):
            pass
    except BatchError as e:
        print("Erreur :", e)

    print("\n=== 4. Erreur de lecture (fichier illisible) ===")
    with open("illisible.csv", "wb") as f:
        f.write(b"addition,1,2\n\xff\xfe\n")  # octets invalides en UTF-8
    try:
        with BatchProcessor("illisible.csv") as lot:
            lot.traiter(executer)
    except BatchError as e:
        print("Erreur :", e)
    print("Fichiers fermés :", lot.fermes)

    print("\n=== Contenu de journal.log ===")
    with open("journal.log", encoding="utf-8") as f:
        print(f.read(), end="")