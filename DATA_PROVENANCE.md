# Data provenance and reuse review

This is a record of source evidence and unresolved questions, not a legal opinion or a grant of permission.

## OPSD and the original model input

- The project uses the `DE_load_actual_entsoe_transparency` column from the Open Power System Data time-series package dated 2020-10-06. [OPSD metadata](https://data.open-power-system-data.org/time_series/2020-10-06/) describes that column as total German load published on ENTSO-E Transparency.
- OPSD's [source directory](https://data.open-power-system-data.org/time_series/2020-10-06/original_data/ENTSO-E%20Transparency%20FTP/) identifies an “Actual Total Load” dataset alongside other series. The raw OPSD file contains other columns with different origins and is not redistributed here.
- ENTSO-E publishes a [list of data available for reuse](https://transparency.entsoe.eu/content/static_content/Static%20content/terms%20and%20conditions/220218_List_of_Data_available_for_reuse.pdf), with CC BY 4.0 terms and geographic exceptions. It explicitly lists several forecast load items; an explicit actual-total-load entry was not identified in that list during this review. That observation alone does not settle the rights for the selected OPSD-derived column.
- OPSD's [legal context](https://open-power-system-data.org/legal/) cautions that source terms differ. Before publishing or redistributing the raw input or transformed OPSD outputs, verify the exact data item, applicable terms and transformations with the rights holder or a qualified adviser. Until then this project should remain local.

## SMARD checks

The later snapshots are extracted from the hourly German total grid-load series, transformed to UTC and used in the frozen-model evaluations. The source's [data-use page](https://www.smard.de/en/datennutzung) describes CC BY 4.0 for market data and asks for attribution to “Bundesnetzagentur | SMARD.de”; retain this attribution, the licence link and a note of transformations with redistributed snapshots.

The SMARD snapshots and OPSD-derived series differ in overlapping hours. Neither snapshot provides proof of the value or publication time that would have been available at each historical forecast issue time. They therefore support exploratory cross-source evaluation, not a verified point-in-time production benchmark. The data contains no verified grid-incident labels.
