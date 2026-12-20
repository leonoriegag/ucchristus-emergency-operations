-- One active holder per box label. Pending, in-progress, and annulled
-- rows do not occupy a label (HU-05-03).

CREATE UNIQUE INDEX IF NOT EXISTS uq_asignacion_box_box_activo
ON asignacion_box(box)
WHERE estado = 'BOX_ASIGNADO' AND box IS NOT NULL;
