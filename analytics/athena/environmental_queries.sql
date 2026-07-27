-- Environmental Athena examples for the default development database.
-- Always filter on event_date to use partition projection and minimise
-- scanned S3 data and Athena query cost. Update the database qualifier when
-- EnvironmentName is not "dev".

-- Keep this event count constrained by event_date to minimise scan cost.
SELECT
    event_date,
    COUNT(*) AS event_count
FROM smart_campus_dev_analytics.environmental_events
WHERE event_date = '2026-07-24'
GROUP BY event_date;

-- Keep this daily summary constrained by event_date to minimise scan cost.
SELECT
    event_date,
    AVG(data.temperature.value) AS average_temperature_celsius,
    AVG(data.humidity.value) AS average_humidity_percent
FROM smart_campus_dev_analytics.environmental_events
WHERE event_date BETWEEN '2026-07-21' AND '2026-07-24'
GROUP BY event_date
ORDER BY event_date;

-- Keep this range summary constrained by event_date to minimise scan cost.
SELECT
    MIN(data.temperature.value) AS minimum_temperature_celsius,
    MAX(data.temperature.value) AS maximum_temperature_celsius,
    MIN(data.humidity.value) AS minimum_humidity_percent,
    MAX(data.humidity.value) AS maximum_humidity_percent
FROM smart_campus_dev_analytics.environmental_events
WHERE event_date BETWEEN '2026-07-21' AND '2026-07-24';

-- Keep this location summary constrained by event_date to minimise scan cost.
SELECT
    event_date,
    metadata.location_id,
    COUNT(*) AS reading_count,
    AVG(data.temperature.value) AS average_temperature_celsius,
    AVG(data.humidity.value) AS average_humidity_percent
FROM smart_campus_dev_analytics.environmental_events
WHERE event_date = '2026-07-24'
GROUP BY event_date, metadata.location_id
ORDER BY metadata.location_id;

-- Keep this threshold review constrained by event_date to minimise scan cost.
SELECT
    event_id,
    event_time,
    metadata.device_id,
    metadata.location_id,
    data.temperature.value AS temperature_celsius,
    data.humidity.value AS humidity_percent
FROM smart_campus_dev_analytics.environmental_events
WHERE event_date = '2026-07-24'
  AND (
      data.temperature.value < 19.0
      OR data.temperature.value > 28.0
      OR data.humidity.value < 35.0
      OR data.humidity.value > 75.0
  )
ORDER BY event_time;
