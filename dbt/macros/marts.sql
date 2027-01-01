{#- Surrogate keys: lower-case hex md5 of labelled parts joined by the
    unit separator chr(31), which no title contains. A NULL part counts as the empty string. -#}
{% macro sip_key(parts) -%}
    lower(to_hex(md5(to_utf8(concat_ws(chr(31), array[
        {%- for p in parts %}coalesce(cast({{ p }} as varchar), ''){% if not loop.last %}, {% endif %}{% endfor -%}
    ])))))
{%- endmacro %}

{#- A Top 10 title: show title, content type and global language group.
    A title only in the country lists has no language group (NULL, keyed as ''). -#}
{% macro top10_title_key(show, ctype, language_group) -%}
    {{ sip_key(["'top10'", show, ctype, language_group]) }}
{%- endmacro %}

{#- G1 B: the key country rows and matcher strings use when a show title and content type has two
    global language groups. 'unresolved' is not a language group, so it cannot collide. -#}
{% macro top10_unresolved_key(show, ctype) -%}
    {{ sip_key(["'top10'", show, ctype, "'unresolved'"]) }}
{%- endmacro %}

{#- A season of a title, or the title's "not applicable" season when the season is NULL. -#}
{% macro season_key(title_key, season) -%}
    case
        when {{ season }} is null then {{ na_season_key(title_key) }}
        else {{ sip_key(["'season'", title_key, season]) }}
    end
{%- endmacro %}

{% macro na_season_key(title_key) -%}
    {{ sip_key([title_key, "'n/a'"]) }}
{%- endmacro %}

{% macro www_title_key(title_english, title_original) -%}
    {{ sip_key(["'www'", title_english, title_original]) }}
{%- endmacro %}

{#- A work's season key. Work 1 keeps the season key; a later work of the same key
    (Netflix's running count restarted) gets its own. -#}
{% macro work_season_key(season_key, work_number) -%}
    case
        when {{ work_number }} = 1 then {{ season_key }}
        else {{ sip_key(["'work'", season_key, work_number]) }}
    end
{%- endmacro %}
