::center
::center
::big SOLAR INTELLIGENCE
::center **An AI-Powered Simulation and Decision Support Framework for Sustainable Solar Irrigation of Aus, Aman and Boro Rice in Naogaon, Bangladesh**
::center
::center A thesis submitted in partial fulfilment of the requirements for the degree of
::center **Bachelor of Science in Computer Science and Engineering**
::center
::center Submitted by
::center **Md Rifat Hosen**
::center Student ID: [STUDENT ID — TO BE CONFIRMED]
::center
::center Supervised by
::center [SUPERVISOR NAME, DESIGNATION — TO BE CONFIRMED]
::center
::center [DEPARTMENT / FACULTY NAME — TO BE CONFIRMED]
::center **American International University-Bangladesh (AIUB)**
::center [SUBMISSION MONTH AND YEAR — TO BE CONFIRMED]
::section-prelim

# Declaration {-}

I hereby declare that this thesis, entitled "Solar Intelligence: An AI-Powered Simulation and Decision Support Framework for Sustainable Solar Irrigation of Aus, Aman and Boro Rice in Naogaon, Bangladesh", is the result of research carried out by me under the supervision of [SUPERVISOR NAME — TO BE CONFIRMED]. Neither this thesis nor any part of it has been submitted elsewhere for the award of any degree or diploma. All sources of information have been acknowledged by means of references.

Disclosure of AI assistance: an AI coding and writing assistant (Claude, Anthropic) was used under the author's direction to implement software, run computational experiments, verify results and draft text. All datasets, references and numerical results reported in this thesis were produced or verified by the reproducible scripts listed in Appendix C, and the author takes full responsibility for the content. [THIS STATEMENT MUST BE ALIGNED WITH THE UNIVERSITY'S AI-USE POLICY BEFORE SUBMISSION.]

::center
::center ............................................
::center Md Rifat Hosen
::center Student ID: [TO BE CONFIRMED]
::center Date: [TO BE COMPLETED BY THE AUTHOR]

# Approval {-}

This thesis, entitled "Solar Intelligence: An AI-Powered Simulation and Decision Support Framework for Sustainable Solar Irrigation of Aus, Aman and Boro Rice in Naogaon, Bangladesh", submitted by Md Rifat Hosen, Student ID [TO BE CONFIRMED], to [DEPARTMENT / FACULTY NAME — TO BE CONFIRMED], American International University-Bangladesh (AIUB), has been [TO BE DETERMINED BY THE EXAMINATION COMMITTEE] as satisfactory for the partial fulfilment of the requirements for the degree of Bachelor of Science in Computer Science and Engineering.

::center
::center ............................................
::center [SUPERVISOR NAME AND DESIGNATION — TO BE CONFIRMED]
::center Supervisor
::center
::center ............................................
::center [HEAD OF DEPARTMENT — TO BE CONFIRMED]
::center [DESIGNATION — TO BE CONFIRMED], American International University-Bangladesh

# Acknowledgement {-}

[TO BE WRITTEN BY THE AUTHOR. This page is intentionally left as a placeholder because acknowledgements must express the author's own gratitude and cannot be written on the author's behalf.]

# Abstract {-}

Rice in north-west Bangladesh is irrigated mainly from falling groundwater, increasingly with battery-less solar pumps whose output varies with the weather. This thesis develops and evaluates, entirely in simulation, Solar Intelligence, a framework that combines public data, machine learning, physical modelling, optimisation and a grounded language model to support solar irrigation of Aus, Aman and Boro rice in Naogaon. Data for 2015–2025 from NASA POWER, CHIRPS v3, ERA5, ERA5-Land, SoilGrids, archived ECMWF and GFS forecasts and BAMIS crop calendars were verified, harmonised and frozen for four sites. Forecasting models were trained on 2015–2021, selected on 2022–2023 and evaluated once on 2024–2025. When all predictors were assumed to be available immediately, the selected models were skilful one day ahead (Brier skill 0.232 for rain occurrence, MSE skill 0.286 for irradiance); when the publication delays of the data were respected, the selected models were not better than climatology. Simulations indicate that Boro needs a median of 960 mm of gross irrigation per season, whereas Aus and Aman usually need water only for land preparation, and that a one-hectare solar pump is governed by the cloudy Aus season (16–17 modules, 6.4–6.8 kWp). A scenario-based, solar-constrained stochastic model predictive controller (SS-MPC), an application of two-stage stochastic MPC to this problem, pumped less than conventional alternate wetting and drying in all 8 Boro site-seasons of the chronological test (median 3.6 %) and, in a retrospective evaluation over 2015–2025, in all 44 Boro site-years (median 351 m³ ha⁻¹, 95 % CI 209–524) without a measurable increase in unmet crop-water demand; forecasts contributed little to this simulated saving. A 1.5-billion-parameter language model with tool calling and retrieval answered only 39.6 % of 48 bilingual test questions correctly; 85.7 % of its answers that stated quantities were consistent with the engine, it cited documents in only one answer, and it declined one of eight out-of-scope questions. All results are simulated and have not been validated in the field.

**Keywords:** solar irrigation; rice; model predictive control; rainfall forecasting; photovoltaic pumping; FAO-56; retrieval-augmented generation; Bangladesh

::toc
::lof
::lot

# List of Abbreviations {-}

| Abbreviation | Meaning |
|---|---|
| AIUB | American International University-Bangladesh |
| AUC | Area under the receiver operating characteristic curve |
| AWD | Alternate wetting and drying |
| BAMIS | Bangladesh Agro-Meteorological Information Service |
| BMDA | Barind Multipurpose Development Authority |
| BWDB | Bangladesh Water Development Board |
| CHIRPS | Climate Hazards group InfraRed Precipitation with Station data |
| DC | Direct current |
| ECMWF | European Centre for Medium-Range Weather Forecasts |
| ERA5 | Fifth-generation ECMWF atmospheric reanalysis |
| ET₀ / ETc / ETa | Reference / crop / actual evapotranspiration |
| FAO | Food and Agriculture Organization of the United Nations |
| FP16 / BF16 | 16-bit floating point / 16-bit brain floating point |
| GFS | Global Forecast System |
| GPU | Graphics processing unit |
| IMERG | Integrated Multi-satellitE Retrievals for GPM |
| IDCOL | Infrastructure Development Company Limited |
| LLM | Large language model |
| LP | Linear programme |
| MAE / RMSE | Mean absolute error / root mean squared error |
| MPC | Model predictive control |
| NWP | Numerical weather prediction |
| POWER | NASA Prediction Of Worldwide Energy Resources |
| PV | Photovoltaic |
| RAG | Retrieval-augmented generation |
| RF | Random forest |
| SIP | Solar irrigation pump |
| SMAP | Soil Moisture Active Passive mission |
| SHA-256 | Secure Hash Algorithm (256-bit), used for file checksums |
| SREDA | Sustainable and Renewable Energy Development Authority |
| SS-MPC | Scenario-based stochastic model predictive control (proposed) |
| T4 | NVIDIA Tesla T4 GPU (Google Colab) |
| TDH | Total dynamic head |
| VFD | Variable-frequency drive |
| Wp / kWp | Watt-peak / kilowatt-peak (rating at standard test conditions) |

::section-main
