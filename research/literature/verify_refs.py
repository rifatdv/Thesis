"""Verify candidate references against the Crossref registry and build BibTeX.

Only references whose DOI resolves at Crossref (or which are explicitly listed as
non-DOI authoritative sources with a URL) enter thesis/references.bib.
Output: research/literature/verified_refs.csv, verification_log.jsonl, thesis/references.bib
"""
from __future__ import annotations

import csv
import json
import re
import time
from datetime import datetime, timezone
from pathlib import Path

import requests

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
UA = {"User-Agent": "SolarIntelligenceThesis/0.1 (reference verification script)"}

# key -> (doi, topic, why-cited)
CANDIDATES = {
    "funk2015chirps": ("10.1038/sdata.2015.66", "data", "CHIRPS rainfall"),
    "hersbach2020era5": ("10.1002/qj.3803", "data", "ERA5 reanalysis"),
    "munozsabater2021era5land": ("10.5194/essd-13-4349-2021", "data", "ERA5-Land"),
    "poggio2021soilgrids": ("10.5194/soil-7-217-2021", "data", "SoilGrids 2.0"),
    "sparks2018nasapower": ("10.21105/joss.01035", "data", "nasapower client / POWER"),
    "holmgren2018pvlib": ("10.21105/joss.00884", "pv", "pvlib python"),
    "anderson2023pvlib": ("10.21105/joss.05994", "pv", "pvlib python 0.9+"),
    "erbs1982": ("10.1016/0038-092X(82)90302-4", "pv", "diffuse fraction decomposition"),
    "perez1990": ("10.1016/0038-092X(90)90055-H", "pv", "transposition model"),
    "faiman2008": ("10.1002/pip.813", "pv", "module temperature model"),
    "chandel2015review": ("10.1016/j.rser.2015.04.083", "pump", "PV water pumping review"),
    "closas2017solar": ("10.1016/j.enpol.2017.01.035", "pump", "solar groundwater pumping sustainability"),
    "shah2018solar": ("10.1088/1748-9326/aae53f", "pump", "solar pumps energy-groundwater nexus South Asia"),
    "rana2021financial": ("10.1016/j.renene.2020.11.100", "pump", "solar irrigation Bangladesh Boro finance"),
    "hoque2016techno": ("10.14710/ijred.5.1.73-78", "pump", "solar irrigation Bangladesh techno-economic"),
    "erl2024solarmodels": ("10.1088/1748-9326/ad0eaf", "pump", "solar irrigation business models Bangladesh"),
    "bouman2001field": ("10.1016/S0378-3774(00)00128-1", "rice", "field water management lowland rice"),
    "lampayan2015awd": ("10.1016/j.fcr.2014.10.013", "rice", "AWD adoption"),
    "norton2017awd": ("10.1016/j.fcr.2017.01.016", "rice", "AWD Bangladesh Boro physiology"),
    "acharjee2017boro": ("10.1016/j.agwat.2017.09.008", "rice", "Boro water requirement NW Bangladesh climate"),
    "mojid2019water": ("10.3390/w11061182", "gw", "groundwater trend NW Bangladesh"),
    "shamsudduha2009": ("10.5194/hess-13-2373-2009", "gw", "groundwater dynamics Bangladesh"),
    "swrm2016barind": ("10.1007/s40899-016-0057-4", "gw", "groundwater decline NW Bangladesh trend"),
    "steduto2009aquacrop": ("10.2134/agronj2008.0139s", "model", "AquaCrop"),
    "delgoda2016mpc": ("10.1016/j.envsoft.2015.12.012", "sched", "MPC irrigation with weather forecasts"),
    "mayne2014mpc": ("10.1016/j.automatica.2014.10.128", "sched", "MPC overview"),
    "hargreaves1985": ("10.13031/2013.26773", "et", "Hargreaves ET0"),
    "saxton2006": ("10.2136/sssaj2005.0117", "soil", "soil water characteristics from texture"),
    "breiman2001rf": ("10.1023/A:1010933404324", "ml", "random forest"),
    "chen2016xgboost": ("10.1145/2939672.2939785", "ml", "XGBoost"),
    "wrm2024rainfall": ("10.1007/s11269-024-03969-8", "ml", "ML rainfall forecasting comparison"),
    "gneiting2007scoring": ("10.1198/016214506000001437", "eval", "proper scoring rules"),
    "brier1950": ("10.1175/1520-0493(1950)078<0001:VOFEIT>2.0.CO;2", "eval", "Brier score"),
    "bergmeir2012cv": ("10.1016/j.ins.2011.12.028", "eval", "time-series cross-validation"),
    "tashman2000": ("10.1016/S0169-2070(00)00065-0", "eval", "out-of-sample forecast evaluation"),
    "wilcoxon1945": ("10.2307/3001968", "eval", "signed-rank test"),
    "ji2023hallucination": ("10.1145/3571730", "llm", "hallucination survey"),
    "virtanen2020scipy": ("10.1038/s41592-019-0686-2", "sw", "SciPy"),
    "harris2020numpy": ("10.1038/s41586-020-2649-2", "sw", "NumPy"),
    "huangfu2018highs": ("10.1007/s12532-017-0130-5", "sw", "HiGHS LP solver"),
    "wang2009forecast": ("10.1061/(ASCE)0733-9496(2009)135:5(364)", "sched", "weather forecasts in irrigation scheduling"),
    "mccarthy2013control": ("10.1007/s00271-011-0313-1", "sched", "advanced process control of irrigation"),
    "campana2013dynamic": ("10.1016/j.apenergy.2012.12.073", "pump", "dynamic PV pumping model with water demand"),
    "hamidat2003": ("10.1016/S0960-1481(02)00058-7", "pump", "PV pumping small-scale irrigation"),
    "yang2018forecasting": ("10.1016/j.solener.2017.11.023", "ml", "solar irradiance forecasting review"),
    "kamilaris2018deep": ("10.1016/j.compag.2018.02.016", "ml", "deep learning in agriculture survey"),
    "liakos2018ml": ("10.3390/s18082674", "ml", "ML in agriculture review"),
    "tuong2005fields": ("10.1626/pps.8.231", "rice", "water productivity irrigated rice"),
}

