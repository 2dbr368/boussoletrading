-- Applique la politique de conservation publiée dans legal.html.
create function public.purge_old_accounts()
returns integer
language plpgsql security definer set search_path = ''
as $$
declare n integer;
begin
  delete from auth.users u
  where lower(u.email) not in (select email from public.admin_emails)
    and (
      -- compte jamais confirmé depuis 30 jours
      (u.email_confirmed_at is null and u.created_at < now() - interval '30 days')
      or
      -- 2 ans après la fin du dernier abonnement (ou après l'inscription si jamais abonné)
      exists (
        select 1 from public.profiles p
        where p.id = u.id
          and coalesce(p.plan_expires_at, p.created_at) < now() - interval '2 years'
      )
    );
  get diagnostics n = row_count;
  return n;
end;
$$;

revoke execute on function public.purge_old_accounts() from public, anon, authenticated;

-- Chaque jour à 03h17.
select cron.schedule('nettoyage-donnees', '17 3 * * *', $$ select public.purge_old_accounts(); $$);
