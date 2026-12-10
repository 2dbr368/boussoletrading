import React from 'react';
import {
  AbsoluteFill,
  Audio,
  Easing,
  Sequence,
  interpolate,
  staticFile,
  spring,
  useCurrentFrame,
  useVideoConfig,
} from 'remotion';
import {C, dm, sora} from './theme';
import voice from './voice.json';

// ---------- Timeline (frames @ 30 fps), driven by the voice-over ----------
const FPS = 30;
const LEAD = 12; // voice starts 0.4 s into each scene
const TAIL = 24; // breathing room after the last sentence
type SceneId = keyof typeof voice;
const ORDER: SceneId[] = ['intro', 'fed', 'dxy', 'why', 'cpi', 'concl', 'outro'];
const EXTRA: Partial<Record<SceneId, number>> = {outro: 75}; // time to read the disclaimer

const S = (() => {
  const out = {} as Record<SceneId, {from: number; dur: number}>;
  let from = 0;
  for (const id of ORDER) {
    const dur = LEAD + Math.ceil(voice[id].duration * FPS) + TAIL + (EXTRA[id] ?? 0);
    out[id] = {from, dur};
    from += dur;
  }
  return out;
})();
export const TOTAL_FRAMES = S.outro.from + S.outro.dur;

/** Frame (relative to its scene) where sentence i of the scene starts. */
const at = (id: SceneId, i: number) => LEAD + Math.round(voice[id].starts[i] * FPS);

// ---------- Helpers ----------
const ease = Easing.bezier(0.22, 1, 0.36, 1);

const useEnter = (delay = 0) => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  return spring({frame: frame - delay, fps, config: {damping: 200}, durationInFrames: 24});
};

const Rise: React.FC<{delay?: number; children: React.ReactNode; style?: React.CSSProperties}> = ({
  delay = 0,
  children,
  style,
}) => {
  const p = useEnter(delay);
  return (
    <div style={{opacity: p, transform: `translateY(${(1 - p) * 40}px)`, ...style}}>{children}</div>
  );
};

/** Fades a whole scene in and out. */
const Scene: React.FC<{dur: number; children: React.ReactNode}> = ({dur, children}) => {
  const frame = useCurrentFrame();
  const opacity = interpolate(frame, [0, 12, dur - 12, dur], [0, 1, 1, 0], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });
  return (
    <AbsoluteFill style={{opacity, padding: '300px 80px 200px', display: 'flex', flexDirection: 'column'}}>
      {children}
    </AbsoluteFill>
  );
};

const Eyebrow: React.FC<{children: React.ReactNode; delay?: number}> = ({children, delay = 0}) => (
  <Rise delay={delay}>
    <div
      style={{
        fontFamily: dm,
        fontWeight: 700,
        letterSpacing: '0.14em',
        fontSize: 32,
        color: C.accent,
        marginBottom: 28,
      }}
    >
      {children}
    </div>
  </Rise>
);

const Title: React.FC<{children: React.ReactNode; delay?: number; size?: number}> = ({
  children,
  delay = 4,
  size = 76,
}) => (
  <Rise delay={delay}>
    <div style={{fontFamily: sora, fontWeight: 700, fontSize: size, lineHeight: 1.12, color: C.ink}}>
      {children}
    </div>
  </Rise>
);

const Card: React.FC<{children: React.ReactNode; style?: React.CSSProperties}> = ({children, style}) => (
  <div
    style={{
      background: C.card,
      border: `2px solid ${C.line}`,
      borderRadius: 28,
      padding: '36px 40px',
      ...style,
    }}
  >
    {children}
  </div>
);

const Source: React.FC<{children: React.ReactNode; delay?: number}> = ({children, delay = 0}) => (
  <Rise delay={delay} style={{marginTop: 'auto'}}>
    <div style={{fontFamily: dm, fontSize: 28, color: C.muted}}>Source : {children}</div>
  </Rise>
);

const Logo: React.FC<{size?: number}> = ({size = 56}) => (
  <svg width={size} height={size} viewBox="0 0 36 36">
    <circle cx="18" cy="18" r="15" fill="none" stroke={C.accent} strokeWidth="2" />
    <path d="M18 7l5 11-5 11-5-11z" fill={C.accent} />
  </svg>
);

