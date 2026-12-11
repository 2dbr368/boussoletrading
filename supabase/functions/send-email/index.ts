// Hook « Send Email » de Supabase Auth : envoie les e-mails via l'API de Brevo, en français.
// Secrets requis : BREVO_API_KEY (xkeysib-...), SEND_EMAIL_HOOK_SECRET (v1,whsec_...).
// Déployée avec verify_jwt = false : la signature du webhook est vérifiée dans le code.
import { Webhook } from 'https://esm.sh/standardwebhooks@1.0.0'

const SENDER = { name: 'Boussole Trading', email: Deno.env.get('SENDER_EMAIL') ?? 'dabred368@gmail.com' }
const SITE = 'https://2dbr368.github.io/boussoletrading/'

const esc = (s: string) => s.replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]!))

function layout(title: string, intro: string, cta?: { href: string; label: string }, code?: string) {
  return `<!doctype html><html lang="fr"><body style="margin:0;background:#F7F9FC;font-family:Arial,Helvetica,sans-serif;color:#334155">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background:#F7F9FC;padding:32px 12px"><tr><td align="center">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="max-width:520px;background:#ffffff;border:1px solid #E2E8F0;border-radius:14px">
<tr><td style="padding:28px 28px 0"><span style="display:inline-block;background:#1463F3;color:#fff;font-weight:bold;border-radius:8px;padding:6px 10px;font-size:14px">Boussole Trading</span></td></tr>
<tr><td style="padding:20px 28px 0"><h1 style="margin:0;font-size:22px;color:#0F172A">${title}</h1>
<p style="margin:12px 0 0;font-size:15px;line-height:1.6">${intro}</p></td></tr>
${cta ? `<tr><td style="padding:24px 28px 0"><a href="${esc(cta.href)}" style="display:inline-block;background:#1463F3;color:#ffffff;text-decoration:none;font-weight:bold;border-radius:10px;padding:14px 24px;font-size:15px">${cta.label}</a>
<p style="margin:16px 0 0;font-size:12px;color:#64748B;word-break:break-all">Si le bouton ne marche pas, copiez ce lien :<br>${esc(cta.href)}</p></td></tr>` : ''}
${code ? `<tr><td style="padding:24px 28px 0"><div style="font-size:28px;letter-spacing:6px;font-weight:bold;color:#0F172A;background:#EEF4FF;border-radius:10px;padding:14px;text-align:center">${esc(code)}</div></td></tr>` : ''}
<tr><td style="padding:24px 28px 28px;font-size:12px;color:#64748B;line-height:1.5">Si vous n'êtes pas à l'origine de cette demande, ignorez simplement cet e-mail.<br>Le trading comporte un risque de perte en capital.</td></tr>
</table></td></tr></table></body></html>`
}

Deno.serve(async (req) => {
  if (req.method !== 'POST') return new Response('not allowed', { status: 405 })
  const payload = await req.text()
  try {
    const rawSecret = (Deno.env.get('SEND_EMAIL_HOOK_SECRET') ?? '').trim()
    const apiKey = (Deno.env.get('BREVO_API_KEY') ?? '').trim()
    const missing = [!apiKey && 'BREVO_API_KEY', !rawSecret && 'SEND_EMAIL_HOOK_SECRET'].filter(Boolean)
    if (missing.length) throw new Error('secret(s) manquant(s) : ' + missing.join(', '))
    const { user, email_data } = new Webhook(rawSecret.replace('v1,whsec_', '')).verify(payload, Object.fromEntries(req.headers)) as {
      user: { email: string; new_email?: string }
      email_data: { token: string; token_hash: string; redirect_to: string; email_action_type: string; site_url: string; token_hash_new?: string }
    }
    const type = email_data.email_action_type
    const redirect = email_data.redirect_to || SITE
    const link = (hash: string, t = type) =>
      `${Deno.env.get('SUPABASE_URL')}/auth/v1/verify?token=${encodeURIComponent(hash)}&type=${encodeURIComponent(t)}&redirect_to=${encodeURIComponent(redirect)}`

    let to = user.email, subject: string, html: string
    switch (type) {
      case 'signup':
        subject = 'Confirmez votre compte Boussole Trading'
        html = layout('Bienvenue !', 'Merci pour votre inscription. Confirmez votre adresse e-mail pour accéder à votre espace membre.', { href: link(email_data.token_hash), label: 'Confirmer mon e-mail' })
        break
      case 'recovery':
        subject = 'Réinitialisez votre mot de passe'
        html = layout('Nouveau mot de passe', 'Vous avez demandé à changer votre mot de passe. Cliquez sur le bouton pour en choisir un nouveau.', { href: link(email_data.token_hash), label: 'Choisir un mot de passe' })
        break
      case 'magiclink':
        subject = 'Votre lien de connexion'
        html = layout('Connexion', 'Cliquez sur le bouton pour vous connecter à votre espace membre.', { href: link(email_data.token_hash), label: 'Me connecter' })
        break
      case 'invite':
        subject = 'Vous êtes invité sur Boussole Trading'
        html = layout('Invitation', 'Vous avez été invité à rejoindre Boussole Trading. Cliquez sur le bouton pour activer votre compte.', { href: link(email_data.token_hash), label: 'Accepter l\'invitation' })
        break
      case 'email_change':
        to = user.new_email || user.email
        subject = 'Confirmez votre nouvelle adresse e-mail'
        html = layout('Changement d\'adresse', 'Confirmez cette adresse comme nouvel e-mail de votre compte.', { href: link(email_data.token_hash_new || email_data.token_hash), label: 'Confirmer' })
        break
      default:
        subject = 'Votre code de vérification'
        html = layout('Code de vérification', 'Voici votre code :', undefined, email_data.token)
    }

    const res = await fetch('https://api.brevo.com/v3/smtp/email', {
      method: 'POST',
      headers: { 'api-key': apiKey, 'content-type': 'application/json', accept: 'application/json' },
      body: JSON.stringify({ sender: SENDER, to: [{ email: to }], subject, htmlContent: html }),
    })
    if (!res.ok) throw new Error(`Brevo ${res.status}: ${await res.text()}`)
  } catch (e) {
    console.error(e)
    return new Response(JSON.stringify({ error: { http_code: 500, message: String((e as Error).message ?? e) } }), {
      status: 500, headers: { 'Content-Type': 'application/json' },
    })
  }
  return new Response('{}', { status: 200, headers: { 'Content-Type': 'application/json' } })
})
