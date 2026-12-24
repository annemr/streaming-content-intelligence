-- Data contract, row-count range: the sample model has between 1 and 20 rows (the seed has 8).
-- A singular test passes when it returns no rows.
select count(*) as row_count
from {{ ref('stg_sample_title_weeks') }}
having count(*) not between 1 and 20
