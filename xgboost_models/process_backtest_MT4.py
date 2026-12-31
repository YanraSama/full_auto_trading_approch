import subprocess
import os
import time
import shutil
import random
import pandas as pd
import threading
from datetime import date
from datetime import datetime
from dateutil.relativedelta import relativedelta
import shutil
from pathlib import Path
from xgboost_learning_machine_V3 import learning_data_classifier
#from xgboost_learning_machine_optuna import learning_data_classifier
from backtest_models import add_signal
import numpy as np
from pathlib import Path
import joblib
import requests
from dotenv import load_dotenv
from itertools import pairwise

TELEGRAM_TOKEN = '8683705858:AAG8wu7H7GMKccksLQFxiXsGlq63h1PYUPU'
TELEGRAM_CHAT_ID = '8483503112'

assets_config = {}
assets_erased = []

def send_telegram(message):

    url = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage"

    payload = {
        "chat_id": TELEGRAM_CHAT_ID,
        "text": message
    }

    try:
        requests.post(url, json=payload)
    except Exception as e:
        print("Erreur Telegram :", e)
 


def file_in_list(file_opti_base, info_opti_base, is_it_base_file, strip_or_no = True):
    with open(file_opti_base) as base:
        for line in base:
            line_modified = line.strip()
            if strip_or_no == False:
                line_modified = line

            if ( not (',' in line.strip()) ) and ( is_it_base_file == True ):
                info_opti_base.append([])

            if is_it_base_file == True :
                info_opti_base[-1].append(line_modified)
            
            else:
                info_opti_base.append(line_modified)


def modify_text_file(path_file_start, lists, no_take_raw_file = True):
    info_file_start = []
    verify = 0

    print("Modifie ce fichier : ", path_file_start)

    file_in_list(path_file_start, info_file_start, False, no_take_raw_file)

    for cell in range(len(info_file_start)):
        for info_s in lists:
            if ( info_file_start[cell].split("=")[0] ) == info_s[0]:
                info_file_start[cell] = info_file_start[cell].split("=")[0] + "=" + str(info_s[1])
                verify += 1

    if ( verify < len(lists) ):
        print("nbr : ", verify, "    ", len(lists))
        raise ValueError("Des valeurs n'ont pas été modifiés !!!!")

    if ( os.path.exists(path_file_start) ):
        os.remove(path_file_start)

    with open(path_file_start, 'w') as start_f:
        for z in range(len(info_file_start)):
            if z < (len(info_file_start)-1) and no_take_raw_file == True:
                info_file_start[z] = info_file_start[z]+'\n'

            start_f.write(info_file_start[z])

def déplacer_fichier(source, destination, file_src):
    buffer = 0
    for f in source.glob(file_src):
        if f.is_file():
            shutil.copy2(f, destination / f.name)
            print(f"Copié : {f.name}")
            buffer += 1
    return buffer

#-------------------------------------------------------------------------------------------------------------

def find_good_folder (dossier_principal, under_folder, which_terminal = False, asset_ = ""):
    dossier_look_for  = ""

    for dossier in os.listdir(dossier_principal):
        chemin_dossier = os.path.join(dossier_principal, dossier)
        print("DANS  : ", chemin_dossier)

        if os.path.isdir(chemin_dossier):
            if which_terminal == False:
                try:
                    for sous_dossier in os.listdir(chemin_dossier):
                        chemin_fichier = os.path.join(chemin_dossier, sous_dossier)

                        if os.path.isdir(chemin_fichier):
                            if (sous_dossier == under_folder):
                                dossier_look_for = chemin_dossier.split(dossier_principal)[-1]
                                print(sous_dossier, "   ", chemin_dossier, "  -->", dossier_look_for)
                                return dossier_look_for

                except PermissionError:
                    continue

            elif os.path.exists(chemin_dossier + r"\asset.txt") == True :
                with open(chemin_dossier + r"\asset.txt") as chem:
                    for line in chem:
                        if line.strip() == asset_: 
                            with open(chemin_dossier + r"\origin.txt", "r", encoding="utf-16") as origin:
                                for path_o in origin:
                                    dossier_look_for = ( chemin_dossier.split(dossier_principal)[-1], path_o.strip() )
                                    print(dossier_look_for[0], "----", dossier_look_for[1])
                                    return dossier_look_for

    if dossier_look_for == "":
        raise ValueError("Dossier introuvable  -->", dossier_principal, " ", under_folder, "  ",  which_terminal, " ", asset_)

