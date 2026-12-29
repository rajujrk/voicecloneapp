CREATE TABLE voices (
    id          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    name        text NOT NULL,
    source      text NOT NULL CHECK (source IN ('recorded', 'uploaded')),
    language    text NOT NULL DEFAULT 'en',
    ref_path    text NOT NULL,
    raw_path    text NOT NULL,
    sample_path text,
    duration    real NOT NULL,
    quality     jsonb NOT NULL,
    signature   jsonb NOT NULL,
    created_at  timestamptz NOT NULL DEFAULT now()
);
CREATE UNIQUE INDEX voices_name_key ON voices (lower(name));

CREATE TABLE generations (
    id          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    voice_id    uuid REFERENCES voices(id) ON DELETE SET NULL,
    voice_name  text NOT NULL,
    text        text NOT NULL,
    language    text NOT NULL,
    settings    jsonb NOT NULL DEFAULT '{}',
    audio_path  text NOT NULL,
    duration    real NOT NULL,
    created_at  timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX generations_created ON generations (created_at DESC);

CREATE TABLE transcripts (
    id          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    filename    text NOT NULL,
    media_path  text NOT NULL,
    kind        text NOT NULL CHECK (kind IN ('audio', 'video')),
    language    text NOT NULL,
    model       text NOT NULL,
    duration    real NOT NULL,
    segments    jsonb NOT NULL,
    created_at  timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX transcripts_created ON transcripts (created_at DESC);

CREATE TABLE dubs (
    id          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    filename    text NOT NULL,
    media_path  text NOT NULL,
    kind        text NOT NULL CHECK (kind IN ('audio', 'video')),
    duration    real NOT NULL,
    language    text NOT NULL DEFAULT 'en',
    segments    jsonb,
    created_at  timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE dub_takes (
    id          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    dub_id      uuid NOT NULL REFERENCES dubs(id) ON DELETE CASCADE,
    number      int  NOT NULL,
    voice_id    uuid REFERENCES voices(id) ON DELETE SET NULL,
    voice_name  text NOT NULL,
    settings    jsonb NOT NULL,
    segments    jsonb,
    audio_path  text NOT NULL,
    output_path text NOT NULL,
    created_at  timestamptz NOT NULL DEFAULT now(),
    UNIQUE (dub_id, number)
);

CREATE TABLE jobs (
    id          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    kind        text NOT NULL,
    status      text NOT NULL DEFAULT 'queued'
                CHECK (status IN ('queued', 'running', 'done', 'failed', 'cancelled')),
    progress    real NOT NULL DEFAULT 0,
    stage       text NOT NULL DEFAULT 'Waiting to start',
    params      jsonb NOT NULL DEFAULT '{}',
    result      jsonb,
    error       text,
    created_at  timestamptz NOT NULL DEFAULT now(),
    finished_at timestamptz
);
CREATE INDEX jobs_active ON jobs (created_at) WHERE status IN ('queued', 'running');

CREATE TABLE settings (
    key   text PRIMARY KEY,
    value jsonb NOT NULL
);
