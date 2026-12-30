-- Vremenska oznaka embeddinga za procjenu tempa na ploči poslova.
ALTER TABLE text_chunk ADD COLUMN IF NOT EXISTS embedded_at timestamptz;
CREATE OR REPLACE FUNCTION text_chunk_embedded_at() RETURNS trigger AS $$
BEGIN
  IF OLD.embedding IS NULL AND NEW.embedding IS NOT NULL THEN
    NEW.embedded_at := now();
  END IF;
  RETURN NEW;
END $$ LANGUAGE plpgsql;
DROP TRIGGER IF EXISTS trg_text_chunk_embedded_at ON text_chunk;
CREATE TRIGGER trg_text_chunk_embedded_at BEFORE UPDATE ON text_chunk
  FOR EACH ROW EXECUTE FUNCTION text_chunk_embedded_at();
