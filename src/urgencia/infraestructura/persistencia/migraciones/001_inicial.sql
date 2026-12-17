-- Initial SQLite schema for the Emergency Triage & Bed Assignment Service (urgencia).

CREATE TABLE IF NOT EXISTS paciente (
    paciente_id TEXT PRIMARY KEY,
    episodio INTEGER NOT NULL,
    estado TEXT NOT NULL,
    categoria INTEGER,
    llegada_en TEXT NOT NULL,
    triage_en TEXT,
    triage_event_id TEXT,
    atencion_en TEXT,
    box_evento TEXT,
    cierre_en TEXT,
    tipo_cierre TEXT,
    escalada_a INTEGER,
    ultimo_evento_en TEXT NOT NULL,
    estado_box TEXT NOT NULL,
    box TEXT
);

CREATE TABLE IF NOT EXISTS evento_recibido (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    event_id TEXT NOT NULL,
    paciente_id TEXT,
    episodio INTEGER,
    tipo TEXT,
    fecha_hora TEXT,
    categoria INTEGER,
    box TEXT,
    payload_json TEXT NOT NULL,
    payload_hash TEXT NOT NULL,
    resultado TEXT NOT NULL,
    motivo_codigo TEXT,
    recibido_en TEXT NOT NULL
);

CREATE UNIQUE INDEX IF NOT EXISTS uq_evento_recibido_event_id_no_dup
    ON evento_recibido(event_id)
    WHERE resultado != 'duplicado';

CREATE INDEX IF NOT EXISTS idx_evento_recibido_paciente_id
    ON evento_recibido(paciente_id);

CREATE TABLE IF NOT EXISTS cambio_estado (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    paciente_id TEXT NOT NULL,
    episodio INTEGER NOT NULL,
    tipo TEXT NOT NULL,
    desde TEXT,
    hasta TEXT NOT NULL,
    ocurrido_en TEXT NOT NULL,
    registrado_en TEXT NOT NULL,
    causa_tipo TEXT NOT NULL,
    causa_id TEXT NOT NULL,
    detalle_json TEXT,
    FOREIGN KEY (paciente_id) REFERENCES paciente(paciente_id)
);

CREATE INDEX IF NOT EXISTS idx_cambio_estado_paciente_episodio
    ON cambio_estado(paciente_id, episodio);

CREATE TABLE IF NOT EXISTS alerta (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    tipo TEXT NOT NULL,
    emitida_en TEXT NOT NULL,
    desde_en TEXT NOT NULL,
    paciente_id TEXT,
    episodio INTEGER,
    clave_dedup TEXT NOT NULL UNIQUE,
    datos_json TEXT,
    FOREIGN KEY (paciente_id) REFERENCES paciente(paciente_id)
);

CREATE TABLE IF NOT EXISTS asignacion_box (
    clave TEXT PRIMARY KEY,
    paciente_id TEXT NOT NULL,
    episodio INTEGER NOT NULL,
    estado TEXT NOT NULL,
    box TEXT,
    total_intentos INTEGER NOT NULL DEFAULT 0,
    ultimo_error TEXT,
    en_curso_desde TEXT,
    FOREIGN KEY (paciente_id) REFERENCES paciente(paciente_id),
    UNIQUE (paciente_id, episodio)
);

CREATE TABLE IF NOT EXISTS intento_asignacion (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    clave TEXT NOT NULL,
    numero_intento INTEGER NOT NULL,
    resultado TEXT NOT NULL,
    codigo_http INTEGER,
    latencia_ms INTEGER NOT NULL,
    box TEXT,
    creado_en TEXT NOT NULL,
    FOREIGN KEY (clave) REFERENCES asignacion_box(clave)
);

CREATE TABLE IF NOT EXISTS sistema (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    reloj_de_dominio TEXT
);

INSERT OR IGNORE INTO sistema (id, reloj_de_dominio) VALUES (1, NULL);