#-------------------------------------------------------------------------------------------------------------

def process_MT4(test_asset, spread):
    path_absolute              = r"C:\Users"
    folder_in_users            = find_good_folder(path_absolute, "full_auto_trading_approch")
    folder_in_project          = find_good_folder(path_absolute + folder_in_users, "xgboost_models")
    path_num                   = find_good_folder(path_absolute + folder_in_users + r"\AppData\Roaming\MetaQuotes\Terminal", "start")
    path_launch                = find_good_folder(path_absolute + folder_in_users + r"\AppData\Roaming\MetaQuotes\Terminal", "launch")
    path_file_set              = path_absolute + folder_in_users + r"\AppData\Roaming\MetaQuotes\Terminal" + path_num + r"\tester" + r"\SE.set"
    path_file_start            = path_absolute + folder_in_users + r"\AppData\Roaming\MetaQuotes\Terminal" + path_num + r"\start.txt"
    date_two_month_ago         = (date.today() - relativedelta(months=1)).strftime("%Y.%m.%d")
    date_now                   =  date.today().strftime("%Y.%m.%d")
    date_two_years_ago         = (date.today() - relativedelta(months=2)).strftime("%Y.%m.%d")

    begin = date_two_years_ago
    end = date_two_month_ago

    begin_forward = date_two_month_ago
    end_forward = date_now
    perf_backtest = 0
    perf_forward  = 0

    print ("Temporalité : ", begin, "   ", end, "   ", begin_forward, "     ", end_forward)

    try:

        set_backtest = [
            ["data_training_model", "1"],
            ["forward_test", "0"],
            ["CSV_write", "1"]
        ]


        print("Modification du fichier SE.set pour le backtest test.")
        modify_text_file(path_file_set,  set_backtest, True)


        params = [
            ["TestFromDate", begin],
            ["TestToDate", end],
            ["TestSymbol", test_asset],
            ["TestSpread", spread]
        ]

        modify_text_file(path_file_start,  params, True)
        process = subprocess.Popen([ r"C:\Program Files (x86)\MetaTrader 4 IC Markets Global\terminal.exe","start.txt"])
        print("MT4 lancé.\t\t")


        process.wait()      # Attendre que MT4 se termine
        print("MT4 terminé.")

        set_forward = [
            ["data_training_model", "1"],
            ["forward_test", "1"],
            ["CSV_write", "3"]
        ]
        print("Modification du fichier SE.set pour le forward test.")
        modify_text_file(path_file_set,  set_forward, True)

        params_forward = [
            ["TestFromDate", begin_forward],
            ["TestToDate", end_forward],
            ["TestSymbol", test_asset],
            ["TestSpread", spread]
        ]

        modify_text_file(path_file_start,  params_forward, True)
        process = subprocess.Popen([ r"C:\Program Files (x86)\MetaTrader 4 IC Markets Global\terminal.exe","start.txt"])
        print("MT4 lancé.\t\t")


        process.wait()      
        print("MT4 terminé.")

        nbr_files         = déplacer_fichier(Path(path_absolute + folder_in_users + r"\AppData\Roaming\MetaQuotes\Terminal" + path_num + r"\tester" + r"\files"), Path(path_absolute + folder_in_users + folder_in_project + r"\xgboost_models"), "datas_models_*")
        nbr_forward_files = déplacer_fichier(Path(path_absolute + folder_in_users + r"\AppData\Roaming\MetaQuotes\Terminal" + path_num + r"\tester" + r"\files"), Path(path_absolute + folder_in_users + folder_in_project + r"\xgboost_models"), "forward_datas_*")
        opti_files        = déplacer_fichier(Path(path_absolute + folder_in_users + r"\AppData\Roaming\MetaQuotes\Terminal" + path_num + r"\tester" + r"\files"), Path(path_absolute + folder_in_users + folder_in_project + r"\xgboost_models"),f"result_optimisation_{test_asset}.csv")
        
        seuil = []
        best_set = []
        auc     = []
        print ("fichiers déplacé")

        for x in range(nbr_files):
            df = pd.read_csv(f"datas_models_{x+1}.csv", sep=";", encoding="utf-8-sig", low_memory=False)
            if len(df) < 0:
                seuil.append(1)
                joblib.dump({'model': None, 'features': [], 'optimal_threshold': 1.0}, f"xgboost_model_v3_package_{x+1}.pkl")
                continue
            print ("XGBOOST : ", len(df), " ", f"xgboost_model_v3_package_{x+1}.pkl")
            current_seuil, current_auc = learning_data_classifier(f"datas_models_{x+1}.csv", f"xgboost_model_v3_package_{x+1}.pkl")

            if current_seuil is None:
                seuil.append(1)
                auc.append(current_auc)
                joblib.dump({'model': None, 'features': [], 'optimal_threshold': 1.0}, f"xgboost_model_v3_package_{x+1}.pkl")
            else:
                seuil.append(current_seuil)
                auc.append(current_auc)
            #seuil.append(learning_data_classifier(f"datas_models_{x+1}.csv", f"xgboost_model_v3_package_{x+1}.pkl")) 
            print ("SEUIL : ", auc[x], "    ", seuil[x], "   ", x+1, "   ", nbr_files)
    
        for x in range(nbr_files):
            df = pd.read_csv(f"datas_models_{x+1}.csv", sep=";", encoding="utf-8-sig", low_memory=False)
            if len(df) == 0 or seuil[x] == 1:
                continue
            add_signal(f"datas_models_{x+1}.csv", f"xgboost_model_v3_package_{x+1}.pkl")

        for x in range(nbr_forward_files):

            if not os.path.exists(f"datas_models_{x+1}.csv"):
                continue

            df = pd.read_csv(f"datas_models_{x+1}.csv", sep=";", encoding="utf-8-sig", low_memory=False)
            dt = pd.read_csv(f"forward_datas_{x+1}.csv", sep=";", encoding="utf-8-sig", low_memory=False) 
            if len(dt) == 0 or len(df) == 0 or seuil[x] == 1:
                continue
            add_signal(f"forward_datas_{x+1}.csv", f"xgboost_model_v3_package_{x+1}.pkl")

        for x in range(nbr_files):
            df = pd.read_csv(f"datas_models_{x+1}.csv", sep=";", encoding="utf-8-sig", low_memory=False)
            dt = pd.read_csv(f"forward_datas_{x+1}.csv", sep=";", encoding="utf-8-sig", low_memory=False)               

            if len(df) == 0 or len(dt) == 0 or seuil[x] == 1:
                print ("pas assez de trades ou modèle peu fiable")
                continue

            if "entry_signal" in df.columns:
                df_filtered = df[df["entry_signal"] > seuil[x]].copy()
            else:
                print("⚠️ Colonne win_rate introuvable, aucune filtration appliquée")
                df_filtered = df.copy()

            if "entry_signal" in dt.columns:
                dt_filtered = dt[dt["entry_signal"] > seuil[x]].copy()
            else:
                print("⚠️ Colonne win_rate introuvable, aucune filtration appliquée")
                dt_filtered = df.copy()

            if len(df_filtered) == 0 or len(dt_filtered) == 0:
                print("⚠️ Filtre invalide : ", best_set)
                assets_config.pop(test_asset, None)
                continue

            if len(df_filtered) < 75 or len(dt_filtered) < 20:
                print ("pas assez de trades  ", len(df_filtered), "     ", len(dt_filtered))
                continue

            positive_back  = df_filtered[df_filtered["resultat"] > 0].copy()
            probabilte_back = (
                0 if len(df_filtered) == 0
                else len(positive_back) / len(df_filtered)
            )

            positive_forward  = dt_filtered[dt_filtered["resultat"] > 0].copy()
            probabilte_forward = (
                0 if len(dt_filtered) == 0
                else len(positive_forward) / len(dt_filtered)
            )

            negative_back = df_filtered[df_filtered["resultat"] < 0].copy()
            payoff_back   = abs((positive_back["resultat"].sum()/ len(positive_back)) / (negative_back["resultat"].sum()/ len(negative_back)))

            negative_forward = dt_filtered[dt_filtered["resultat"] < 0].copy()
            payoff_forward   = abs((positive_forward["resultat"].sum()/ len(positive_forward)) / (negative_forward["resultat"].sum()/ len(negative_forward)))

            perf_backtest = df_filtered["resultat"].sum()
            perf_forward = dt_filtered["resultat"].sum()

            print ("TAB COMBINAISONS : ", assets_config)
            print ("Infos métrics : ", payoff_back, "   ", payoff_forward, "    ", probabilte_forward, "    ", probabilte_back, "   ", perf_backtest, "     ", perf_forward)
            print ("Condition métrics : ", payoff_back >= 1.25, "   ", payoff_forward >= 1.25, "    ", probabilte_forward >= 0.35, "    ", probabilte_back >= 0.35, "   ", perf_backtest > 0, "     ", perf_forward >= perf_backtest/6)

            if payoff_back >= 1.25 and payoff_forward >= 1.25 and probabilte_forward >= 0.35 and probabilte_back >= 0.35 and perf_backtest > 0 and perf_forward >= perf_backtest/6:
            #if perf_backtest > 0 or perf_forward > 0:
                best_set.append([x+1, perf_backtest + perf_forward])

            #print ("infos perf : ", perf_backtest, "    ", seuil, "     ", best_set, "      ", perf_forward)

        if best_set:
            best_config = max(best_set, key=lambda row: row[1])
            print("BEST CONF : ", best_config[1], "$  AUC : ", auc[best_config[0]-1], "   SEUIL : ", seuil[best_config[0]-1])
        else:
            print("⚠️ Aucune configuration valide trouvée (aucun backtest positif ou forward insuffisant) : ", perf_backtest, "    ", seuil, "     ", best_set, "      ", perf_forward)
            assets_config.pop(test_asset, None)
            suppression(path_absolute + folder_in_users + r"\AppData\Roaming\MetaQuotes\Terminal" + path_num + r"\tester\files")
            if not test_asset in assets_erased:
                assets_erased.append(test_asset)
            return False

        #print ("best conf : ", best_config)

        send_telegram(
            f"""
        💰 New Market Found  {test_asset}
            Perf : {best_config[1]}$
            AUC : {auc[best_config[0]-1]}
            SEUIL : {seuil[best_config[0]-1]}
        """
        )  
        

        source = f"xgboost_model_v3_package_{best_config[0]}.pkl"
        final = f"xgboost_model_v3_package{test_asset}.pkl"

        os.replace(source, final)

        df = pd.read_csv(f"result_optimisation_{test_asset}.csv", sep=";", encoding="latin-1", low_memory=False)

        index_features = df.index[df['Combinaison'] == best_config[0]].tolist()

        if not index_features:
            raise ValueError("Combinaison introuvable dans le CSV")

        idx = index_features[0]
        now = datetime.now()

        assets_config[test_asset] = create_asset_config(test_asset, df, idx, now)

        for symbol, liste_config in assets_config.items():
            print(f"\n=== Asset: {symbol} ===")
            for cle, valeur in liste_config.items():
                print(f"  {cle}: {valeur[0][1]}")
                
        print (f"Fichier bot_{test_asset}.set prêt à ètre lancé")

        suppression(path_absolute + folder_in_users + r"\AppData\Roaming\MetaQuotes\Terminal" + path_num + r"\tester\files")
        return True

    except Exception as e:
        # reste dans le for → marché suivant
        print(f"❌ Erreur de backtest [{test_asset}] : {e}")
        #suppression(path_absolute + folder_in_users + r"\AppData\Roaming\MetaQuotes\Terminal" + path_num + r"\tester\files")
        #return False
        raise

