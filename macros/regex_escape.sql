{#- Escape regex metacharacters so a keyword like "c++" or "node.js" matches literally. -#}
{% macro regex_escape(column) -%}
    regexp_replace({{ column }}, '([.^$*+?()\[\]{}|\\])', '\\\1', 'g')
{%- endmacro %}
