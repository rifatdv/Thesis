# Introduction

## Background

Rice is Bangladesh's staple crop. It is grown in three seasons: Aus (pre-monsoon, roughly April to July), Aman (monsoon, roughly July to November) and Boro (dry season, roughly January to May). Their water regimes differ sharply. Aman is largely rain-fed with supplementary irrigation, Aus is partially irrigated, and Boro is grown almost entirely under irrigation [@erl2024solarmodels]. In north-west Bangladesh, Boro irrigation is drawn mainly from groundwater. Long-term monitoring there has documented declining water tables and has attributed them to intensive abstraction for irrigation, combined with rainfall variability and local surface geology [@swrm2016barind; @mojid2019water; @shamsudduha2009]. Climate projections for the region also suggest that Boro water requirements may increase [@acharjee2017boro].

Solar photovoltaic (PV) irrigation pumps have been promoted in Bangladesh as an alternative to diesel-driven pumps. Techno-economic and financial studies of installed systems report favourable conditions [@hoque2016techno; @rana2021financial], and several business models have been tried [@erl2024solarmodels]. However, two characteristics of solar pumping create new management problems. First, a direct-coupled PV pump without batteries can deliver water only while the array receives sunlight, so the daily volume that can be pumped varies with cloud, fog and season [@chandel2015review; @campana2013dynamic]. Second, because the marginal running cost is close to zero, solar pumping can weaken the economic incentive to conserve groundwater [@closas2017solar; @shah2018solar]. In regions with declining aquifers, a solar pump that is used carelessly can therefore worsen the problem it was meant to address.

On the agronomic side, water-saving practices for lowland rice are well established. Alternate wetting and drying (AWD) lets the ponded water recede to a safe level below the soil surface before re-flooding. This reduces seepage, percolation and other non-productive losses [@bouman2001field; @bouman2007water; @tuong2005fields]. AWD has been promoted and adopted in Bangladesh and other Asian countries [@lampayan2015awd], and field trials in Bangladesh have examined its effects on rice physiology and yield [@norton2017awd]. Yet AWD is a reactive rule: it decides on the basis of today's water level. It does not know whether rain will arrive tomorrow, or whether the next three days will be too cloudy for a solar pump to deliver the water the crop needs.

Meanwhile, three other capabilities have become accessible at no cost: short-range weather prediction from public gridded data, open-source PV modelling [@holmgren2018pvlib; @anderson2023pvlib], and fast optimisation solvers [@huangfu2018highs]. Large language models (LLMs) have also made it possible to explain technical recommendations in a farmer's own language, but they can produce fluent statements that are not supported by evidence [@ji2023hallucination]. This thesis brings these elements together in one framework and tests whether the combination works, using simulation driven by real historical data.

## Problem statement

Irrigation of rice with solar pumps in Naogaon must satisfy three constraints at once:

- the crop's water requirement, which varies by season and growth stage;
- the available solar energy, which limits how much water can be pumped each day and fluctuates with weather;
- groundwater availability, which argues against unnecessary withdrawal.

Current practice uses fixed intervals, continuous flooding or water-level triggers. None of these rules looks ahead to rainfall or to the PV energy budget. As a result, a field may be irrigated just before rain, and in energy-limited periods the pump may be unable to restore water levels in time. There is no transparent, locally parameterised and openly reproducible framework that combines weather forecasts, paddy water balance, PV and pump physics and constrained optimisation. Nor is there a quantitative test of whether such a framework would actually reduce pumping without increasing crop water stress in each of the three rice seasons.

## Research gap

The literature review (Chapter 2) identifies the following gap, stated here in brief.

1. Studies of solar irrigation in Bangladesh are mainly techno-economic or financial [@hoque2016techno; @rana2021financial; @erl2024solarmodels]. They do not model daily irrigation decisions or their water outcomes.
2. Studies of PV pumping systems model the energy-to-water conversion and sometimes the water demand [@campana2013dynamic; @hamidat2003], but the irrigation rule is usually fixed or demand-following rather than forecast-aware.
3. Model predictive control (MPC) for irrigation with weather forecasts has been demonstrated for crops other than flooded rice [@delgoda2016mpc; @mccarthy2013control]. To the author's knowledge, based on the search documented in Chapter 2, it has not been formulated for a bunded paddy field under a daily PV-energy constraint, nor evaluated separately for Aus, Aman and Boro.
4. Machine-learning rainfall forecasting studies usually report forecast accuracy [@wrm2024rainfall]. They rarely test whether that accuracy translates into better irrigation outcomes compared with simpler climatological information.
5. LLM-based agricultural assistants are emerging [@balaguer2024rag], but grounding them in the numerical output of a validated decision engine, and testing their numerical faithfulness, is rarely reported.

## Aim and objectives

