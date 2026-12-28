"""
Serveur named pipe MT4 <-> XGBoost.

- Un thread par EA connecté, avec son propre état (modèle, actif) : plus aucune
  variable globale partagée entre EA, donc plus de conflit de modèle.
- Cache des modèles : un chargement par actif, rechargé si le .pkl change.
- Identifiant de requête (champ "id") renvoyé tel quel dans la réponse : l'EA peut
  vérifier que la réponse correspond bien à sa requête.
- Champ "asset" optionnel dans la requête : refusé si différent de l'actif chargé.
- Toute erreur renvoie un JSON {"status":"error",...} sans champ "signal" :
  l'EA doit traiter cette réponse comme "ne pas trader".
"""
import json
import math
import os
import re
import threading
import time
import traceback

import joblib
import pandas as pd
import pywintypes
import win32file
import win32pipe

PIPE = r"\\.\pipe\PipeXgboost"
ENCODING = "utf-8"
NB_LISTENERS = 16              # instances toujours en attente (ce n'est PAS une limite d'EA)
MAX_LINE_BYTES = 1_000_000    # protection : message sans fin de ligne
VERBOSE = False               # True pour afficher chaque message reçu

# Dossier du script : les .pkl sont cherchés ici, quel que soit le répertoire de lancement
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
ASSET_RE = re.compile(r"[A-Za-z0-9_.\-]+")

# Refuse les connexions venant du réseau (un named pipe peut sinon être joint via SMB)
PIPE_MODE = (
    win32pipe.PIPE_TYPE_BYTE
    | win32pipe.PIPE_READMODE_BYTE
    | win32pipe.PIPE_WAIT
    | getattr(win32pipe, "PIPE_REJECT_REMOTE_CLIENTS", 0x8)
)

MODELS = {}                   # actif -> {"package", "lock", "mtime", "filename"}
MODELS_LOCK = threading.Lock()
_client_count = 0
_count_lock = threading.Lock()


def log(msg):
    print(msg, flush=True)


# --------------------------------------------------------------------------- modèles
def load_model(name):
    """Renvoie l'entrée de cache du modèle, rechargé si le fichier a changé."""
    filename = f"xgboost_model_v3_package{name}.pkl"
    path = os.path.join(BASE_DIR, filename)
    mtime = os.path.getmtime(path)                      # FileNotFoundError si absent

    with MODELS_LOCK:
        entry = MODELS.get(name)
        if entry is None or entry["mtime"] != mtime:
            package = joblib.load(path)
            entry = {
                "package": package,
                "lock": threading.Lock(),               # une prédiction à la fois par modèle
                "mtime": mtime,
                "filename": filename,
            }
            MODELS[name] = entry
            log(f"Modèle chargé : {filename}")
    return entry


# --------------------------------------------------------------------------- réponses
def reply_json(payload, rid=None):
    if rid is not None:
        payload["id"] = rid                             # id en dernier champ
    return json.dumps(payload, separators=(",", ":"))


def error(message, rid=None):
    return reply_json({"status": "error", "error": message}, rid)