#----------------------------------------------------------------------------------------------------------------------------------------

def create_asset_config(symbol, df, idx, now):
    return {
        symbol: [
            ["symbol", symbol],
            ["period", df["Period_EEP"].iloc[idx]],
            ["MagicNumber", now.strftime("%Y%m%d%H%M%S")],
            ["load_marketwatch", "false"],
            ["wait_history", "1"],
            ["forward_test", "0"],
            ["live_xgboost_decision", "1"],
            ["data_training_model", "1"],
            ["CSV_write", "0"],
            ["Period_EEP", df["Period_EEP"].iloc[idx]],
            ["static_strat_hedge", df["static_strat_hedge"].iloc[idx]],
            ["ModeST", df["ModeST"].iloc[idx]],
            ["Mode_SS", df["Mode_SS"].iloc[idx]],
            ["Stop_Strategique", df["Stop_Strategique"].iloc[idx]],
            ["Management_Loss", df["Management_Loss"].iloc[idx]],
            ["Break_Even", df["Break_Even"].iloc[idx]],
            ["Reversal_Management", df["Reversal_Management"].iloc[idx]]
        ]
    }

#----------------------------------------------------------------------------------------------------------------------------------------------------------

def suppression(dossier):

    for motif in ("datas_models_*", "forward_datas_*", "result_optimisation_*", "bot_*", "xgboost_model_v3_package_*"):
        for f in Path(".").glob(motif):
            f.unlink()
        for f in Path(dossier).glob(motif):
            f.unlink()

