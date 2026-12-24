ALTER TABLE backups.backup_history
    ADD COLUMN IF NOT EXISTS device_request_key TEXT;

CREATE UNIQUE INDEX IF NOT EXISTS idx_backup_history_device_request
    ON backups.backup_history (project_id, device_request_key)
    WHERE device_request_key IS NOT NULL;
