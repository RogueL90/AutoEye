-- Jurisdiction boundary snapshot used to distinguish unknown vs zero history outside SF.
ALTER TABLE history_imports
    ADD COLUMN boundary_json TEXT CHECK(boundary_json IS NULL OR json_valid(boundary_json));
