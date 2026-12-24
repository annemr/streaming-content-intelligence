-- Lists every Top 10 (show_title, content_type) with two global
-- language groups. Its country rows and matcher strings use the "unresolved" title key. warn: the
-- list is reported on every build; it is not a failure.
{{ config(severity='warn') }}

select
    show_title,
    content_type,
    n_language_groups
from {{ ref('int_top10_title_keys') }}
where key_kind = 'unresolved'
