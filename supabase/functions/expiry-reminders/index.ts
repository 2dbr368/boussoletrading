// Envoie un e-mail de rappel aux membres dont la formule expire dans les 3 jours.
// Lancée chaque jour par pg_cron. Idempotente : un seul rappel par date d'expiration.
// Déployée avec verify_jwt = true. Secret requis : BREVO_API_KEY.
import { createClient } from 'npm:@supabase/supabase-js@2'

const SENDER = { name: 'Boussole Trading', email: Deno.env.get('SENDER_EMAIL') ?? 'dabred368@gmail.com' }
const SITE = 'https://2dbr368.github.io/boussoletrading/'
const WA = '22667329472'
const NAMES: Record<string, string> = { pro: 'Pro', premium: 'Premium', vip: 'VIP' }

const esc = (s: string) => s.replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]!))

function email(name: string, plan: string, date: string, waLink: string) {
  const btn = (href: string, label: string, bg: string) =>
    `<a href="${esc(href)}" style="display:inline-block;background:${bg};color:#ffffff;text-decoration:none;font-weight:bold;border-radius:10px;padding:14px 22px;font-size:15px;margin:0 8px 8px 0">${label}</a>`
  return `<!doctype html><html lang="fr"><body style="margin:0;background:#F7F9FC;font-family:Arial,Helvetica,sans-serif;color:#334155">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background:#F7F9FC;padding:32px 12px"><tr><td align="center">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="max-width:520px;background:#ffffff;border:1px solid #E2E8F0;border-radius:14px">
<tr><td style="padding:28px 28px 0"><span style="display:inline-block;background:#1463F3;color:#fff;font-weight:bold;border-radius:8px;padding:6px 10px;font-size:14px">Boussole Trading</span></td></tr>
<tr><td style="padding:20px 28px 0"><h1 style="margin:0;font-size:22px;color:#0F172A">Votre formule ${esc(plan)} expire bientôt</h1>
<p style="margin:12px 0 0;font-size:15px;line-height:1.6">Bonjour${name ? ' ' + esc(name) : ''},<br>votre formule <b>${esc(plan)}</b> prend fin le <b>${esc(date)}</b>. Pour continuer à recevoir les signaux sans interruption, pensez à la renouveler.</p>
<p style="margin:12px 0 0;font-size:15px;line-height:1.6">Paiement par Orange Money ou Wave au +226 67 14 66 57, puis envoyez votre référence sur WhatsApp. Les jours renouvelés s'ajoutent à votre date de fin : vous ne perdez rien en renouvelant en avance.</p></td></tr>
<tr><td style="padding:24px 28px 0">${btn(waLink, 'Renouveler sur WhatsApp', '#1463F3')}${btn(SITE + 'espace.html', 'Mon espace', '#0F172A')}</td></tr>
<tr><td style="padding:16px 28px 28px;font-size:12px;color:#64748B;line-height:1.5">Le trading comporte un risque de perte en capital. Les signaux sont des scénarios d'analyse, pas des conseils financiers personnalisés.</td></tr>
</table></td></tr></table></body></html>`
}

Deno.serve(async () => {
  const apiKey = (Deno.env.get('BREVO_API_KEY') ?? '').trim()
  const db = createClient(Deno.env.get('SUPABASE_URL')!, Deno.env.get('SUPABASE_SERVICE_ROLE_KEY')!, { auth: { persistSession: false } })
  const { data: due, error } = await db.rpc('due_expiry_reminders')
  if (error) { console.error(error); return new Response(JSON.stringify({ error: error.message }), { status: 500 }) }

  let sent = 0, failed = 0
  for (const m of due ?? []) {
    const plan = NAMES[m.plan] ?? m.plan
    const date = new Date(m.plan_expires_at).toLocaleDateString('fr-FR', { day: 'numeric', month: 'long', year: 'numeric', timeZone: 'Africa/Ouagadougou' })
    const first = (m.full_name ?? '').split(' ')[0]
    const waText = encodeURIComponent(`Bonjour, je souhaite renouveler ma formule ${plan} (${m.email}).`)
    const res = await fetch('https://api.brevo.com/v3/smtp/email', {
      method: 'POST',
      headers: { 'api-key': apiKey, 'content-type': 'application/json', accept: 'application/json' },
      body: JSON.stringify({
        sender: SENDER, to: [{ email: m.email }],
        subject: `Votre formule ${plan} expire le ${date}`,
        htmlContent: email(first, plan, date, `https://wa.me/${WA}?text=${waText}`),
      }),
    })
    if (res.ok) {
      await db.rpc('mark_reminder_sent', { p_user: m.id, p_expires: m.plan_expires_at })
      sent++
    } else {
      console.error('Brevo', res.status, await res.text())
      failed++
    }
  }
  return new Response(JSON.stringify({ due: due?.length ?? 0, sent, failed }), { headers: { 'Content-Type': 'application/json' } })
})
