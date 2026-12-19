-- A · Car watches fed by a bundled simulation clip instead of the live camera
-- (the background checker never polls the live camera for these), and why the
-- last alarm fired: 'moved' (car gone) or 'break_in' (change right at the car).
ALTER TABLE car_watches ADD COLUMN sim TEXT;
ALTER TABLE car_watches ADD COLUMN alarm TEXT;