const Count: React.FC<{to: number; decimals?: number; delay?: number; dur?: number; suffix?: string}> = ({
  to,
  decimals = 2,
  delay = 0,
  dur = 30,
  suffix = '',
}) => {
  const frame = useCurrentFrame();
  const v = interpolate(frame - delay, [0, dur], [0, to], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
    easing: ease,
  });
  return (
    <>
      {v.toFixed(decimals).replace('.', ',')}
      {suffix}
    </>
  );
};

// ---------- Persistent chrome ----------
const Header: React.FC = () => {
  const frame = useCurrentFrame();
  const progress = frame / TOTAL_FRAMES;
  const show = interpolate(frame, [S.intro.dur - 20, S.intro.dur], [0, 1], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });
  const hide = interpolate(frame, [S.outro.from, S.outro.from + 12], [1, 0], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });
  return (
    <AbsoluteFill style={{opacity: show * hide}}>
      <div
        style={{
          position: 'absolute',
          top: 110,
          left: 80,
          right: 80,
          display: 'flex',
          alignItems: 'center',
          gap: 20,
        }}
      >
        <Logo size={52} />
        <div style={{fontFamily: sora, fontWeight: 700, fontSize: 34, color: C.ink}}>Boussole Trading</div>
        <div style={{marginLeft: 'auto', fontFamily: dm, fontSize: 30, color: C.muted}}>Point marché · 10 déc.</div>
      </div>
      <div style={{position: 'absolute', top: 196, left: 80, right: 80, height: 6, borderRadius: 3, background: C.line}}>
        <div style={{width: `${progress * 100}%`, height: '100%', borderRadius: 3, background: C.accent}} />
      </div>
    </AbsoluteFill>
  );
};

const Background: React.FC = () => {
  const frame = useCurrentFrame();
  const drift = Math.sin(frame / 90) * 40;
  return (
    <AbsoluteFill style={{background: C.bg}}>
      <div
        style={{
          position: 'absolute',
          width: 1400,
          height: 1400,
          left: -300 + drift,
          top: -500,
          borderRadius: '50%',
          background: 'radial-gradient(circle, rgba(227,176,75,0.10) 0%, rgba(10,26,47,0) 60%)',
        }}
      />
      <div
        style={{
          position: 'absolute',
          width: 1400,
          height: 1400,
          right: -500 - drift,
          bottom: -500,
          borderRadius: '50%',
          background: 'radial-gradient(circle, rgba(76,130,195,0.12) 0%, rgba(10,26,47,0) 60%)',
        }}
      />
    </AbsoluteFill>
  );
};

// ---------- Scenes ----------
const Intro: React.FC = () => {
  const frame = useCurrentFrame();
  const usd = useEnter(at('intro', 1) + 6);
  const pulse = 1 + Math.sin(frame / 8) * 0.015;
  return (
    <Scene dur={S.intro.dur}>
      <div style={{flex: 1, display: 'flex', flexDirection: 'column', justifyContent: 'center'}}>
        <Rise>
          <div style={{display: 'flex', alignItems: 'center', gap: 20, marginBottom: 60}}>
            <Logo size={72} />
            <div style={{fontFamily: sora, fontWeight: 700, fontSize: 44, color: C.ink}}>Boussole Trading</div>
          </div>
        </Rise>
        <Eyebrow delay={6}>POINT MARCHÉ · JEUDI 10 DÉC.</Eyebrow>
        <Title delay={10} size={92}>
          Tout tourne autour du dollar
        </Title>
        <div
          style={{
            marginTop: 70,
            alignSelf: 'flex-start',
            opacity: usd,
            transform: `scale(${(0.8 + usd * 0.2) * pulse})`,
            transformOrigin: 'left center',
            fontFamily: sora,
            fontWeight: 700,
            fontSize: 210,
            lineHeight: 1,
            color: C.accent,
          }}
        >
          USD
        </div>
        <Rise delay={at('intro', 2)} style={{marginTop: 50}}>
          <div style={{fontFamily: dm, fontSize: 44, lineHeight: 1.4, color: C.muted}}>
            Toujours fort après la hausse de la Fed…
            <br />
            <span style={{color: C.ink, fontWeight: 700}}>mais une réaction moins nette que prévu.</span>
          </div>
        </Rise>
      </div>
    </Scene>
  );
};

