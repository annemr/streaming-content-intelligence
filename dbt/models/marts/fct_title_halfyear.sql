-- Grain: one row per (report_period, sheet_name, sheet_row): the What We Watched
-- title rows. The "Other Shows" / "Other Movies" total rows are left out (R6c). title_key and
-- season_key come from int_title_map (a WWW title linked to one Top 10 show belongs to that show).
select
    w.report_period,
    w.sheet_name,
    w.sheet_row,
    m.title_key,
    m.season_key,
    w.content_type,
    w.title_english,
    w.title_original,
    w.available_globally,
    w.release_date,
    w.hours_viewed,
    w.runtime_minutes,
    w.runtime_flagged,
    w.views
from {{ ref('stg_netflix_www_titles') }} as w
left join {{ ref('int_title_map') }} as m
    on
        m.string_source = 'www'
        and w.title_english = m.string_title_a
        and coalesce(w.title_original, '') = coalesce(m.string_title_b, '')
where not w.is_other_row
