# Literature search log (2026-11-24)

Tools: web search (standard), Crossref REST API (DOI verification + BibTeX), arXiv API (preprint metadata).
Inclusion: peer-reviewed article, scholarly book, official technical documentation, or clearly labelled preprint (LLM topic only); must be verifiable. Exclusion: news articles (used only as leads, never cited), unverifiable DOIs.

| # | Query | Leads retained (verified key) |
|---|---|---|
| 1 | solar irrigation pump Bangladesh rice Boro techno-economic study journal | rana2021financial, hoque2016techno, erl2024solarmodels (Mitra et al. 2023) |
| 2 | Barind Tract groundwater depletion Naogaon irrigation Boro rice study | swrm2016barind (Rahman et al. 2016); news items not cited |
| 3 | alternate wetting and drying rice Bangladesh water saving field study Field Crops Research | norton2017awd |
| 4 | model predictive control irrigation scheduling weather forecast solar photovoltaic pump | (arXiv/MDPI leads not verified → not cited); delgoda2016mpc from prior knowledge, verified |
| 5 | retrieval-augmented generation large language model agriculture advisory farmers evaluation hallucination | balaguer2024rag (arXiv API), lewis2020rag, ji2023hallucination |
| 6 | machine learning daily rainfall prediction Bangladesh random forest XGBoost study | wrm2024rainfall (Kumar et al. 2024) |
| 7 | NASA POWER data accuracy validation Bangladesh solar radiation rainfall station comparison | no station validation found → recorded as limitation |
| 8 | "Mann-Kendall" groundwater level declining Barind Rahman 2016 | swrm2016barind confirmed, shamsudduha2009 |
| 9 | BRRI dhan28/29/49/48 growth duration, transplanting time | variety durations (BRRI descriptions; used as assumptions) |
| 10 | percolation seepage rate puddled clay paddy field mm per day Bangladesh | no clay-specific Bangladesh value verified → S+P treated as scenario |

Rejected candidate DOIs (did not resolve at Crossref): `10.1007/s00271-014-0451-4` (proposed as Mainuddin et al. 2015), `10.1029/2010WR009390` (proposed as Cai et al. 2011).
Full verification output: `verified_refs.csv`, `verification_log.jsonl`.
