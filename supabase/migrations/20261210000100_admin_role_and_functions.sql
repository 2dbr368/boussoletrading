-- Liste des e-mails administrateurs (gérée uniquement depuis le tableau de bord Supabase).
create table public.admin_emails (
  email text primary key check (email = lower(email))
);
alter table public.admin_emails enable row level security;
revoke all on public.admin_emails from anon, authenticated;

insert into public.admin_emails (email) values ('dabred368@gmail.com');

-- Vrai seulement pour un compte connecté, à l'e-mail confirmé, présent dans admin_emails.
create function public.is_admin()
returns boolean
language sql stable security definer set search_path = ''
as $$
  select exists (
    select 1 from auth.users u
    join public.admin_emails a on a.email = lower(u.email)
    where u.id = (select auth.uid()) and u.email_confirmed_at is not null
  );
$$;

create function public.admin_list_members()
returns table (id uuid, email text, full_name text, phone text, plan text, plan_expires_at timestamptz, created_at timestamptz)
language plpgsql stable security definer set search_path = ''
as $$
begin
  if not public.is_admin() then raise exception 'acces refuse' using errcode = '42501'; end if;
  return query
    select p.id, u.email::text, p.full_name, p.phone, p.plan, p.plan_expires_at, p.created_at
    from public.profiles p join auth.users u on u.id = p.id
    order by p.created_at desc;
end;
$$;

-- Active ou prolonge une formule. Si l'abonnement est encore actif, les jours s'ajoutent à la date de fin.
create function public.admin_set_plan(p_user uuid, p_plan text, p_days integer)
returns public.profiles
language plpgsql security definer set search_path = ''
as $$
declare r public.profiles;
begin
  if not public.is_admin() then raise exception 'acces refuse' using errcode = '42501'; end if;
  if p_plan = 'aucune' then
    update public.profiles set plan = 'aucune', plan_expires_at = null where id = p_user returning * into r;
  else
    if p_plan not in ('pro','premium','vip') then raise exception 'formule inconnue'; end if;
    if p_days is null or p_days < 1 or p_days > 366 then raise exception 'duree invalide'; end if;
    update public.profiles
       set plan = p_plan,
           plan_expires_at = greatest(now(), coalesce(plan_expires_at, now())) + make_interval(days => p_days)
     where id = p_user returning * into r;
  end if;
  if r.id is null then raise exception 'membre introuvable'; end if;
  return r;
end;
$$;

revoke execute on function public.is_admin(), public.admin_list_members(), public.admin_set_plan(uuid, text, integer) from public, anon;
grant execute on function public.is_admin(), public.admin_list_members(), public.admin_set_plan(uuid, text, integer) to authenticated;