const Fed: React.FC = () => {
  return (
    <Scene dur={S.fed.dur}>
      <Eyebrow>🇺🇸 USD · LA FED</Eyebrow>
      <Title>La Fed relève ses taux et en annonce d'autres</Title>

      <Rise delay={at('fed', 0) + 20} style={{marginTop: 60}}>
        <Card style={{display: 'flex', alignItems: 'center', gap: 40}}>
          <div style={{fontFamily: sora, fontWeight: 700, fontSize: 130, color: C.up, lineHeight: 1}}>
            +<Count to={0.25} delay={at('fed', 0) + 24} />
          </div>
          <div style={{fontFamily: dm, fontSize: 40, color: C.muted, lineHeight: 1.3}}>
            point de
            <br />
            hausse
          </div>
        </Card>
      </Rise>

      <Rise delay={at('fed', 1) + 6} style={{marginTop: 28}}>
        <Card>
          <div style={{fontFamily: dm, fontSize: 32, color: C.muted}}>Nouvelle fourchette</div>
          <div style={{fontFamily: sora, fontWeight: 700, fontSize: 84, color: C.ink, marginTop: 6}}>
            4,00 – 4,25 %
          </div>
        </Card>
      </Rise>

      <div style={{display: 'flex', gap: 28, marginTop: 28}}>
        <Rise delay={at('fed', 2) + 6} style={{flex: 1}}>
          <Card style={{height: '100%'}}>
            <div style={{fontFamily: sora, fontWeight: 700, fontSize: 64, color: C.accent}}>2ᵉ</div>
            <div style={{fontFamily: dm, fontSize: 32, color: C.muted, marginTop: 8}}>hausse de l'année</div>
          </Card>
        </Rise>
        <Rise delay={at('fed', 2) + 40} style={{flex: 1}}>
          <Card style={{height: '100%'}}>
            <div style={{fontFamily: sora, fontWeight: 700, fontSize: 64, color: C.accent}}>Unanime</div>
            <div style={{fontFamily: dm, fontSize: 32, color: C.muted, marginTop: 8}}>vote des dirigeants</div>
          </Card>
        </Rise>
      </div>

      <Rise delay={at('fed', 3)} style={{marginTop: 28}}>
        <Card style={{borderColor: C.accent}}>
          <div style={{fontFamily: dm, fontSize: 32, color: C.accent, fontWeight: 700, letterSpacing: '0.08em'}}>
            PROJECTIONS
          </div>
          <div style={{fontFamily: dm, fontSize: 44, color: C.ink, lineHeight: 1.35, marginTop: 10}}>
            Au moins <b>2 autres hausses en 2027</b> pour presque tous les dirigeants
          </div>
        </Card>
      </Rise>

      <Source delay={at('fed', 3) + 10}>Axios</Source>
    </Scene>
  );
};

// Illustrative DXY path: only 105,20 and 104,70 are levels from the script.
const PTS: [number, number][] = [
  [0.0, 104.98],
  [0.12, 104.95],
  [0.24, 105.0], // annonce
  [0.3, 105.18],
  [0.35, 105.27], // pic
  [0.43, 105.06],
  [0.54, 104.94],
  [0.64, 104.86], // clôture
  [0.76, 104.8],
  [0.88, 104.75],
  [1.0, 104.7], // jeudi matin
];