The aim is to develop and evaluate, by reproducible simulation, a forecast-aware and solar-constrained decision support framework for irrigating Aus, Aman and Boro rice in Naogaon. The objectives are to:

1. assemble and quality-check a reproducible public dataset for a representative Naogaon location (weather, irradiance, soil);
2. develop and evaluate out-of-sample forecasts of rainfall occurrence, rainfall amount and daily irradiance at lead times of one to seven days;
3. quantify the seasonal water requirements of Aus, Aman and Boro rice with an FAO-56 based paddy water-balance model;
4. model PV output and direct-coupled pump delivery hourly, and size the PV array by a conventional design method;
5. formulate an original solar-aware rolling-horizon scheduler (SA-MPC) and compare it against established irrigation rules under identical physical constraints;
6. assess sensitivity to hydrogeological, hydraulic, soil and forecast assumptions, and to groundwater withdrawal limits;
7. build a grounded bilingual explanation layer and test its numerical faithfulness.

## Research questions and hypotheses

The research questions (RQ) and falsifiable hypotheses (H) were registered in a protocol before any test-period outcome was inspected (Appendix A).

- **RQ1.** Can rainfall and irradiance at one to seven days' lead be predicted for Naogaon from public gridded data with skill over climatology and persistence? *H1:* the best machine-learning (ML) model has a Brier skill score above zero for rain occurrence at one-day lead. *H2:* the best ML model has a positive mean-square-error skill against both climatology and persistence for irradiance at one-day lead.
- **RQ2.** What are the modelled seasonal irrigation, energy and PV-capacity requirements of Aus, Aman and Boro rice? (Descriptive.)
- **RQ3.** Does the proposed SA-MPC reduce pumped groundwater relative to fixed-interval, continuous-flooding, AWD and rainfall-aware AWD rules without increasing modelled water stress? *H3:* in each season, SA-MPC's median seasonal pumped volume is lower than AWD's (one-sided paired Wilcoxon test, α = 0.05). In addition, threshold-violation days are non-inferior within a margin of one day.
- **RQ4.** Does energy-aware scheduling allow a smaller PV array to meet the same water-stress criterion? *H4:* in Boro, the minimum PV size achieving a median of at most two violation days is smaller for SA-MPC than for AWD.
- **RQ5.** Can a grounded explanation layer report decisions without introducing unsupported quantities? *H5:* template explanations contain no unsupported numbers, and the checker flags all injected false numbers.

## Contributions

The thesis makes the following contributions. Each is qualified by the simulation-only scope stated in the next section.

1. **An integrated, reproducible framework** that links ML weather forecasts, FAO-56 crop water use, a paddy water balance with a perched water table, hourly PV and pump physics, and constrained optimisation. All of it is parameterised for Naogaon from public data, with logged data provenance and verified references.
2. **An original scheduler formulation (SA-MPC)** for bunded rice fields under a daily PV-energy constraint. It adds two elements to a standard receding-horizon LP. The first is a terminal storage buffer derived from the post-horizon climatological balance between energy and water (a sequent-peak principle). The second is an opportunistic rule that pumps at full capacity when an energy-limited deficit is projected. Infeasibility is reported explicitly, never hidden.
3. **Season-by-season evidence** for Aus, Aman and Boro, including negative and null results. These include the absence of a significant Aman saving, the failure of the PV-capacity hypothesis, and the small marginal value of ML forecasts over climatology for this decision problem.
4. **Design-relevant findings**: land preparation and the flowering step-up are the energy-critical periods for Boro under peak-month PV sizing, and a declining irradiance trend at the site biases climatology-based sizing.
5. **A grounded bilingual explanation layer** with an automatic number checker, together with a quantified audit of its faithfulness.

## Scope and limitations

The study is entirely computational. No hardware was built and no pump was controlled. Field validation of water savings, crop stress or yield was not performed, so all water and energy savings reported here are *modelled*. The weather and irradiance data are gridded reanalysis and satellite-derived products at a single grid point, not station observations, and the results are not generalised to the whole of Naogaon district. Groundwater depth, seepage–percolation rate, pump efficiency and conveyance efficiency are treated as scenarios because site-specific measurements were not available; their influence is examined by sensitivity analysis. The crop calendar uses representative transplanting dates and durations of common BRRI varieties. The LLM component is evaluated only as a template generator and guardrail; no generative LLM output was evaluated and no expert review was conducted.

## Thesis structure

Chapter 2 reviews the literature and establishes the research gap. Chapter 3 describes the study area and data. Chapter 4 presents the methodology: forecasting, crop and paddy water balance, PV and pump models, sizing, the SA-MPC formulation, the baselines, the explanation layer and the experimental design. Chapter 5 reports the results. Chapter 6 discusses them, including their limitations and threats to validity. Chapter 7 concludes and outlines future work, including field validation and the planned mobile application.
