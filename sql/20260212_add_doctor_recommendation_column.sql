-- Add separate doctor recommendation column for screening outputs.
ALTER TABLE screening_sessions
ADD COLUMN IF NOT EXISTS recommendations_doctor_te TEXT;

