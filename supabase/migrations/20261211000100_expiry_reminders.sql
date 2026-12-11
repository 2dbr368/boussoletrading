-- Mémorise pour quelle date d'expiration un rappel a déjà été envoyé (évite les doublons).
alter table public.profiles add column reminder_sent_for timestamptz;

-- Membres dont la formule expire dans les 3 prochains jours et qui n'ont pas encore reçu de rappel.
create function public.due_expiry_reminders()
returns table (id uuid, email text, full_name text, plan text, plan_expires_at timestamptz)
language sql stable security definer set search_path = ''
as $$
  select p.id, u.email::text, p.full_name, p.plan, p.plan_expires_at
  from public.profiles p join auth.users u on u.id = p.id
  where p.plan <> 'aucune'
    and p.plan_expires_at > now()
    and p.plan_expires_at <= now() + interval '3 days'
    and p.reminder_sent_for is distinct from p.plan_expires_at;
$$;

create function public.mark_reminder_sent(p_user uuid, p_expires timestamptz)
returns void
language sql security definer set search_path = ''
as $$
  update public.profiles set reminder_sent_for = p_expires where id = p_user;
$$;

-- Réservé au serveur (service_role), jamais au navigateur.
revoke execute on function public.due_expiry_reminders(), public.mark_reminder_sent(uuid, timestamptz) from public, anon, authenticated;
grant execute on function public.due_expiry_reminders(), public.mark_reminder_sent(uuid, timestamptz) to service_role;
