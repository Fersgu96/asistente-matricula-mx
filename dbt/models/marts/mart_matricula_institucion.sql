-- Enrollment per school year x state x public/private x institution x level, with the change
-- against the previous school year. Same grain as the forecast table in Databricks.

with por_institucion as (

    select
        ciclo,
        anio_inicio,
        entidad,
        sostenimiento,
        nombre_institucion,
        nivel,
        sum(matricula)      as matricula,
        sum(nuevo_ingreso)  as nuevo_ingreso,
        sum(egresados)      as egresados
    from {{ ref('stg_anuies__matricula') }}
    group by all

)

select
    *,
    lag(matricula) over (
        partition by entidad, sostenimiento, nombre_institucion, nivel order by anio_inicio
    ) as matricula_ciclo_anterior,
    matricula - matricula_ciclo_anterior as cambio_vs_ciclo_anterior
from por_institucion
