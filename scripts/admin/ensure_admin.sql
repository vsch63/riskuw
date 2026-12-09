-- Runs on every startup to ensure admin credentials are always valid
UPDATE uw_user
SET hashed_password = '$2b$12$Iq94adGxktqiEySbbgbBKepe8TtmRPz51V2/8PPcmXV1DFioWxEsO',
    is_active = true,
    is_deleted = false
WHERE username IN ('admin', 'chakravarthi', 'manager');
