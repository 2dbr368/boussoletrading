-- Résultats publiés : lisibles par tous, modifiables uniquement par un administrateur.
create table public.results (
  id bigint generated always as identity primary key,
  closed_on date not null default current_date,
  actif text not null check (char_length(actif) between 1 and 20),
  sens text not null check (sens in ('Achat','Vente')),
  entree text not null check (char_length(entree) <= 20),
  sl text not null check (char_length(sl) <= 20),
  sortie text not null check (char_length(sortie) <= 20),
  issue text not null check (issue in ('TP1','TP2','TP3','SL','Manuel')),
  res numeric(6,2) not null check (res between -100 and 100),
  pourquoi text check (char_length(pourquoi) <= 200),
  created_at timestamptz not null default now()
);
create index results_closed_on_idx on public.results (closed_on desc);

alter table public.results enable row level security;

create policy "Résultats visibles par tous" on public.results
  for select to anon, authenticated using (true);
create policy "Ajout par un admin" on public.results
  for insert to authenticated with check ((select public.is_admin()));
create policy "Modification par un admin" on public.results
  for update to authenticated using ((select public.is_admin())) with check ((select public.is_admin()));
create policy "Suppression par un admin" on public.results
  for delete to authenticated using ((select public.is_admin()));

revoke all on public.results from anon, authenticated;
grant select on public.results to anon, authenticated;
grant insert, update, delete on public.results to authenticated;