def browse_chart(test_asset, the_Path, soft):

    path_absolute              = r"C:\Users"
    folder_in_users            = find_good_folder(path_absolute, "full_auto_trading_approch")
    path_num                   = find_good_folder(path_absolute + folder_in_users + r"\AppData\Roaming\MetaQuotes\Terminal", the_Path)
    path_file_set              = path_absolute + folder_in_users + r"\AppData\Roaming\MetaQuotes\Terminal" + path_num

    path_final = path_file_set + r"\browse_charts.txt"

    final_set = [
        ["Symbol", test_asset],
    ]

    modify_text_file(path_final,  final_set, True)
    process = subprocess.Popen([ fr"C:\Program Files (x86)\{soft}\terminal.exe","browse_charts.txt"])
    print("MT4 Browse Chart lancé.\t\t")


    process.wait()      # Attendre que MT4 se termine
    print("MT4 Browse Chart terminé.")    
    
    return True

def prepare_backtest (symbol_asset_tab):

    path_absolute              = r"C:\Users"
    folder_in_users            = find_good_folder(path_absolute, "full_auto_trading_approch")
    path_num                   = find_good_folder(path_absolute + folder_in_users + r"\AppData\Roaming\MetaQuotes\Terminal", "launch")
    path_file_set              = path_absolute + folder_in_users + r"\AppData\Roaming\MetaQuotes\Terminal" + path_num + r"\MQL4\Files"

    déplacer_fichier(Path(path_file_set), Path(path_absolute + folder_in_users + r"\full_auto_trading_approch\xgboost_models"), f"parameters.txt")

    if os.path.exists(path_file_set + r"\parameters.txt") == False:
        raise ValueError("Un fichier n'existe pas : ERROR --> parameters.txt")

    with open(path_file_set + r"\parameters.txt", encoding="utf-8") as f:
        lines = [ln.strip() for ln in f if ln.strip()]

    for i in range(0, len(lines) - 1, 2):
        currency = lines[i]
        spread = int(lines[i + 1])

        existe = any(a["currency"] == currency for a in symbol_asset_tab)

        if not existe:
            symbol_asset_tab.append({"currency": currency, "spread": spread, "statut" : False})
        else:
            for a in symbol_asset_tab:
                        if a["currency"] == currency:
                            a["spread"] = spread
                            break

    print(f"{len(asset_tab)} assets chargés")

