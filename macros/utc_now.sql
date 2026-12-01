{#- Current time as a naive UTC TIMESTAMP, matching how Python stores loaded_at/sent_at. -#}
{% macro utc_now() -%}
    (current_timestamp AT TIME ZONE 'UTC')
{%- endmacro %}

{#- Unix epoch seconds -> naive UTC TIMESTAMP. -#}
{% macro epoch_to_utc(column) -%}
    (to_timestamp({{ column }}) AT TIME ZONE 'UTC')
{%- endmacro %}