const DxyChart: React.FC<{reveal: number; frame: number}> = ({reveal, frame}) => {
  const W = 880;
  const H = 700;
  const pad = {l: 20, r: 20, t: 40, b: 70};
  const min = 104.55;
  const max = 105.4;
  const x = (t: number) => pad.l + t * (W - pad.l - pad.r);
  const y = (v: number) => pad.t + ((max - v) / (max - min)) * (H - pad.t - pad.b);
  const d = PTS.map(([t, v], i) => `${i ? 'L' : 'M'}${x(t)},${y(v)}`).join(' ');
  const area = `${d} L${x(1)},${H - pad.b} L${x(0)},${H - pad.b} Z`;

  const cutX = x(reveal);
  const pop = (t: number) =>
    interpolate(reveal, [t - 0.01, t + 0.06], [0, 1], {extrapolateLeft: 'clamp', extrapolateRight: 'clamp'});

  // Pick the colour from the current trend under the reveal head
  const headIdx = Math.max(1, PTS.findIndex(([t]) => t >= reveal));
  const rising = PTS[headIdx][1] >= PTS[headIdx - 1][1];
  const headColor = rising ? C.up : C.down;
  // Head y via linear interpolation
  const [t0, v0] = PTS[headIdx - 1];
  const [t1, v1] = PTS[headIdx];
  const headV = v0 + ((reveal - t0) / Math.max(0.0001, t1 - t0)) * (v1 - v0);

  const level = (v: number, label: string, color: string, appear: number, lx: number, below = false) => (
    <g opacity={appear}>
      <line x1={x(0)} x2={x(1)} y1={y(v)} y2={y(v)} stroke={color} strokeWidth={3} strokeDasharray="12 10" />
      <rect x={lx} y={below ? y(v) + 12 : y(v) - 58} width={150} height={46} rx={10} fill={color} />
      <text x={lx + 75} y={below ? y(v) + 46 : y(v) - 24} textAnchor="middle" fontFamily={sora} fontWeight={700} fontSize={30} fill={C.bg}>
        {label}
      </text>
    </g>
  );

  return (
    <svg width={W} height={H} viewBox={`0 0 ${W} ${H}`}>
      <defs>
        <clipPath id="reveal">
          <rect x={0} y={0} width={cutX} height={H} />
        </clipPath>
        <linearGradient id="fill" x1="0" x2="0" y1="0" y2="1">
          <stop offset="0%" stopColor={C.accent} stopOpacity={0.28} />
          <stop offset="100%" stopColor={C.accent} stopOpacity={0} />
        </linearGradient>
      </defs>

      {/* baseline */}
      <line x1={x(0)} x2={x(1)} y1={H - pad.b} y2={H - pad.b} stroke={C.line} strokeWidth={2} />

      {level(105.2, '105,20', C.up, pop(0.3), x(1) - 150)}
      {level(104.7, '104,70', C.down, pop(0.97), x(1) - 150, true)}

      {/* Fed announcement marker */}
      <g opacity={pop(0.24)}>
        <line x1={x(0.24)} x2={x(0.24)} y1={pad.t} y2={H - pad.b} stroke={C.muted} strokeWidth={2} strokeDasharray="4 8" />
        <text x={x(0.24)} y={H - pad.b + 44} textAnchor="middle" fontFamily={dm} fontSize={28} fill={C.muted}>
          Annonce Fed
        </text>
      </g>
      {/* Close marker */}
      <g opacity={pop(0.64)}>
        <line x1={x(0.64)} x2={x(0.64)} y1={pad.t} y2={H - pad.b} stroke={C.muted} strokeWidth={2} strokeDasharray="4 8" />
        <text x={x(0.64)} y={H - pad.b + 44} textAnchor="middle" fontFamily={dm} fontSize={28} fill={C.muted}>
          Clôture
        </text>
      </g>
      <g opacity={pop(0.97)}>
        <text x={x(1) - 4} y={H - pad.b + 44} textAnchor="end" fontFamily={dm} fontSize={28} fill={C.muted}>
          Jeudi matin
        </text>
      </g>

      <g clipPath="url(#reveal)">
        <path d={area} fill="url(#fill)" />
        <path d={d} fill="none" stroke={C.accent} strokeWidth={7} strokeLinejoin="round" strokeLinecap="round" />
      </g>

      {reveal > 0.005 && (
        <>
          <circle cx={cutX} cy={y(headV)} r={22 + Math.sin(frame / 4) * 4} fill={headColor} opacity={0.25} />
          <circle cx={cutX} cy={y(headV)} r={13} fill={headColor} />
        </>
      )}
    </svg>
  );
};