def maj_asset_backtest (save, asset):
    if save:
        with open("asset.txt", "w", encoding="utf-8") as f:
            f.write(asset)
            return True
    else:
        with open("asset.txt", encoding="utf-8") as f:
            return f.readline().rstrip("\n")

    return False

def profile_set ():

    path_absolute              = r"C:\Users"
    folder_in_users            = find_good_folder(path_absolute, "full_auto_trading_approch")
    path_num                   = find_good_folder(path_absolute + folder_in_users + r"\AppData\Roaming\MetaQuotes\Terminal", "launch")
    path_file_set              = path_absolute + folder_in_users + r"\AppData\Roaming\MetaQuotes\Terminal" + path_num + r"\profiles\Bots_auto"   

    chart_set = [
        ["period", 30],
        ["name", 0],
    ]

    a_garder = {
        "MarketWatch.chr",
        "order.wnd",
    }
 
    kill_mt4()

    for f in Path(path_file_set).iterdir():
        if f.is_file() and (f.name.startswith("chart") or any(f.name.startswith(a) for a in assets_erased)):
            f.unlink()
            print(f"Supprimé : {f.name}")

    assets_erased.clear()

    #for f in Path(path_file_set).iterdir():
    #    if f.is_file() and f.name not in a_garder:
    #        f.unlink()
    #        print(f"Supprimé : {f.name}")

    for symbol, config in assets_config.items():

        for cle, valeur in config.items(): 

            print ("Check conf : ", valeur)

            src = os.path.join(path_file_set, "MarketWatch.chr")
            dst = os.path.join(path_file_set, f"{symbol}.chr")

            cl1 = os.path.join(path_file_set, f"{symbol}_1.chr")
            cl2 = os.path.join(path_file_set, f"{symbol}_2.chr")
            cl3 = os.path.join(path_file_set, f"{symbol}_3.chr")     

            if os.path.exists(path_file_set + fr"\{symbol}.chr") == True :
                modify_text_file(path_file_set + fr"\{symbol}.chr", valeur, True)
            else:
                shutil.copy2(src, dst)
                modify_text_file(path_file_set + fr"\{symbol}.chr", valeur, True)

            for motif in (f"{symbol}_",):
                for f in Path(path_file_set).glob(motif):
                    f.unlink()

            shutil.copy2(dst, cl1)
            shutil.copy2(dst, cl2)
            shutil.copy2(dst, cl3)

            modify_text_file(path_file_set + fr"\{symbol}_1.chr", chart_set, True)
            chart_set[0][1] = 60
            print ("infos chart 2 : ", chart_set)
            modify_text_file(path_file_set + fr"\{symbol}_2.chr", chart_set, True)
            chart_set[0][1] = 240
            print ("infos chart 2 : ", chart_set)
            modify_text_file(path_file_set + fr"\{symbol}_3.chr", chart_set, True)

            for motif in ("chart*",):
                for f in Path(path_file_set).glob(motif):
                    f.unlink()  

    subprocess.Popen([ fr"C:\Program Files (x86)\MetaTrader 4 IC Markets Global - 2\terminal.exe","launch_profile.txt"])

