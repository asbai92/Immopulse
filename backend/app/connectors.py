import io, os, re, time, zipfile, unicodedata
import requests
import pandas as pd

SESSION=requests.Session()
SESSION.headers.update({"User-Agent":"IMMO-PULSE-private-research/0.4"})
TIMEOUT=90
LOVAC_RESOURCE="2e0417b4-902d-4c60-90e7-bf5df148cb87"
TERRALYSE_DATASET_API="https://www.data.gouv.fr/api/1/datasets/loyers-prix-et-rendement-locatif-brut-par-commune-millesime-2026/"
DVF_DATASET_API="https://www.data.gouv.fr/api/1/datasets/demandes-de-valeurs-foncieres/"
INSEE_COMPARATOR_URL="https://www.insee.fr/fr/statistiques/fichier/2521169/comparateur_csv.zip"

def _num(v):
    if v is None or pd.isna(v): return None
    s=str(v).strip().replace(",",".").replace(" ","")
    if s.lower() in {"","s","nd","na","nan","null","-"}: return None
    try: return float(s)
    except ValueError: return None

def _int(v):
    n=_num(v)
    return int(n) if n is not None else None

def _valid_commune_code(value):
    code=str(value or "").strip().upper()
    return code if re.fullmatch(r"(?:\\d{5}|2[AB]\\d{3})",code) else None

def _find(row,candidates):
    lower={str(k).lower():k for k in row.keys()}
    for c in candidates:
        if c.lower() in lower: return row[lower[c.lower()]]
    for key in row.keys():
        if any(c.lower() in str(key).lower() for c in candidates): return row[key]
    return None

def fetch_lovac():
    """Follow the API pagination links and verify its advertised row count."""
    next_url=f"https://tabular-api.data.gouv.fr/api/resources/{LOVAC_RESOURCE}/data/?page=1&page_size=50"
    records,expected_total=[],None
    seen_urls=set()
    while next_url:
        if next_url in seen_urls:
            raise RuntimeError("Pagination LOVAC incohérente : URL répétée.")
        seen_urls.add(next_url)
        r=SESSION.get(next_url,timeout=TIMEOUT)
        r.raise_for_status()
        payload=r.json()
        rows=payload.get("data") or payload.get("results") or []
        meta=payload.get("meta") or {}
        total=meta.get("total")
        if total is not None:
            total=int(total)
            if expected_total is None:
                expected_total=total
            elif total!=expected_total:
                raise RuntimeError(
                    f"Pagination LOVAC incohérente : total annoncé modifié "
                    f"({expected_total} puis {total})."
                )
        records.extend(rows)
        next_url=(payload.get("links") or {}).get("next")
        if next_url:
            if len(seen_urls)>=1000:
                raise RuntimeError("Pagination LOVAC anormalement longue.")
            time.sleep(.05)
    if expected_total is not None and len(records)!=expected_total:
        raise RuntimeError(
            f"Extraction LOVAC incomplète : {len(records)} lignes reçues "
            f"sur {expected_total} annoncées par l'API."
        )
    if expected_total == 0:
        raise RuntimeError("Extraction LOVAC vide : ressource sans ligne.")
    return records

def normalize_lovac(records):
    out={}
    for r in records:
        code=_find(r,["CODGEO_26"])
        if code is None: continue
        code=_valid_commune_code(code)
        if code is None: continue
        name=_find(r,["LIBGEO_26"]) or code
        # Use a matched 2025 numerator and denominator; 2026 counts are not
        # divided by the 2025 private-stock denominator.
        vacant=_int(_find(r,["pp_vacant_25"]))
        vacant2=_int(_find(r,["pp_vacant_plus_2ans_25"]))
        stock=_int(_find(r,["ff_pp_total_25"]))
        vacant_2020=_int(_find(r,["pp_vacant_20"]))
        stock_2020=_int(_find(r,["ff_pp_total_20"]))
        rate_2025=100*vacant/stock if vacant is not None and stock and stock>0 else None
        rate_2020=100*vacant_2020/stock_2020 if vacant_2020 is not None and stock_2020 and stock_2020>0 else None
        out[code]={"insee_code":code,"name":str(name).strip(),
            "department":str(_find(r,["LIB_DEP"]) or _find(r,["DEP"]) or "") or None,
            "region":str(_find(r,["LIB_REG"]) or "") or None,
            "private_vacant":vacant,"private_vacant_over_2y":vacant2,"private_stock":stock,
            "vacancy_rate":rate_2025,
            "vacancy_rate_2020":rate_2020,
            "vacancy_rate_change_5y":rate_2025-rate_2020 if rate_2025 is not None and rate_2020 is not None else None,
            "long_term_vacancy_rate":100*vacant2/stock if vacant2 is not None and stock and stock>0 else None}
    return out

