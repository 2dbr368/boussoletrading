create extension if not exists pg_cron;
create extension if not exists pg_net schema extensions;

-- Chaque jour à 08h07 (heure de Ouagadougou = UTC). La clé utilisée est la clé publique « anon » :
-- la fonction est sans danger si quelqu'un d'autre la déclenche (un seul rappel par date d'expiration).
select cron.schedule(
  'rappels-expiration',
  '7 8 * * *',
  $$
  select net.http_post(
    url := 'https://dmnfvszcuezlxudnqsvj.supabase.co/functions/v1/expiry-reminders',
    headers := jsonb_build_object(
      'Content-Type', 'application/json',
      'Authorization', 'Bearer eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJpc3MiOiJzdXBhYmFzZSIsInJlZiI6ImRtbmZ2c3pjdWV6bHh1ZG5xc3ZqIiwicm9sZSI6ImFub24iLCJpYXQiOjE3OTY5Mjc5MDcsImV4cCI6MjExMjUwMzkwN30.YSUhVJXL4w2GPiUYB_OMBeLYyvJOLxVdC06pxratI9w'
    ),
    body := '{}'::jsonb
  );
  $$
);
