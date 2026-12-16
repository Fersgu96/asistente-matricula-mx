-- Within each school year the states' shares of the national total must add up to 1.

select ciclo, sum(participacion_nacional) as suma
from {{ ref('mart_matricula_entidad') }}
group by ciclo
having abs(sum(participacion_nacional) - 1) > 0.000001
