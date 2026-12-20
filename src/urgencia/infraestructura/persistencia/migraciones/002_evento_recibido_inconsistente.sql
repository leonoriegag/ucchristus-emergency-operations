-- Refine evento_recibido partial unique index so duplicado_inconsistente
-- rejections can be appended alongside duplicado rows without overwriting
-- the original reception record (HU-01-03).

DROP INDEX IF EXISTS uq_evento_recibido_event_id_no_dup;

CREATE UNIQUE INDEX uq_evento_recibido_event_id_no_dup
    ON evento_recibido(event_id)
    WHERE resultado = 'aceptado'
       OR (resultado = 'rechazado' AND COALESCE(motivo_codigo, '') != 'duplicado_inconsistente');
