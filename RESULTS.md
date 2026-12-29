# Results on the 29 public dev tasks

One run a task and campaign, 1,200 seconds at most (`TIME_CAP_SEC`) and a money limit for each task. The figures come from the kit's own graders. A model judged 17 of the 29 tasks: Gemini 3.8 Flash, not the leaderboard's judge. The other 12 are graded by code alone. Every run of the five campaigns below is here, better or worse.

|Task|Graded by|Flash, first run|Flash, run again|Newest run made by|Its model calls|Its prompt tokens (cached)|Its cost, US$|Flash-Lite, first harness|Flash-Lite, new harness|
|---|---|---|---|---|---|---|---|---|---|
|`backfeed-energization-reply`|judge|0.131|not run again|`67c8d27`|57|2.6M (86%)|1.23|0.098|0.033|
|`cooling-water-flush-plan`|code|0.000|0.197|`a55d576`|56|4.6M (95%)|1.74|0.000|0.067|
|`data-center-site-model`|code|0.000|1.000|`a55d576`|57|3.6M (94%)|1.54|0.000|0.000|
|`data-hall-device-takeoff`|code|0.070|0.122|`a55d576`|80|6.2M (96%)|1.63|0.000|0.000|
|`data-hall-mep-routing`|code|0.000|0.536|`a55d576`|79|5.6M (94%)|1.99|0.000|0.000|
|`data-hall-mep-routing-offset`|code|0.603|0.000|`9d5988f`|104|7.8M (96%)|2.34|0.000|0.000|
|`division-26-specifications`|code|0.020|0.140|`9d5988f`|78|5.6M (95%)|1.71|0.000|0.063|
|`emergency-spillway-check`|judge|0.351|not run again|`fe193db`|71|4.0M (90%)|1.73|0.216|0.162|
|`engineers-estimate-check`|judge|0.065|0.109|`9d5988f`|53|4.5M (92%)|1.74|0.043|0.043|
|`eor-review-corrections`|code and judge|0.103|not run again|`fe193db`|154|7.1M (91%)|2.62|0.000|0.000|
|`fill-compaction-acceptance`|judge|0.120|not run again|`fe193db`|41|1.9M (86%)|1.09|0.102|0.120|
|`fire-solve-convergence`|judge|0.279|not run again|`fe193db`|47|2.3M (89%)|1.22|0.062|0.140|
|`fire-test-validation-memo`|judge|0.596|0.442|`9d5988f`|46|3.2M (90%)|1.46|0.053|0.077|
|`footing-settlement-verification`|judge|0.306|not run again|`fe193db`|48|2.4M (88%)|1.28|0.161|0.194|
|`foundation-strategy`|code and judge|0.228|not run again|`fe193db`|103|5.3M (90%)|2.14|0.013|0.003|
|`frame-extension-method`|code|0.318|0.333|`9d5988f`|53|3.9M (90%)|1.62|0.000|0.111|
|`heat-rejection-life-cycle-cost`|code|0.000|0.150|`9d5988f`|75|6.0M (95%)|1.70|0.000|0.000|
|`landscape-sheet-revision`|judge|0.104|not run again|`fe193db`|64|3.4M (90%)|1.91|0.052|0.104|
|`les-mesh-resolution`|judge|0.110|0.122|`9d5988f`|45|3.0M (93%)|1.24|0.000|0.012|
|`lv-cable-sizing`|code and judge|0.168|not run again|`fe193db`|75|3.2M (89%)|1.69|0.023|0.023|
|`mv-conveyance-study`|code|0.110|0.139|`9d5988f`|78|6.1M (95%)|1.83|0.000|0.071|
|`permission-to-operate-memo`|judge|0.068|not run again|`fe193db`|61|2.9M (90%)|1.18|0.068|0.068|
|`pre-application-capacity-response`|judge|0.333|not run again|`fe193db`|96|4.2M (91%)|1.54|0.154|0.154|
|`roof-deck-design`|code|0.167|0.157|`3f3b76c`|62|4.6M (94%)|1.63|0.043|0.029|
|`seismic-diaphragm-shear`|code|0.247|0.224|`9d5988f`|73|5.9M (92%)|2.63|0.129|0.000|
|`shoring-design-verification`|judge|0.189|0.295|`9d5988f`|46|3.5M (89%)|1.73|0.033|0.025|
|`solar-supplemental-review`|judge|0.221|not run again|`fe193db`|68|3.4M (87%)|1.75|0.104|0.104|
|`solar-witness-test-package`|judge|0.358|not run again|`fe193db`|81|4.1M (90%)|1.68|0.239|0.239|
|`wind-diaphragm-shear`|code|0.000|0.103|`9d5988f`|49|3.9M (94%)|1.59|0.000|0.000|
|**Mean of 29**| |**0.182**|**0.236** with the newest run of each task| | | |1.70|**0.055**|**0.063**|

- **Flash** is Gemini 3.8 Flash, **Flash-Lite** is Gemini 3.1 Flash-Lite. The cost is that of the harness's own calls: for Flash at the competition's locked prices, without the judge.
- **[`artifacts/`](artifacts) holds the newest Flash run of each task**, better or worse, put there by the kit (`kit artifacts <entry> --from <run>`) and edited nowhere. `artifacts/manifest.json` names the run of each. The harness has changed since: the commit in the table is the one that made the files.

## Where the points were lost, and what the money bought

![Main cause of lost points in each of the 29 dev tasks, first harness, both models](docs/figures/failures.png)

![Mean score of the saved files on the 12 tasks graded by code, against the money spent](docs/figures/curve.png)

## The five campaigns

|Campaign|Model|Tasks|Made by|
|---|---|---|---|
|1|Flash|all 29|`67c8d27` (`backfeed-energization-reply`, `cooling-water-flush-plan`, `data-center-site-model`, `data-hall-device-takeoff`, `data-hall-mep-routing`), `fe193db` (the other 24)|
|2|Flash-Lite|all 29|`81820a7`, the harness of `fe193db`|
|3|Flash-Lite|all 29|`9da3b53` (`data-hall-mep-routing-offset`), `3f3b76c` (the other 28)|
|4|Flash|12, fixed before the run (not the same 12 as those graded by code)|`3f3b76c` (`roof-deck-design`), `9d5988f` (the other 11), which has the same harness and a repaired account tool|
|5|Flash|4, chosen because they had scored next to nothing|`a55d576`|

## How far this carries

- One run a task: in the benchmark's paper ([arXiv 2610.30537](https://arxiv.org/abs/2610.30537), Claude Opus 5.5) the score of a single task ranges by 15.4 points of 100 on average over three runs. A difference in one row proves nothing.
- The four tasks of campaign 5 started near zero, so they could only rise. Their mean must not be read as the gain of the new harness; the 12 tasks of campaign 4 went from 0.202 to 0.184.
- From `9d5988f` on, the runs on Flash also had more usable money where it ran out, after a repair of the account tool in that commit.
- No dev task has run on Gemini 4 Neon, the model of the second stage. The kit's full `kit check` has, with `f0ae0b0` and 10 model calls: every stage passed except `artifacts`, which were not committed yet.