# --------------------------------------------------------------------------- traitement
def process(msg, state):
    """Traite un message et renvoie toujours une str (la réponse, sans le \\n final)."""

    if msg == "PROCESSING TEST..":
        return "processing test completed"

    # ---- chargement du modèle d'un actif
    if msg.startswith("asset/"):
        name = msg[len("asset/"):].strip()
        if not ASSET_RE.fullmatch(name):
            return error("nom d'actif invalide")
        try:
            entry = load_model(name)
        except FileNotFoundError:
            return error(f"modele introuvable pour {name}")
        if entry["package"].get("model") is None:
            return error(f"modele vide pour {name} (donnees insuffisantes a l'entrainement)")

        state["entry"] = entry                          # propre à CE client
        state["asset"] = name
        return reply_json({
            "status": "success",
            "asset": name,
            "filename": entry["filename"],
        })

    # ---- prédiction
    try:
        data = json.loads(msg)
    except json.JSONDecodeError as e:
        return error(f"JSON invalide: {e.msg}")
    if not isinstance(data, dict):
        return error("JSON attendu : un objet")

    rid = data.get("id")

    entry = state.get("entry")
    if entry is None:
        return error("aucun modele charge : envoyer asset/XXX d'abord", rid)

    req_asset = data.get("asset")
    if req_asset is not None and req_asset != state["asset"]:
        return error(f"actif different : requete={req_asset} modele={state['asset']}", rid)

    package = entry["package"]
    cols = package["features"]

    missing = [f for f in cols if f not in data]
    if missing:
        return error("features manquantes: " + ",".join(missing), rid)

    try:
        row = [float(data[f]) for f in cols]
    except (TypeError, ValueError):
        return error("valeur de feature non numerique", rid)
    if not all(math.isfinite(v) for v in row):
        return error("valeur de feature invalide (NaN ou infini)", rid)

    X = pd.DataFrame([row], columns=cols)               # noms de colonnes vérifiés par XGBoost
    with entry["lock"]:
        proba = float(package["model"].predict_proba(X)[0, 1])
    signal = 1 if proba >= package["optimal_threshold"] else 0

    if VERBOSE:
        log(f"[{state['asset']}] proba={proba:.4f} signal={signal}")

    return reply_json({
        "features_used": len(cols),
        "proba": round(proba, 4),
        "signal": signal,
    }, rid)


# --------------------------------------------------------------------------- clients
def handle_client(pipe, num):
    buf = b""
    state = {}                                          # état propre à cet EA

    try:
        while True:
            _, data = win32file.ReadFile(pipe, 4096)
            buf += data

            if b"\n" not in buf and len(buf) > MAX_LINE_BYTES:
                log(f"[client {num}] message trop long sans fin de ligne : déconnexion")
                break

            while b"\n" in buf:
                raw, buf = buf.split(b"\n", 1)
                msg = raw.decode(ENCODING, errors="replace").strip()
                if not msg:
                    continue
                if VERBOSE:
                    log(f"[client {num}] <- {msg}")

                try:
                    reply = process(msg, state)
                except Exception as e:                  # une erreur ne doit pas couper la connexion
                    traceback.print_exc()
                    reply = error(f"{type(e).__name__}: {e}")

                win32file.WriteFile(pipe, (reply + "\n").encode(ENCODING))

    except pywintypes.error as e:
        if e.winerror == 109:
            log(f"[client {num}] déconnecté (normal)")
        else:
            log(f"[client {num}] erreur : {e}")
    finally:
        try:
            win32pipe.DisconnectNamedPipe(pipe)
        except pywintypes.error:
            pass
        win32file.CloseHandle(pipe)


def listener(slot):
    global _client_count
    while True:
        pipe = win32pipe.CreateNamedPipe(
            PIPE,
            win32pipe.PIPE_ACCESS_DUPLEX,
            PIPE_MODE,
            win32pipe.PIPE_UNLIMITED_INSTANCES,
            65536, 65536, 0, None)
        try:
            win32pipe.ConnectNamedPipe(pipe, None)
        except pywintypes.error as e:
            if e.winerror != 535:                       # 535 = client déjà connecté : normal
                log(f"[listener {slot}] erreur ConnectNamedPipe : {e}")
                win32file.CloseHandle(pipe)
                time.sleep(0.1)
                continue

        with _count_lock:
            _client_count += 1
            num = _client_count
        log(f"EA #{num} connecté")

        # le client est servi dans son propre thread ; ce listener recrée aussitôt une instance libre
        threading.Thread(target=handle_client, args=(pipe, num), daemon=True).start()


def main():
    log(f"Serveur prêt ({NB_LISTENERS} instances en attente) sur {PIPE}")
    for slot in range(NB_LISTENERS):
        threading.Thread(target=listener, args=(slot,), daemon=True).start()
    while True:
        time.sleep(1)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        log("Arrêt manuel")