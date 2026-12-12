# Window comparison protocol · v0.2

Development on all 40 issues of the original five projects. Review of their results and failure cases influenced the method, including the decision to protect a primary window. Learned variants use leave-one-repository-out folds on development. Full weights are then fitted on development for inference. Features are derived from issue text and base snapshots only.

Freeze the four window strategies and final coefficients before evaluating **all** 44 Sphinx and 22 Xarray issues in the pinned Verified dataset. These repositories were selected for manageable archive sizes. Do not change the strategies on the basis of those 66 results. Compare each strategy with the original window at identical file order, 5 files maximum and 6,000 Markdown characters, including headers and fences.

Primary endpoint is task-level overlap with at least one changed old-side Python line or insertion anchor. Report per-project counts and paired gains/losses, actual mean size and exploratory task-bootstrap intervals. Repository clustering limits inference. This is a localization experiment, not a repair benchmark.

Development selects hybrid for confirmation (25 vs 22 for single, with zero paired losses). Use hybrid as default only if total hits across the 66 new tasks are at least the original single window count. Otherwise ship single as default, keep alternatives selectable, and document the regression. Do not substitute another winner after seeing the results.
