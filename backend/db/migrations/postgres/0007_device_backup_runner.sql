ALTER TABLE app.projects
    ADD COLUMN IF NOT EXISTS runner TEXT NOT NULL DEFAULT 'server';

DO $migration$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint
        WHERE conname = 'projects_runner_check'
          AND conrelid = 'app.projects'::regclass
    ) THEN
        ALTER TABLE app.projects
            ADD CONSTRAINT projects_runner_check
            CHECK (runner IN ('server', 'device'));
    END IF;
END;
$migration$;
