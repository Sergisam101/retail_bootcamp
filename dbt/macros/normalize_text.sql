{#- lower + trim + strip accents: 'Té Helado ' -> 'te helado'.
    Gives the GenAI agent a stable key to match user text against. -#}
{% macro normalize_text(column) -%}
    lower(trim(regexp_replace(normalize({{ column }}, NFD), r'\pM', '')))
{%- endmacro %}
