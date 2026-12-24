-- Grain: one row per country_iso2 (Top 10 countries). The uniqueness test fails if a code ever
-- carries two names.
select distinct
    country_iso2,
    country_name
from {{ ref('stg_netflix_top10_countries') }}
