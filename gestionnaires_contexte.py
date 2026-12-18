"""gestionnaires_contexte.py : __enter__/__exit__, contextlib et ExitStack."""

import sqlite3
import tempfile
from contextlib import ExitStack, contextmanager, suppress
from pathlib import Path


# ===========================================================================
# Partie 1 : gestion manuelle avec __enter__ et __exit__
# ===========================================================================
class TempFileWriter:
    def __enter__(self):
        self.filepath = Path("temp.txt")
        self.f = self.filepath.open("w", encoding="utf-8")
        return self.f

    def __exit__(self, exc_type, exc_val, exc_tb):
        # Le nettoyage a lieu même si une exception s'est produite dans le with
        try:
            self.f.close()
        finally:
            self.filepath.unlink(missing_ok=True)
        return False  # ne pas masquer l'exception éventuelle


# ===========================================================================
# Partie 2 : contextlib.contextmanager
# ===========================================================================
@contextmanager
def temp_file():
    path = Path("temp.txt")
    f = path.open("w", encoding="utf-8")
    try:
        yield f
    finally:
        f.close()
        path.unlink(missing_ok=True)


# ===========================================================================
# Extension 1 : logs automatiques d'ouverture / fermeture
# ===========================================================================
@contextmanager
def journalise(nom):
    print(f"[LOG] ouverture : {nom}")
    try:
        yield
    except Exception as e:
        print(f"[LOG] erreur dans '{nom}' : {type(e).__name__}: {e}")
        raise
    finally:
        print(f"[LOG] fermeture : {nom}")


# ===========================================================================
# Extension 2 : connexion à une base de données (commit / rollback / close)
# ===========================================================================
class ConnexionBD:
    def __init__(self, chemin):
        self.chemin = chemin

    def __enter__(self):
        self.conn = sqlite3.connect(self.chemin)
        return self.conn

    def __exit__(self, exc_type, exc_val, exc_tb):
        try:
            if exc_type is None:
                self.conn.commit()      # tout s'est bien passé
            else:
                self.conn.rollback()    # erreur : on annule les modifications
        finally:
            self.conn.close()           # dans tous les cas, on ferme
        return False


# ===========================================================================
# Extension 3 : reprise sur exception (l'erreur est ignorée, le programme continue)
# ===========================================================================
class IgnorerErreurs:
    def __init__(self, *types):
        self.types = types or (Exception,)

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        if exc_type is not None and issubclass(exc_type, self.types):
            print(f"[REPRISE] erreur ignorée : {exc_type.__name__}: {exc_val}")
            return True   # True = l'exception est absorbée
        return False      # sinon elle continue de se propager


# ===========================================================================
# Démonstrations
# ===========================================================================
def demo_partie1():
    print("=== Partie 1 : TempFileWriter ===")
    with TempFileWriter() as f:
        f.write("Contenu temporaire\n")
        f.flush()
        print("Pendant le with, temp.txt existe :", Path("temp.txt").exists())
    print("Après le with, temp.txt existe :", Path("temp.txt").exists())

    try:
        with TempFileWriter() as f:
            f.write("x")
            raise ValueError("incident")
    except ValueError as e:
        print("Erreur propagée :", e)
    print("Fichier supprimé malgré l'erreur :", not Path("temp.txt").exists())


def demo_partie2():
    print("\n=== Partie 2 : contextmanager ===")
    with temp_file() as f:
        f.write("Autre test\n")
        f.flush()
        print("Pendant le with, temp.txt existe :", Path("temp.txt").exists())
    print("Après le with, temp.txt existe :", Path("temp.txt").exists())


def demo_partie3():
    print("\n=== Partie 3 : ExitStack ===")
    noms = ["a.txt", "b.txt", "c.txt"]
    with ExitStack() as stack:
        # Ressources hétérogènes : un dossier temporaire puis trois fichiers
        dossier = Path(stack.enter_context(tempfile.TemporaryDirectory()))
        fichiers = [stack.enter_context((dossier / nom).open("w", encoding="utf-8"))
                    for nom in noms]
        for f in fichiers:
            f.write("test\n")
        print("Fichiers ouverts :", len(fichiers))
    # Sortie en ordre inverse : fichiers fermés, puis dossier supprimé
    print("Tous fermés :", all(f.closed for f in fichiers))
    print("Dossier temporaire supprimé :", not dossier.exists())

    # Cas d'erreur : le 2e fichier est impossible à ouvrir
    with tempfile.TemporaryDirectory() as d:
        chemins = [Path(d) / "a.txt", Path(d) / "inexistant" / "b.txt", Path(d) / "c.txt"]
        ouverts = []
        try:
            with ExitStack() as stack:
                for p in chemins:
                    ouverts.append(stack.enter_context(p.open("w", encoding="utf-8")))
        except OSError as e:
            print("Erreur :", type(e).__name__)
        print("Ouverts avant l'erreur :", len(ouverts))
        print("Tous fermés :", all(f.closed for f in ouverts))


def demo_extensions():
    print("\n=== Extension 1 : logs ===")
    with journalise("fichier temporaire"), temp_file() as f:
        f.write("avec logs\n")
    try:
        with journalise("opération risquée"):
            raise ValueError("oups")
    except ValueError:
        print("(erreur propagée)")

    print("\n=== Extension 2 : base de données ===")
    with tempfile.TemporaryDirectory() as d:
        chemin = str(Path(d) / "test.db")
        with ConnexionBD(chemin) as conn:
            conn.execute("CREATE TABLE clients (nom TEXT)")
            conn.execute("INSERT INTO clients VALUES ('Alice')")
        try:
            with ConnexionBD(chemin) as conn:
                conn.execute("INSERT INTO clients VALUES ('Bob')")
                raise RuntimeError("panne simulée")
        except RuntimeError as e:
            print("Erreur :", e)
        with ConnexionBD(chemin) as conn:
            print("Clients enregistrés :", [r[0] for r in conn.execute("SELECT nom FROM clients")])

    print("\n=== Extension 3 : reprise sur exception ===")
    with IgnorerErreurs(ZeroDivisionError):
        1 / 0
    print("Le programme continue")

    try:
        with IgnorerErreurs(ZeroDivisionError):
            int("abc")
    except ValueError:
        print("Erreur non ignorée (propagée) : ValueError")

    with suppress(FileNotFoundError):   # équivalent standard de contextlib
        Path("inexistant.txt").unlink()
    print("suppress : fichier absent ignoré")


if __name__ == "__main__":
    demo_partie1()
    demo_partie2()
    demo_partie3()
    demo_extensions()