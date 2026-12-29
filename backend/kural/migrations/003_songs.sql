ALTER TABLE transcripts ADD COLUMN expressions boolean NOT NULL DEFAULT false;

CREATE TABLE songs (
    id           uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    filename     text NOT NULL,
    media_path   text NOT NULL,
    duration     real NOT NULL,
    vocals_path  text,                    -- both stay null until the song has been split
    music_path   text,
    created_at   timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE song_takes (
    id           uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    song_id      uuid NOT NULL REFERENCES songs(id) ON DELETE CASCADE,
    number       int  NOT NULL,
    voice_id     uuid REFERENCES voices(id) ON DELETE SET NULL,
    voice_name   text NOT NULL,
    settings     jsonb NOT NULL,
    vocals_path  text NOT NULL,
    created_at   timestamptz NOT NULL DEFAULT now(),
    UNIQUE (song_id, number)
);
