{#- Every value of the column matches the regular expression (NULL fails too). Used for R6a: each
    What We Watched file name must hold a report period; none is ever guessed. -#}
{% test matches_regex(model, column_name, pattern) %}
    select distinct {{ column_name }} as bad_value
    from {{ model }}
    where {{ column_name }} is null or not regexp_like({{ column_name }}, '{{ pattern }}')
{% endtest %}
