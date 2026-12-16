-- Cleaning must not lose or add students: per school year, the staging totals must equal the
-- raw totals. Returns the school years where they differ (a passing test returns no rows).

with crudo as (
    select ciclo,
           sum(try_to_number(mat_total)) as matricula,
           sum(try_to_number(ni))        as nuevo_ingreso,
           sum(try_to_number(e))         as egresados
    from {{ source('raw', 'matricula_anuies') }}
    group by ciclo
),

limpio as (
    select ciclo, sum(matricula) as matricula, sum(nuevo_ingreso) as nuevo_ingreso,
           sum(egresados) as egresados
    from {{ ref('stg_anuies__matricula') }}
    group by ciclo
)

select crudo.ciclo, crudo.matricula, limpio.matricula as matricula_limpia
from crudo
full outer join limpio on crudo.ciclo = limpio.ciclo
where crudo.matricula     is distinct from limpio.matricula
   or crudo.nuevo_ingreso is distinct from limpio.nuevo_ingreso
   or crudo.egresados     is distinct from limpio.egresados
