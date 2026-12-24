-- Metric 5 (docs/metrics.md): a What We Watched period either has a content type on every row
-- or on none (2023H1, which gets no content-type share). A period with only some rows missing one
-- would make that period's content-type shares wrong, so it fails.
select
    report_period,
    count(*) as rows_in_period,
    count(content_type) as rows_with_content_type
from {{ metric_input('fct_title_halfyear') }}
group by report_period
having count(content_type) > 0 and count(content_type) < count(*)
