ALTER TABLE backups.backup_history
    ADD COLUMN IF NOT EXISTS origen TEXT NOT NULL DEFAULT 'server';

DO $migration$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint
        WHERE conname = 'backup_history_origen_check'
          AND conrelid = 'backups.backup_history'::regclass
    ) THEN
        ALTER TABLE backups.backup_history
            ADD CONSTRAINT backup_history_origen_check
            CHECK (origen IN ('server', 'device'));
    END IF;
END;
$migration$;