const Dxy: React.FC = () => {
  const frame = useCurrentFrame();
  // Draw the line in two beats: up move, then reversal.
  const a1 = at('dxy', 1);
  const a2 = at('dxy', 2);
  const a3 = at('dxy', 3);
  const reveal = interpolate(frame, [a1, a1 + 100, a2, a3 + 50], [0, 0.36, 0.36, 1], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
    easing: Easing.inOut(Easing.cubic),
  });
  const beat1 = interpolate(frame, [a1 + 60, a1 + 80, a2 - 15, a2], [0, 1, 1, 0], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });
  const beat2 = interpolate(frame, [a2 + 5, a2 + 25], [0, 1], {extrapolateLeft: 'clamp', extrapolateRight: 'clamp'});

  return (
    <Scene dur={S.dxy.dur}>
      <Eyebrow>DXY · INDICE DU DOLLAR</Eyebrow>
      <Title>Une réaction en deux temps</Title>

      <Rise delay={14} style={{marginTop: 40}}>
        <Card style={{padding: '30px 20px 20px'}}>
          <DxyChart reveal={reveal} frame={frame} />
        </Card>
      </Rise>

      <div style={{position: 'relative', height: 200, marginTop: 36}}>
        <div style={{position: 'absolute', inset: 0, opacity: beat1, transform: `translateY(${(1 - beat1) * 20}px)`}}>
          <Step n="1" color={C.up} text={<>Juste après l'annonce, le DXY passe <b>au-dessus de 105,20</b>.</>} />
        </div>
        <div style={{position: 'absolute', inset: 0, opacity: beat2, transform: `translateY(${(1 - beat2) * 20}px)`}}>
          <Step
            n="2"
            color={C.down}
            text={
              <>
                Puis il se retourne et <b>finit la journée en baisse</b>. Jeudi matin : <b>≈ 104,70</b>.
              </>
            }
          />
        </div>
      </div>

      <Rise delay={40} style={{marginTop: 'auto'}}>
        <div style={{fontFamily: dm, fontSize: 26, color: C.muted}}>
          Tracé illustratif · Sources : FXStreet, BabyPips
        </div>
      </Rise>
    </Scene>
  );
};

const Step: React.FC<{n: string; color: string; text: React.ReactNode}> = ({n, color, text}) => (
  <div style={{display: 'flex', gap: 28, alignItems: 'flex-start'}}>
    <div
      style={{
        flex: '0 0 auto',
        width: 76,
        height: 76,
        borderRadius: 38,
        background: color,
        color: C.bg,
        fontFamily: sora,
        fontWeight: 700,
        fontSize: 40,
        display: 'flex',
        alignItems: 'center',
        justifyContent: 'center',
      }}
    >
      {n}
    </div>
    <div style={{fontFamily: dm, fontSize: 44, lineHeight: 1.35, color: C.ink}}>{text}</div>
  </div>
);

const Why: React.FC = () => {
  const frame = useCurrentFrame();
  const fill = interpolate(frame, [at('why', 1), at('why', 1) + 60], [0, 100], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
    easing: ease,
  });
  return (
    <Scene dur={S.why.dur}>
      <div style={{flex: 1, display: 'flex', flexDirection: 'column', justifyContent: 'center'}}>
        <Eyebrow>POURQUOI ?</Eyebrow>
        <Title size={84}>La hausse de décembre était déjà dans les prix</Title>

        <Rise delay={at('why', 1) - 10} style={{marginTop: 70}}>
          <div style={{fontFamily: dm, fontSize: 34, color: C.muted, marginBottom: 18}}>
            Hausse anticipée par le marché
          </div>
          <div style={{height: 64, borderRadius: 32, background: C.line, overflow: 'hidden'}}>
            <div
              style={{
                width: `${fill}%`,
                height: '100%',
                background: C.accent,
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'flex-end',
                paddingRight: 28,
                fontFamily: sora,
                fontWeight: 700,
                fontSize: 34,
                color: C.bg,
              }}
            >
              {Math.round(fill)} %
            </div>
          </div>
        </Rise>

        <Rise delay={at('why', 2)} style={{marginTop: 70}}>
          <Card style={{borderColor: C.accent}}>
            <div style={{fontFamily: dm, fontSize: 46, lineHeight: 1.4, color: C.ink}}>
              Une décision <b style={{color: C.accent}}>déjà intégrée</b> fait peu bouger la devise.
            </div>
          </Card>
        </Rise>
      </div>
    </Scene>
  );
};