def kill_mt4():
    subprocess.run(
        ["taskkill", "/F", "/IM", "terminal.exe"],
        capture_output=True,
    )
    time.sleep(2)

def filtre_horaire():
    try:
        now = datetime.now()
        if int(now.strftime("%H")) < 6 and int(now.strftime("%H")) >= 0:
            # print ("Dans la tranche horaire : ",  now.strftime("%H"))
            return True
        else:
            # print ("En dehors de la tranche horaire : ",  now.strftime("%H"))
            return False
            
    except Exception as e:
        print(f"❌ Erreur fonction horaire : {e}")
        return 0  


asset_tab = []

commencer = False

currency_saved = maj_asset_backtest(False, "")

while True:
    prepare_backtest(asset_tab)

    asset_tab.sort(key=lambda a: not a["statut"])

    for asset in asset_tab:
        
        if asset["currency"] == currency_saved or currency_saved == "":
            commencer = True

        if commencer:

            print ("send message : ", asset["currency"])
            send_telegram(
                f"""
            💰 New Backtest currently initialiser for  {asset["currency"]} {asset["spread"]}
            """
            )  

            check = maj_asset_backtest(True, asset["currency"])

            if check is not True:
                print ("erreur d'enregistrement d'asset")
                send_telegram(
                f"""
                !!!  erreur d'enregistrement d'asset  !!!
                """
                )              

            browse_chart(asset["currency"], "start", "MetaTrader 4 IC Markets Global")

            result_MT4 = process_MT4(asset["currency"], asset["spread"])
            if  (result_MT4):
                asset["statut"] = True
                print ("Process terminé, bot lancé")

            else:
                asset["statut"] = False
                print ("Process terminé, aucune conbinaison trouvé")

            if filtre_horaire():
                profile_set()

    else:
        print ("en attente de la fin de la session")

    maj_asset_backtest(True, "")