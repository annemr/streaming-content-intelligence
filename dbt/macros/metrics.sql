{#- A metric model's input. Normally ref(name). With the var
    metric_inputs set (the golden test only), the table of the same name in that schema, which holds
    exactly the golden inputs (schema.table, in the session catalog, iceberg). ref() is always
    called, so dbt records the dependency. -#}
{% macro metric_input(name) -%}
    {%- set r = ref(name) -%}
    {%- if var('metric_inputs', none) -%}
        {{ var('metric_inputs') }}.{{ name }}
    {%- else -%}
        {{ r }}
    {%- endif -%}
{%- endmacro %}
