-- Typed and cleaned enrollment. One row per school year x state x public/private x institution
-- x level x broad field x program.
--
-- The source sometimes lists the same program twice, once with a stray leading space
-- (" LICENCIATURA EN TURISMO"). After trimming both rows share a key, so they are summed here;
-- the test assert_staging_conserva_totales checks that no student is lost or added.

with origen as (

    select
        ciclo,
        try_to_number(left(ciclo, 4))          as anio_inicio,
        upper(trim(entidad))                   as entidad,
        upper(trim(sostenimiento))             as sostenimiento,
        upper(trim(nombre_institucion))        as nombre_institucion,
        upper(trim(nivel))                     as nivel,
        nullif(upper(trim(campo_amplio)), '')  as campo_amplio,  -- empty before 2010-2011
        upper(trim(carrera))                   as carrera,
        try_to_number(mat_total)               as matricula,
        try_to_number(ni)                      as nuevo_ingreso,
        try_to_number(e)                       as egresados
    from {{ source('raw', 'matricula_anuies') }}

)

select
    ciclo,
    anio_inicio,
    entidad,
    sostenimiento,
    nombre_institucion,
    nivel,
    campo_amplio,
    carrera,
    sum(matricula)      as matricula,
    sum(nuevo_ingreso)  as nuevo_ingreso,
    sum(egresados)      as egresados
from origen
group by all
