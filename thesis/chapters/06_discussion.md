# Discussion

## Does the proposed framework work?

The central question was whether a forecast-aware, solar-constrained scheduler can meet rice water requirements while reducing unnecessary pumping under representative Naogaon conditions. The simulations give a qualified yes. In Aus and Boro, SA-MPC reduced the median seasonal pumped volume relative to the established AWD rule by 10.9 % and 7.4 %, consistently across years (10 and 11 of 11). Pump energy fell in the same proportion, and median threshold-violation days were unchanged. In Boro, however, the statistical evidence that stress is not increased is short of the pre-registered standard, and the PV-capacity hypothesis was not supported. In Aman, there was essentially nothing to optimise during the field period. These are the results of a modelling study at one grid point, and they indicate where field testing would be worthwhile, not what a farmer would achieve.

The size of the modelled savings is plausible in relation to the agronomic literature. Water-saving gains in lowland rice come mainly from reducing non-productive outflows, that is seepage, percolation and overflow, rather than from reducing evapotranspiration [@bouman2001field; @tuong2005fields]. That is exactly where the modelled savings arise. ETc was nearly identical across strategies, while S+P and bund overflow were lower under SA-MPC. AWD already captures much of this gain relative to continuous flooding [@bouman2007water; @lampayan2015awd]. SA-MPC adds a further increment by tracking the stage minimum more closely, by leaving bund storage free when rain is expected, and by not refilling to a fixed high level when the next days are sunny enough to top up later.

## Where the benefit comes from: optimisation, not forecast accuracy

The most instructive result is the ablation (@tbl:ablation). The ML forecasts had clear and statistically robust skill at a one-day lead (@tbl:fboot), yet replacing them with climatology changed the scheduler's water and stress outcomes by less than 1.5 %. Even perfect weather forecasts helped little, and the ORACLE, which knows future rain, ET₀ and pumpable volume exactly, was only 0.2–2.2 % better than SA-MPC. Three reasons explain this:

1. **The decision is buffered by the field.** The paddy field stores tens of millimetres. A one-day forecast error of a few millimetres of rain or a few cubic metres of pumping capacity is absorbed by that storage and corrected at the next daily re-plan.
2. **Skill is short-lived.** Beyond two days the forecasts revert to climatology (@fig:fskill), while the decisions that matter most in Boro, such as building storage before the flowering window or a long low-irradiance spell, depend on information over weeks. That information is supplied by the climatological terminal buffer, not by the forecasts.
3. **The benefit of rain anticipation is mostly climatological.** Setting λ = 0 removed the Aus saving, so anticipating rain matters. But expecting the climatological rain for the date was almost as good as forecasting it.

This finding has two implications. Scientifically, it shows that forecast accuracy metrics should not be taken as evidence of decision value. Testing the downstream decision, as done here, can reverse the apparent importance of a model. Practically, an offline version of the scheduler that relies on climatology and on-device optimisation can deliver most of the modelled benefit without a data connection. This is directly relevant to the planned mobile application, which must work offline. Better forecasts, for example from numerical weather prediction rather than point-based ML, might change the picture, especially for multi-day rain events in Aus and Aman. Testing this is left for future work.

## Energy-critical periods and the limits of scheduling

The Boro violations that remained under every strategy point to a design problem rather than a scheduling problem. They cluster in the land-preparation period and at the step-up to ponding at flowering (Section 5.3). Land preparation in late January coincides with the lowest irradiance of the year, and in some years, such as 2021, it delivered less than half the water that a sunny year allowed. The conventional peak-month method sizes the array for the late-April ET peak. It does not consider the January preparation demand or the instantaneous limitations of a direct-coupled pump: minimum load, power clipping and day-to-day variability. The PV sweep shows that about 10–20 % more capacity than the conventional design is required to bring median violations to two days or fewer.

The fixed-array sensitivity reinforces the point. When the head increases, or the pump efficiency falls, beyond the design assumptions, violations rise steeply for all strategies, and the scheduling advantage disappears because every strategy pumps at full capacity. Scheduling is therefore not a substitute for adequate sizing. Its value is to avoid wasting water when energy is adequate, and to anticipate and report shortfalls when it is not. Practical implications follow for system design in the region, subject to field confirmation:

- treat land preparation and the flowering transition as sizing-critical periods;
- consider staggered transplanting or a pre-preparation pumping window;
- size against recent rather than long-term irradiance, given the declining trend found at the site (Section 3.4).