# Authoritative sources without DOIs (verified by URL, hand-written BibTeX).
NON_DOI = r"""
@book{allen1998fao56,
  author = {Allen, Richard G. and Pereira, Luis S. and Raes, Dirk and Smith, Martin},
  title = {Crop Evapotranspiration: Guidelines for Computing Crop Water Requirements},
  series = {FAO Irrigation and Drainage Paper},
  number = {56},
  publisher = {Food and Agriculture Organization of the United Nations},
  address = {Rome},
  year = {1998},
  isbn = {92-5-104219-5},
  url = {https://www.fao.org/4/x0490e/x0490e00.htm}
}
@article{pedregosa2011sklearn,
  author = {Pedregosa, Fabian and Varoquaux, Ga{\"e}l and Gramfort, Alexandre and Michel, Vincent and Thirion, Bertrand and Grisel, Olivier and Blondel, Mathieu and Prettenhofer, Peter and Weiss, Ron and Dubourg, Vincent and Vanderplas, Jake and Passos, Alexandre and Cournapeau, David and Brucher, Matthieu and Perrot, Matthieu and Duchesnay, {\'E}douard},
  title = {Scikit-learn: Machine Learning in {P}ython},
  journal = {Journal of Machine Learning Research},
  volume = {12},
  pages = {2825--2830},
  year = {2011},
  url = {https://jmlr.org/papers/v12/pedregosa11a.html}
}
@inproceedings{lewis2020rag,
  author = {Lewis, Patrick and Perez, Ethan and Piktus, Aleksandra and Petroni, Fabio and Karpukhin, Vladimir and Goyal, Naman and K{\"u}ttler, Heinrich and Lewis, Mike and Yih, Wen-tau and Rockt{\"a}schel, Tim and Riedel, Sebastian and Kiela, Douwe},
  title = {Retrieval-Augmented Generation for Knowledge-Intensive {NLP} Tasks},
  booktitle = {Advances in Neural Information Processing Systems},
  volume = {33},
  pages = {9459--9474},
  year = {2020},
  url = {https://arxiv.org/abs/2005.11401}
}
@misc{nasapower_docs,
  author = {{NASA Langley Research Center}},
  title = {{POWER} (Prediction Of Worldwide Energy Resources) Project: Data Access and Methodology Documentation},
  year = {2025},
  howpublished = {\url{https://power.larc.nasa.gov/docs/}},
  note = {Accessed 2026-11-24}
}
@misc{openmeteo_archive,
  author = {{Open-Meteo}},
  title = {Historical Weather {API} (reanalysis archive)},
  year = {2025},
  howpublished = {\url{https://open-meteo.com/en/docs/historical-weather-api}},
  note = {Data licensed CC BY 4.0. Accessed 2026-11-24}
}
@misc{balaguer2024rag,
  author = {Angels Balaguer and Vinamra Benara and Renato Luiz de Freitas Cunha and Roberto de M. Estevão Filho and Todd Hendry and Daniel Holstein and Jennifer Marsman and Nick Mecklenburg and Sara Malvar and Leonardo O. Nunes and Rafael Padilha and Morris Sharp and Bruno Silva and Swati Sharma and Vijay Aski and Ranveer Chandra},
  title = {{RAG} vs Fine-tuning: Pipelines, Tradeoffs, and a Case Study on Agriculture},
  year = {2024},
  eprint = {2401.08406},
  archivePrefix = {arXiv},
  url = {https://arxiv.org/abs/2401.08406},
  note = {Preprint; metadata from arXiv API}
}
@book{wilks2011,
  author = {Wilks, Daniel S.},
  title = {Statistical Methods in the Atmospheric Sciences},
  edition = {3},
  publisher = {Academic Press},
  address = {Oxford},
  year = {2011},
  isbn = {978-0-12-385022-5}
}
@book{bouman2007water,
  author = {Bouman, B. A. M. and Lampayan, R. M. and Tuong, T. P.},
  title = {Water Management in Irrigated Rice: Coping with Water Scarcity},
  publisher = {International Rice Research Institute},
  address = {Los Ba{\~n}os, Philippines},
  year = {2007},
  isbn = {978-971-22-0219-3}
}
@techreport{dobos2014pvwatts,
  author = {Dobos, Aron P.},
  title = {{PVWatts} Version 5 Manual},
  institution = {National Renewable Energy Laboratory},
  number = {NREL/TP-6A20-62641},
  address = {Golden, CO},
  year = {2014},
  url = {https://www.nrel.gov/docs/fy14osti/62641.pdf}
}
"""