const CpiTile: React.FC<{
  label: string;
  value: number;
  prev: string;
  delay: number;
  tag: string;
  tagColor: string;
}> = ({label, value, prev, delay, tag, tagColor}) => {
  const frame = useCurrentFrame();
  const W = 840;
  const scaleMax = 4.5;
  const bar = interpolate(frame - delay - 10, [0, 40], [0, value / scaleMax], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
    easing: ease,
  });
  const target = (2 / scaleMax) * W;
  return (
    <Rise delay={delay}>
      <Card style={{marginTop: 28}}>
        <div style={{display: 'flex', justifyContent: 'space-between', alignItems: 'center'}}>
          <div style={{fontFamily: dm, fontSize: 34, color: C.muted}}>{label}</div>
          <div
            style={{
              fontFamily: dm,
              fontWeight: 700,
              fontSize: 26,
              color: tagColor,
              border: `2px solid ${tagColor}`,
              borderRadius: 20,
              padding: '4px 18px',
            }}
          >
            {tag}
          </div>
        </div>
        <div style={{display: 'flex', alignItems: 'baseline', gap: 24, marginTop: 6}}>
          <div style={{fontFamily: sora, fontWeight: 700, fontSize: 110, color: C.ink, lineHeight: 1.1}}>
            <Count to={value} decimals={1} delay={delay + 10} dur={40} suffix=" %" />
          </div>
          <div style={{fontFamily: dm, fontSize: 32, color: C.muted}}>avant : {prev}</div>
        </div>
        <div style={{position: 'relative', height: 30, marginTop: 20, width: W}}>
          <div style={{position: 'absolute', inset: 0, borderRadius: 15, background: C.line}} />
          <div
            style={{position: 'absolute', left: 0, top: 0, bottom: 0, width: bar * W, borderRadius: 15, background: C.accent}}
          />
          <div style={{position: 'absolute', left: target - 2, top: -12, bottom: -12, width: 4, background: C.ink}} />
        </div>
        <div style={{position: 'relative', height: 40, width: W}}>
          <div
            style={{
              position: 'absolute',
              left: target,
              transform: 'translateX(-50%)',
              top: 10,
              fontFamily: dm,
              fontSize: 26,
              color: C.ink,
              whiteSpace: 'nowrap',
            }}
          >
            Cible Fed 2 %
          </div>
        </div>
      </Card>
    </Rise>
  );
};

const Cpi: React.FC = () => (
  <Scene dur={S.cpi.dur}>
    <Eyebrow>CPI US · PUBLIÉ AUJOURD'HUI</Eyebrow>
    <Title>Une inflation conforme aux attentes</Title>

    <CpiTile label="Inflation sur un an" value={3.7} prev="3,7 %" delay={at('cpi', 0) + 40} tag="STABLE" tagColor={C.muted} />
    <CpiTile
      label="Inflation de base (hors énergie et alimentation)"
      value={2.9}
      prev="2,6 %"
      delay={at('cpi', 1)}
      tag="EN HAUSSE"
      tagColor={C.down}
    />

    <Rise delay={at('cpi', 2)} style={{marginTop: 36}}>
      <div style={{fontFamily: dm, fontSize: 44, lineHeight: 1.4, color: C.ink}}>
        L'inflation reste <b style={{color: C.accent}}>bien au-dessus de 2 %</b>.
      </div>
    </Rise>
  </Scene>
);

const Conclusion: React.FC = () => {
  const items = [
    {t: 'Inflation au-dessus de 2 %', c: C.ink},
    {t: 'La Fed peut continuer à monter ses taux', c: C.ink},
    {t: "Soutien pour l'USD", c: C.up},
  ];
  return (
    <Scene dur={S.concl.dur}>
      <div style={{flex: 1, display: 'flex', flexDirection: 'column', justifyContent: 'center'}}>
        <Eyebrow>À RETENIR</Eyebrow>
        {items.map((it, i) => (
          <React.Fragment key={it.t}>
            {i > 0 && (
              <Rise delay={at('concl', i + 1) - 8}>
                <div style={{fontFamily: sora, fontSize: 70, color: C.accent, textAlign: 'center', lineHeight: 1.2}}>↓</div>
              </Rise>
            )}
            <Rise delay={at('concl', i + 1)}>
              <Card style={i === 2 ? {borderColor: C.up, background: 'rgba(76,195,138,0.10)'} : undefined}>
                <div style={{fontFamily: sora, fontWeight: 700, fontSize: i === 2 ? 64 : 52, color: it.c, lineHeight: 1.2}}>
                  {it.t}
                </div>
              </Card>
            </Rise>
          </React.Fragment>
        ))}
      </div>
    </Scene>
  );
};