def _resources(api):
    r=SESSION.get(api,timeout=TIMEOUT); r.raise_for_status()
    return r.json().get("resources",[])

def _download_frame(api,prefer=("commune","france")):
    candidates=[]
    for r in _resources(api):
        title=(r.get("title") or "").lower(); url=r.get("url") or ""; fmt=(r.get("format") or "").lower()
        if url and any(x in (fmt+" "+url.lower()) for x in ["csv","xlsx","xls"]): candidates.append(r)
    if not candidates: raise RuntimeError("Aucune ressource tabulaire trouvée.")
    candidates.sort(key=lambda r:sum(x in (r.get("title") or "").lower() for x in prefer),reverse=True)
    res=candidates[0]; resp=SESSION.get(res["url"],timeout=TIMEOUT); resp.raise_for_status()
    raw=resp.content; url=res["url"].lower(); fmt=(res.get("format") or "").lower()
    if url.endswith(".xlsx") or "xlsx" in fmt: df=pd.read_excel(io.BytesIO(raw),dtype=str)
    else:
        try: df=pd.read_csv(io.BytesIO(raw),sep=None,engine="python",dtype=str,low_memory=False)
        except Exception: df=pd.read_csv(io.BytesIO(raw),sep=";",dtype=str,low_memory=False)
    return df,res

def _norm(value):
    value=unicodedata.normalize("NFKD",str(value))
    value="".join(ch for ch in value if not unicodedata.combining(ch))
    return re.sub(r"[^a-z0-9]+","",value.lower())

def _column(df,needles):
    normalized={col:_norm(col) for col in df.columns}
    targets=[_norm(n) for n in needles]
    for col,norm in normalized.items():
        if any(target in norm for target in targets): return col
    return None

def fetch_terralyse():
    df,res=_download_frame(TERRALYSE_DATASET_API,("commune","france","national"))
    required={"code":"code_insee","name":"commune","department":"code_departement",
        "department_name":"departement","region":"region","rent":"loyer_appartement_m2_mois_2025",
        "rent_observations":"observations_loyer_appartement","rent_precision":"precision_loyer_appartement",
        "rent_reliable":"loyer_appartement_fiable","price":"prix_m2_appartement_2025",
        "yield":"rendement_brut_appartement_pct"}
    missing=[col for col in required.values() if col not in df.columns]
    if missing: raise RuntimeError("Terralyse : colonnes attendues absentes : "+", ".join(missing))
    rows={}
    for _,row in df.iterrows():
        code=_valid_commune_code(row[required["code"]])
        if code is None: continue
        price=_num(row[required["price"]]); rent=_num(row[required["rent"]]); gross=_num(row[required["yield"]])
        reliable_value=str(row[required["rent_reliable"]]).strip().lower()
        confidence=100.0 if reliable_value in {"oui","true","1"} else (0.0 if reliable_value in {"non","false","0"} else None)
        rows[code]={"insee_code":code,"name":str(row[required["name"]]).strip(),
            "department":str(row[required["department_name"]]).strip(),
            "region":str(row[required["region"]]).strip(),"price_m2":price,
            "rent_monthly_m2":rent,"gross_yield":gross,"rent_estimate_confidence":confidence}
    department_prices={}
    for values in rows.values():
        dep=values.get("department"); price=values.get("price_m2")
        if dep and price is not None: department_prices.setdefault(dep,[]).append(price)
    department_medians={dep:float(pd.Series(prices).median()) for dep,prices in department_prices.items()}
    for values in rows.values():
        median=department_medians.get(values.get("department")); price=values.get("price_m2")
        if price is not None and median: values["price_vs_department"]=(price/median-1)*100
    return rows,res.get("title","Ressource Terralyse")

def _melodi_value(observation):
    measures=observation.get("measures") or {}
    for key in ("OBS_VALUE_NIVEAU","OBS_VALUE"):
        value=measures.get(key)
        if isinstance(value,dict):
            value=value.get("value")
        if value is not None:
            return _num(value)
    return None

def _melodi_dimension(observation,key):
    dimensions=observation.get("dimensions") or {}
    value=dimensions.get(key)
    if isinstance(value,dict):
        value=value.get("id") or value.get("value") or value.get("label")
    return str(value) if value is not None else None

