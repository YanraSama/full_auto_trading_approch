import threading
import win32pipe, win32file, pywintypes
from asyncio import sleep
import time
import numpy as np
import joblib
import json

NB_SLOTS = 8 
PIPE = r'\\.\pipe\PipeXgboost'
ENCODING = "utf-8"
_client_count = 0
_count_lock = threading.Lock()

FEATURES = [
        'day_of_week', 'hour', 'minutes', 'trend',
        'rr', 'side', 'anticipation', 'chart_patern', 'strat_trend',
        'patern_candle', 'analyse_area', 'hedge_strat', 'sma_50',
        'sma_200', 'alignement_tendances', 'vol_rel', 'bollinger', 'width_BB', 
        'atr', 'rsi',
    ]

package = None

def process(msg: str) -> str:
    if msg == "PROCESSING TEST..":
        msg = "processing test completed"
        return msg, 1

    elif "asset/" in msg:
        new_msg = msg.replace("asset/","")
        return f"xgboost_model_v3_package{new_msg}.pkl", 2

    else: 

        model = package['model']
        feature_cols = package['features']
        optimal_threshold = package['optimal_threshold']

        data = json.loads(msg) 

        row =[float(data[f]) for f in feature_cols]
        X = np.array([row])

        print (X)
        proba = float(model.predict_proba(X)[0, 1])

        signal = 1 if proba >= optimal_threshold else 0

        return json.dumps({
            "features_used": len(feature_cols),
            "proba": round(proba, 4),
            "signal": signal
        }, separators=(",", ":")),3

def handle_client(pipe, num):
    buf = b""
    global package

    try:
        while True:
            _, data = win32file.ReadFile(pipe, 4096)       # lecture par blocs
            buf += data
            while b"\n" in buf:                             # une ligne = un message
                raw, buf = buf.split(b"\n", 1)
                msg = raw.decode(ENCODING, errors="replace").strip()   # bytes -> str
                print(f"[client {num}] <- {msg}")
                res, step  = process(msg)
                reply = res + "\n"                 # str
                if step == 2:
                    filename = res
                    package = joblib.load(filename)
                    reply = json.dumps({
                        "status": "success",
                        "asset": msg,
                        "filename": res
                    }, separators=(",", ":")) + "\n"
                win32file.WriteFile(pipe, reply.encode(ENCODING))      # str -> bytes
    except pywintypes.error as e:
        if e.winerror == 109:
            print(f"[client {num}] déconnecté (normal)")
        else:                                                                                                                                                                                                                                                       
            print(f"[client {num}] erreur :", e)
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
            win32pipe.PIPE_TYPE_BYTE | win32pipe.PIPE_READMODE_BYTE | win32pipe.PIPE_WAIT,
            win32pipe.PIPE_UNLIMITED_INSTANCES,
            65536, 65536, 0, None)
        try:
            win32pipe.ConnectNamedPipe(pipe, None)
        except pywintypes.error as e:
            if e.winerror != 535:                 # 535 = client déjà connecté : normal
                print(f"[listener {slot}] erreur ConnectNamedPipe :", e, flush=True)
                win32file.CloseHandle(pipe)
                time.sleep(0.1)
                continue

        with _count_lock:
            _client_count += 1
            num = _client_count
        print(f"EA #{num} connecté", flush=True)

        # le client est servi dans son propre thread ;
        # ce listener recrée immédiatement une instance libre
        threading.Thread(target=handle_client, args=(pipe, num), daemon=True).start()



def main():
    print(f"Serveur prêt, {NB_SLOTS} instances en attente", flush=True)
    for slot in range(NB_SLOTS):
        threading.Thread(target=listener, args=(slot,), daemon=True).start()
    while True:
        try:
            time.sleep(1) 
        except KeyboardInterrupt:
            print("Arrêt manuel")
            break

if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("Arrêt manuel")