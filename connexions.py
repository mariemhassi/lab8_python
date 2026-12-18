"""connexions.py : ConnectionManager, ExitStack et journalisation automatique."""

import threading
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
from datetime import datetime
from pathlib import Path


# ===========================================================================
# Partie 1 : ConnectionManager
# ===========================================================================
class ConnectionManager:
    def __init__(self, service_name):
        self.service_name = service_name
        self.connecte = False  # ajouté pour pouvoir vérifier l'état dans la démo

    def __enter__(self):
        self.connecte = True
        print(f"[{datetime.now()}] Connexion à {self.service_name} établie.")
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        self.connecte = False
        print(f"[{datetime.now()}] Déconnexion de {self.service_name}.")
        if exc_type:
            print(f"Erreur détectée : {exc_type.__name__} — {exc_value}")
        # Retourne None : l'exception éventuelle continue de se propager


# ===========================================================================
# Extension 1 et 2 : Logger (timestamp automatique) + Mixin de journalisation
# ===========================================================================
class Logger:
    def __init__(self, chemin):
        self.chemin = chemin
        self._verrou = threading.Lock()  # écriture sûre depuis plusieurs threads

    def __enter__(self):
        self._f = open(self.chemin, "a", encoding="utf-8")
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        self._f.close()

    def ecrire(self, message, niveau="INFO"):
        with self._verrou:
            self._f.write(f"[{datetime.now():%Y-%m-%d %H:%M:%S}] {niveau} {message}\n")
            self._f.flush()


class LogMixin:
    """Ajoute une méthode log() à toute classe qui possède un attribut logger."""

    def log(self, message, niveau="INFO"):
        self.logger.ecrire(message, niveau)


class ConnectionLoguee(LogMixin, ConnectionManager):
    def __init__(self, service_name, logger):
        super().__init__(service_name)
        self.logger = logger

    def __enter__(self):
        resultat = super().__enter__()
        self.log(f"Connexion à {self.service_name}")
        return resultat

    def __exit__(self, exc_type, exc_value, traceback):
        if exc_type:
            self.log(f"{exc_type.__name__} — {exc_value}", "ERROR")
        self.log(f"Déconnexion de {self.service_name}")
        return super().__exit__(exc_type, exc_value, traceback)


# ===========================================================================
# Démonstrations
# ===========================================================================
def demo_partie1():
    print("=== Partie 1 : ConnectionManager ===")
    with ConnectionManager("Serveur X") as conn:
        print("Travail en cours sur", conn.service_name)

    try:
        with ConnectionManager("Service Z"):
            1 / 0
    except ZeroDivisionError:
        print("(l'erreur a bien été propagée)")


def demo_partie2():
    print("\n=== Partie 2 : ExitStack + fichier de logs ===")
    Path("log.txt").unlink(missing_ok=True)
    with ExitStack() as stack:
        log = stack.enter_context(open("log.txt", "a", encoding="utf-8"))
        conn = stack.enter_context(ConnectionManager("Serveur X"))
        log.write(f"[{datetime.now()}] Tâche effectuée sur {conn.service_name}\n")
    print("Contenu de log.txt :")
    print(Path("log.txt").read_text(encoding="utf-8"), end="")


def demo_partie3():
    print("\n=== Partie 3 : simulation d'erreur ===")
    try:
        with ExitStack() as stack:
            log = stack.enter_context(open("log.txt", "a", encoding="utf-8"))
            conn = stack.enter_context(ConnectionManager("Base Y"))
            raise RuntimeError("Erreur de traitement")
    except RuntimeError as e:
        print(f"Exception reçue à l'extérieur : {type(e).__name__} — {e}")
    print("Fichier de log fermé :", log.closed)
    print("Connexion encore active :", conn.connecte)


def demo_extensions():
    print("\n=== Extensions 1 et 2 : Logger + Mixin ===")
    Path("journal.log").unlink(missing_ok=True)
    with Logger("journal.log") as logger:
        with ConnectionLoguee("Serveur Z", logger):
            logger.ecrire("Traitement en cours")
        try:
            with ConnectionLoguee("Base W", logger):
                raise ValueError("Données invalides")
        except ValueError:
            print("(erreur propagée)")
    print("Contenu de journal.log :")
    print(Path("journal.log").read_text(encoding="utf-8"), end="")

    print("\n=== Extension 3 : plusieurs connexions avec ExitStack ===")
    services = ["Serveur A", "Serveur B", "Serveur C"]
    try:
        with ExitStack() as stack:
            for service in services:
                stack.enter_context(ConnectionManager(service))
            raise RuntimeError("Panne pendant le traitement")
    except RuntimeError:
        print("(toutes les connexions ont été fermées, en ordre inverse)")

    print("\n=== Extension 3 : connexions en parallèle (threads) ===")
    Path("parallele.log").unlink(missing_ok=True)

    def traiter(service, logger):
        with ConnectionLoguee(service, logger):
            time.sleep(0.1)  # simule un traitement
        return service

    with Logger("parallele.log") as logger:
        with ThreadPoolExecutor(max_workers=3) as pool:
            resultats = list(pool.map(lambda s: traiter(s, logger), services))
    print("Services traités :", resultats)
    lignes = Path("parallele.log").read_text(encoding="utf-8").splitlines()
    print("Lignes dans le journal :", len(lignes))


if __name__ == "__main__":
    demo_partie1()
    demo_partie2()
    demo_partie3()
    demo_extensions()