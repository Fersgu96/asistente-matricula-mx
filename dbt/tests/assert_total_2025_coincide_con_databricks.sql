-- Cross-platform reconciliation: the national total for 2025-2026 must match the figure
-- computed independently in Databricks (silver_matricula): 5,760,478 students.

select sum(matricula) as total
from {{ ref('mart_matricula_entidad') }}
where ciclo = '2025-2026'
having sum(matricula) != 5760478