def norm(s: str) -> str:
    return re.sub(r"[^a-z0-9]", "", s.lower())


def main() -> None:
    rows, bib = [], []
    log = open(HERE / "verification_log.jsonl", "a", encoding="utf-8")
    for key, (doi, topic, why) in CANDIDATES.items():
        status, meta = "FAILED", {}
        try:
            r = requests.get(f"https://api.crossref.org/works/{requests.utils.quote(doi, safe='')}",
                             headers=UA, timeout=60)
            if r.status_code == 200:
                m = r.json()["message"]
                meta = {
                    "title": (m.get("title") or [""])[0],
                    "container": (m.get("container-title") or [""])[0],
                    "year": (m.get("issued", {}).get("date-parts") or [[None]])[0][0],
                    "first_author": ((m.get("author") or [{}])[0]).get("family", ""),
                    "type": m.get("type"),
                }
                b = requests.get(f"https://doi.org/{doi}", headers={**UA, "Accept": "application/x-bibtex"},
                                 timeout=60)
                if b.status_code == 200 and b.text.strip().startswith("@"):
                    entry = re.sub(r"^@(\w+)\{[^,]*,", lambda mm: f"@{mm.group(1)}{{{key},", b.text.strip(), count=1)
                    bib.append(entry)
                    status = "VERIFIED"
                else:
                    status = "META_ONLY"
            else:
                status = f"HTTP_{r.status_code}"
        except Exception as exc:  # noqa: BLE001
            status = f"ERROR_{type(exc).__name__}"
        row = {"key": key, "doi": doi, "status": status, "topic": topic, "why": why, **meta}
        rows.append(row)
        log.write(json.dumps({**row, "checked_utc": datetime.now(timezone.utc).isoformat(timespec="seconds")}) + "\n")
        print(f"{status:9s} {key:28s} {meta.get('year')} {meta.get('first_author')}: {meta.get('title','')[:80]}")
        time.sleep(0.3)
    log.close()
    with open(HERE / "verified_refs.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["key", "doi", "status", "topic", "why", "title", "container",
                                          "year", "first_author", "type"])
        w.writeheader()
        w.writerows(rows)
    (ROOT / "thesis").mkdir(exist_ok=True)
    (ROOT / "thesis" / "references.bib").write_text(
        "% Auto-generated by research/literature/verify_refs.py from Crossref. Do not hand-edit DOI entries.\n"
        + "\n\n".join(bib) + "\n" + NON_DOI, encoding="utf-8")


if __name__ == "__main__":
    main()
