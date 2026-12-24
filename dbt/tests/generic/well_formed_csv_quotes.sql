{#- R2: every raw value that holds a double quote must be one well-formed CSV-quoted field: it
    starts and ends with a quote, and every quote inside is doubled. Anything else would be
    unquoted wrongly, so it fails the build (and dbt build skips the staging model). -#}
{% test well_formed_csv_quotes(model, column_name) %}
    select {{ column_name }} as bad_value
    from {{ model }}
    where
        strpos({{ column_name }}, '"') > 0
        and not regexp_like({{ column_name }}, '^"([^"]|"")*"$')
{% endtest %}