## The capacity hypothesis

H4 proposed that energy-aware scheduling would let a smaller array achieve the same stress criterion. It was not supported under the pre-registered median criterion: SA-MPC needed 1.2 times the design array, against 1.1 times for AWD. The cause is visible in the traces. SA-MPC deliberately keeps the field near the stage minimum to avoid losses, so it carries less buffer into an unexpected energy shortfall than AWD, which refills to 50 mm. The terminal buffer recovers much of this disadvantage, and under a mean criterion SA-MPC needed less capacity than AWD (1.4 against 1.6 times). The trade-off is inherent: water held in the field as insurance is also water exposed to percolation. A risk-aware formulation, for example one using chance constraints or scenario trees over forecast and capacity uncertainty, could make this trade-off explicit and tunable [@mayne2014mpc]. That is the most promising extension of the scheduler.

## Aman: the opportunity lies in land preparation

In Aman, in-season irrigation was negligible, and all strategies behaved alike. The sweep shows that Aman pumping increases linearly with pump size, because a larger pump fills the field for transplanting before the monsoon rain can. Land preparation was deliberately held identical across strategies in this study, to isolate in-season scheduling. These results suggest, however, that a rainfall-aware land-preparation rule could reduce Aman groundwater use more than any in-season schedule. Such a rule would delay pumping when rain is likely, which is exactly where the one-day rain forecasts are most skilful (@tbl:fseason). This is a clear, testable direction for future work.

## Solar irrigation and groundwater sustainability

A Boro-sized array used about 60 % of its available energy in Boro but less than 30 % in Aus and less than 10 % in Aman. This idle capacity is the mechanism behind the concern that cheap solar pumping may encourage additional groundwater extraction, for example for an extra crop or for sale to neighbours [@closas2017solar; @shah2018solar]. The framework cannot settle this question. It does show, however, that a solar pump can be paired with an explicit withdrawal budget (Section 5.7) and an advisory that reports shortfalls rather than silently exceeding limits. Such a budget would need to be set by the water authorities from hydrogeological evidence. The 80 % cap used here is illustrative only, and no claim about sustainable extraction rates is made.

## The grounded explanation layer

The template explanation layer produced no unsupported numbers, and its checker detected all injected false numbers except those that coincided with another legitimate value. This is an encouraging result for the guardrail design, but it is weak evidence about LLMs. No generative model was evaluated, no farmer or expert judged the clarity or usefulness of the text, and the Bangla templates have not yet been reviewed by a native-speaking agronomist. The value-level checker also has a structural blind spot: it cannot tell whether a correct number has been attached to the wrong quantity. A stronger design would check numbers together with their units and the quantity they describe. Such a design could be evaluated against a documented test set with human reviewers, as recommended in the wider literature on hallucination [@ji2023hallucination].

## Limitations and threats to validity

**Construct validity.** Threshold-violation days measure departure from safe-AWD targets, not yield loss. The ET deficit was zero at the design size, so the model predicts no transpiration loss under any strategy. Whether short departures below the ponding target at transplanting or flowering reduce yield cannot be determined from this model. The stress function, the effective root depth and the reduction of seepage and percolation when the field is not ponded are simplifications.

**Internal validity.** All strategies share identical physics, data and constraints, and SA-MPC's two additions were designed on development years (2010–2014) and frozen before the test evaluation. Nevertheless, the same model generates the data and evaluates the plans, so model error is not reflected in the comparison. In a real field, a controller that keeps the field near its threshold is more exposed to model error than one that refills generously. This argues for field validation before any claim of practical benefit.

**External validity.** The study uses one grid point, one soil, one crop calendar and representative pump parameters. Groundwater depth, seepage–percolation, efficiencies and transplanting dates are scenarios. The sensitivity analyses show that the direction of the main results holds across plausible parameter ranges, while the magnitudes vary.

**Data validity.** NASA POWER and ERA5 are gridded products. They differ by about 18 % in mean annual rainfall at this point (@tbl:agree) and have not been validated against gauges in this study. The declining irradiance trend may be partly an artefact of the data processing chain. Absolute volumes should therefore be read as indicative.

**Statistical validity.** Each comparison rests on 11 paired seasons. Non-significant results, such as Aman savings or Boro non-inferiority, are inconclusive rather than evidence of no difference. No correction for multiple comparisons was applied to the secondary comparisons; the pre-registered primary comparison was SA-MPC against AWD.