def normalize_insee_population(payload):
    observations=payload.get("observations",[]) if isinstance(payload,dict) else []
    by_code={}
    for obs in observations:
        geo=_melodi_dimension(obs,"GEO")
        if not geo:
            continue
        code=geo.split("-")[-1].strip()
        if len(code) != 5 or not (code[:2].isdigit() or code[:2] in {"2A","2B"}):
            continue
        period=_melodi_dimension(obs,"TIME_PERIOD")
        measure=_melodi_dimension(obs,"RP_MEASURE")
        sex=_melodi_dimension(obs,"SEX")
        age=_melodi_dimension(obs,"AGE")
        # Only the total population observation is retained; age/sex subgroups
        # would otherwise duplicate the municipality's population.
        if measure not in (None,"POP") or sex not in (None,"_T") or age not in (None,"_T"):
            continue
        value=_melodi_value(obs)
        if value is None or not period:
            continue
        by_code.setdefault(code,{})[period]=value
    result={}
    for code,periods in by_code.items():
        available=sorted(periods, key=lambda x:int(x) if x.isdigit() else -1)
        if not available:
            continue
        latest=available[-1]
        current=periods[latest]
        previous5=periods.get("2017")
        previous10=periods.get("2012")
        result[code]={
            "population":int(round(current)),
            "population_year":latest,
            "population_growth_5y":((current/previous5)-1)*100 if previous5 and previous5>0 else None,
            "population_growth_10y":((current/previous10)-1)*100 if previous10 and previous10>0 else None,
        }
    return result

def fetch_insee_population():
    dataset=os.getenv("INSEE_DATASET_ID","DS_RP_POPULATION_PRINC").strip()
    observations=[]
    # One census year per request keeps each response below Melodi's result cap
    # and makes the national commune import deterministic.
    for year in ("2012","2017","2023"):
        params={"GEO":"COM","SEX":"_T","AGE":"_T","RP_MEASURE":"POP",
                "TIME_PERIOD":year,"maxResult":40000}
        r=SESSION.get(f"https://api.insee.fr/melodi/data/{dataset}",params=params,
                      headers={"Accept":"application/json"},timeout=TIMEOUT)
        r.raise_for_status()
        payload=r.json()
        batch=payload.get("observations",[]) if isinstance(payload,dict) else []
        observations.extend(batch)
        if not batch:
            raise RuntimeError(f"INSEE Melodi {year}: aucune observation reçue.")
        if payload.get("totalCount") is not None and len(batch)!=int(payload["totalCount"]):
            raise RuntimeError(f"INSEE Melodi {year}: réponse incomplète ou incohérente ({len(batch)}/{payload['totalCount']}).")
    return {"observations":observations},dataset


def fetch_insee_comparator():
    """Download the official INSEE territory-comparator archive automatically."""
    r=SESSION.get(INSEE_COMPARATOR_URL,timeout=180)
    r.raise_for_status()
    archive=zipfile.ZipFile(io.BytesIO(r.content))
    names=[n for n in archive.namelist() if n.lower().endswith(".csv")]
    if not names:
        raise RuntimeError("Archive INSEE comparateur sans fichier CSV.")
    frames=[]
    for name in names:
        with archive.open(name) as f:
            try:
                frame=pd.read_csv(f,sep=None,engine="python",dtype=str,low_memory=False)
            except Exception:
                f.seek(0)
                frame=pd.read_csv(f,sep=";",dtype=str,low_memory=False)
        if {"GEO","GEO_OBJECT","TAB_MEASURE_LABEL","OBS_VALUE"}.issubset(frame.columns):
            frames.append(frame)
    if not frames:
        raise RuntimeError("Schéma CSV INSEE comparateur non reconnu.")
    return pd.concat(frames,ignore_index=True)


def normalize_insee_comparator(frame):
    """Extract robust commune-level income and poverty indicators from INSEE."""
    required={"GEO","GEO_OBJECT","TAB_MEASURE_LABEL","OBS_VALUE"}
    if not required.issubset(frame.columns):
        raise RuntimeError("Colonnes INSEE comparateur absentes : "+", ".join(sorted(required-set(frame.columns))))
    selected={}
    period_col=next((c for c in frame.columns if _norm(c) in {"timeperiod","annee","millésime","millesime"}),None)
    for _,row in frame.iterrows():
        if str(row.get("GEO_OBJECT","")).strip().upper() not in {"COM","COMMUNE"}:
            continue
        geo=str(row.get("GEO","")).strip()
        code=geo.split("-")[-1]
        if len(code)!=5 or not (code[:2].isdigit() or code[:2] in {"2A","2B"}):
            continue
        label=_norm(row.get("TAB_MEASURE_LABEL",""))
        value=_num(row.get("OBS_VALUE"))
        if value is None:
            continue
        target=None
        if "tauxdepauvrete" in label:
            target="poverty_rate"
        elif "niveaudeviemedian" in label:
            target="median_income"
        elif "tauxdechomage" in label:
            target="unemployment_rate"
        elif "partdesmenagesproprietairesdeleurresidenceprincipale" in label:
            target="tenant_household_share"
            value=100.0-value
        if target is None:
            continue
        period=_int(row.get(period_col)) if period_col else None
        rank=period if period is not None else -1
        key=(code,target)
        if key not in selected or rank>=selected[key][0]:
            selected[key]=(rank,value)
    out={}
    for (code,target),(_,value) in selected.items():
        out.setdefault(code,{})[target]=value
    return out