const Outro: React.FC = () => {
  const p = useEnter(0);
  return (
    <Scene dur={S.outro.dur}>
      <div style={{flex: 1, display: 'flex', flexDirection: 'column', alignItems: 'center', justifyContent: 'center'}}>
        <div style={{transform: `scale(${0.6 + p * 0.4}) rotate(${(1 - p) * -90}deg)`, opacity: p}}>
          <Logo size={220} />
        </div>
        <Rise delay={10} style={{marginTop: 50}}>
          <div style={{fontFamily: sora, fontWeight: 700, fontSize: 80, color: C.ink, textAlign: 'center'}}>
            Boussole Trading
          </div>
        </Rise>
        <Rise delay={at('outro', 1)} style={{marginTop: 20}}>
          <div style={{fontFamily: dm, fontSize: 40, color: C.muted, textAlign: 'center', lineHeight: 1.4}}>
            Un biais fondamental.
            <br />
            Une exécution technique.
          </div>
        </Rise>
      </div>
      <Rise delay={at('outro', 1) + 20}>
        <div style={{fontFamily: dm, fontSize: 26, color: C.muted, textAlign: 'center', lineHeight: 1.4}}>
          Information à but éducatif, pas un conseil en investissement.
          <br />
          Le trading comporte un risque de perte en capital.
        </div>
      </Rise>
    </Scene>
  );
};

// ---------- Sound ----------
// Sound-effect cues: [scene, frame within scene, file, volume]
const SFX: [SceneId, number, string, number][] = [
  ['intro', at('intro', 1) + 6, 'pop', 0.5],
  ['fed', at('fed', 0) + 20, 'pop', 0.45],
  ['fed', at('fed', 1) + 6, 'pop', 0.35],
  ['fed', at('fed', 2) + 6, 'pop', 0.35],
  ['fed', at('fed', 2) + 40, 'pop', 0.35],
  ['fed', at('fed', 3), 'pop', 0.45],
  ['why', at('why', 2), 'pop', 0.4],
  ['cpi', at('cpi', 0) + 40, 'pop', 0.4],
  ['cpi', at('cpi', 1), 'pop', 0.4],
  ['concl', at('concl', 1), 'pop', 0.4],
  ['concl', at('concl', 2), 'pop', 0.4],
  ['concl', at('concl', 3), 'pop', 0.55],
];

const Soundtrack: React.FC = () => {
  const outroVoiceEnd = S.outro.from + at('outro', 1) + Math.ceil((voice.outro.duration - voice.outro.starts[1]) * FPS);
  return (
    <>
      {/* Music bed: ducked under the voice, opens up on the intro and outro */}
      <Audio
        src={staticFile('audio/music.mp3')}
        volume={(f) =>
          interpolate(
            f,
            [0, LEAD, LEAD + 10, S.outro.from + at('outro', 0), outroVoiceEnd, outroVoiceEnd + 10],
            [0.35, 0.35, 0.13, 0.13, 0.13, 0.35],
            {extrapolateLeft: 'clamp', extrapolateRight: 'clamp'},
          )
        }
      />
      {ORDER.map((id) => (
        <Sequence key={id} from={S[id].from + LEAD} durationInFrames={S[id].dur - LEAD}>
          <Audio src={staticFile(`audio/vo_${id}.wav`)} />
        </Sequence>
      ))}
      {ORDER.slice(1).map((id) => (
        <Sequence key={`w-${id}`} from={S[id].from - 8} durationInFrames={24}>
          <Audio src={staticFile('audio/whoosh.wav')} volume={0.35} />
        </Sequence>
      ))}
      {SFX.map(([id, f, file, vol], i) => (
        <Sequence key={`s-${i}`} from={S[id].from + f} durationInFrames={10}>
          <Audio src={staticFile(`audio/${file}.wav`)} volume={vol} />
        </Sequence>
      ))}
    </>
  );
};

// ---------- Main ----------
export const FedDollar: React.FC = () => (
  <AbsoluteFill style={{background: C.bg}}>
    <Soundtrack />
    <Background />
    <Header />
    <Sequence from={S.intro.from} durationInFrames={S.intro.dur}>
      <Intro />
    </Sequence>
    <Sequence from={S.fed.from} durationInFrames={S.fed.dur}>
      <Fed />
    </Sequence>
    <Sequence from={S.dxy.from} durationInFrames={S.dxy.dur}>
      <Dxy />
    </Sequence>
    <Sequence from={S.why.from} durationInFrames={S.why.dur}>
      <Why />
    </Sequence>
    <Sequence from={S.cpi.from} durationInFrames={S.cpi.dur}>
      <Cpi />
    </Sequence>
    <Sequence from={S.concl.from} durationInFrames={S.concl.dur}>
      <Conclusion />
    </Sequence>
    <Sequence from={S.outro.from} durationInFrames={S.outro.dur}>
      <Outro />
    </Sequence>
  </AbsoluteFill>
);
