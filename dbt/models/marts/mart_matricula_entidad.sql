-- Enrollment per school year and state, with year-over-year growth and each state's share of
-- the national total.

with por_entidad as (

    select
        ciclo,
        anio_inicio,
        entidad,
        sum(matricula)                                              as matricula,
        sum(nuevo_ingreso)                                          as nuevo_ingreso,
        sum(egresados)                                              as egresados,
        sum(iff(sostenimiento = 'PARTICULAR', matricula, 0))        as matricula_particular
    from {{ ref('stg_anuies__matricula') }}
    group by all

)

-- Ratios as FLOAT: Snowflake's default NUMBER division keeps only 6 decimals, and the rounding
-- made the national shares add up to 0.999995 instead of 1.
select
    *,
    matricula_particular::float / nullif(matricula, 0)                         as participacion_particular,
    matricula::float / sum(matricula) over (partition by ciclo)                as participacion_nacional,
    matricula::float / nullif(
        lag(matricula) over (partition by entidad order by anio_inicio), 0
    ) - 1                                                               as crecimiento_anual
from por_entidad