def fetch_dvf():
    resources=_resources(DVF_DATASET_API); candidates=[]
    for r in resources:
        title=(r.get("title") or "").lower(); url=r.get("url") or ""
        if url and ("2026" in title or "2025" in title) and (".zip" in url.lower() or "zip" in (r.get("mime") or "").lower()): candidates.append(r)
    if not candidates: raise RuntimeError("Aucun fichier DVF récent trouvé.")
    candidates.sort(key=lambda r:("2026" in (r.get("title") or ""), "premier semestre" in (r.get("title") or "").lower()),reverse=True)
    res=candidates[0]; r=SESSION.get(res["url"],timeout=180); r.raise_for_status()
    z=zipfile.ZipFile(io.BytesIO(r.content)); names=[n for n in z.namelist() if n.lower().endswith((".txt",".csv"))]
    if not names: raise RuntimeError("Archive DVF sans fichier TXT/CSV.")
    with z.open(names[0]) as f: df=pd.read_csv(f,sep="|",dtype=str,low_memory=False,encoding="utf-8",on_bad_lines="error")
    return df,res.get("title","DVF")

def aggregate_dvf(df):
    dep=_column(df,["code departement","code_departement"])
    com=_column(df,["code commune","code_commune"])
    val=_column(df,["valeur fonciere","valeur_fonciere"])
    typ=_column(df,["type local","type_local"])
    surf=_column(df,["surface reelle bati","surface_reelle_bati"])
    date=_column(df,["date mutation","date_mutation"])
    disposition=_column(df,["no disposition","no_disposition"])
    volume=_column(df,["no volume","no_volume"])
    plan=_column(df,["no plan","no_plan"])
    if not all([dep,com,val,typ,surf,date,disposition]):
        raise RuntimeError("Schéma DVF incomplet : date mutation et numéro de disposition sont requis pour dédupliquer les ventes.")
    columns=[dep,com,val,typ,surf,date,disposition]
    if volume: columns.append(volume)
    if plan: columns.append(plan)
    x=df[columns].copy()
    rename={dep:"dep",com:"com",val:"value",typ:"type",surf:"surface",date:"date",disposition:"disposition"}
    if volume: rename[volume]="volume"
    if plan: rename[plan]="plan"
    x=x.rename(columns=rename)
    x["dep"]=x["dep"].astype(str).str.strip()
    x["com"]=x["com"].astype(str).str.strip()
    x["value"]=pd.to_numeric(x["value"].astype(str).str.replace(",",".",regex=False),errors="coerce")
    x["surface"]=pd.to_numeric(x["surface"].astype(str).str.replace(",",".",regex=False),errors="coerce")
    x=x[(x["type"].astype(str).str.strip().str.lower()=="appartement") &
        (x["value"]>10000) & (x["surface"]>=9) & (x["surface"]<=300)]
    x["code"]=x["dep"]+x["com"].str.zfill(3)
    x=x[x["code"].str.match(r"^(\d{5}|2A\d{3}|2B\d{3})$")]
    if x.empty:
        return {}
    # A DVF disposition is one mutation. Its fonciere value is repeated on
    # every local/parcel line: retain it once, while summing distinct apartment
    # surfaces. Local identifiers prevent duplicate parcel lines being counted.
    transaction=["code","date","disposition","value"]
    identity=[col for col in ("volume","plan") if col in x.columns]
    if identity:
        dedupe=transaction+identity+["surface"]
        x=x.drop_duplicates(subset=dedupe)
    else:
        x=x.drop_duplicates(subset=transaction+["surface"])
    sales=x.groupby(transaction,dropna=False).agg(
        apartment_surface=("surface","sum"),
        mutation_value=("value","first")
    ).reset_index()
    sales=sales[(sales["apartment_surface"]>=9)&(sales["apartment_surface"]<=2000)]
    sales["price_m2"]=sales["mutation_value"]/sales["apartment_surface"]
    sales=sales[(sales["price_m2"]>200)&(sales["price_m2"]<30000)]
    grouped=sales.groupby("code")["price_m2"].agg(["median","count"]).reset_index()
    return {r["code"]:{"dvf_median_price_m2":float(r["median"]),
                       "dvf_sales_count":int(r["count"])} for _,r in grouped.iterrows()}
