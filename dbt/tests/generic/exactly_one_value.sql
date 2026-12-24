{#- The column holds exactly one distinct value across the model (an empty model fails too). Used on
    _load_id of stg_imdb_title_akas: staging holds one load, so the grain test
    can group by (title_id, ordering) alone. -#}
{% test exactly_one_value(model, column_name) %}
    select count(distinct {{ column_name }}) as distinct_values
    from {{ model }}
    having count(distinct {{ column_name }}) <> 1
{% endtest %}
