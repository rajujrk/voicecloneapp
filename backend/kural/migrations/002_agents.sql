-- Keys that let AI agents use Kural. Only a hash is kept, so a key cannot be shown again.
CREATE TABLE api_keys (
    id           uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    name         text NOT NULL,
    prefix       text NOT NULL,
    key_hash     text NOT NULL UNIQUE,
    permissions  jsonb NOT NULL,          -- any of "speak", "transcribe", "dub"
    voice_ids    jsonb,                   -- null means every voice
    uses         int NOT NULL DEFAULT 0,
    created_at   timestamptz NOT NULL DEFAULT now(),
    last_used_at timestamptz
);
