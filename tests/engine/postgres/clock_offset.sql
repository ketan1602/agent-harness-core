-- TEST ONLY. Applied by tests/engine/postgres/support.py after migrate(); never part of production.
-- Replaces engine_now() with now() plus a movable offset so tests can expire leases without sleeps.
CREATE TABLE IF NOT EXISTS clock_offset (id boolean PRIMARY KEY DEFAULT true CHECK (id), offset_s double precision NOT NULL DEFAULT 0);
INSERT INTO clock_offset (id) VALUES (true) ON CONFLICT DO NOTHING;
CREATE OR REPLACE FUNCTION engine_now() RETURNS double precision LANGUAGE sql STABLE AS
$$ SELECT extract(epoch FROM now()) + (SELECT offset_s FROM clock_offset) $$;
