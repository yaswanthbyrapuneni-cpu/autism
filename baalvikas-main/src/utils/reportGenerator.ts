/**
 * Full Screening Report Generator
 *
 * Builds a complete HTML report (child details + scores + risk-based
 * recommendations) and opens it in a new window so the user can
 * Save as PDF via the browser's native print dialog.
 */

import type { ScreeningResult } from '@/types/frontend.types';

// Child info shape (mirrors what we pass from the UI)
export interface ReportChild {
  name?: string;
  age?: string;
  gender?: string;
  parentName?: string;
  parentPhone?: string;
  address?: string;
}

// Risk-level colours
const RISK_COLORS: Record<string, { bg: string; text: string; border: string }> = {
  low:    { bg: '#dcfce7', text: '#16a34a', border: '#86efac' },
  medium: { bg: '#fef3c7', text: '#d97706', border: '#fcd34d' },
  high:   { bg: '#fee2e2', text: '#dc2626', border: '#fca5a5' },
};

const RISK_LABELS: Record<string, string> = {
  low:    'తక్కువ ప్రమాదం',
  medium: 'మధ్యస్థ ప్రమాదం',
  high:   'ఎక్కువ ప్రమాదం',
};

// Telugu fallback recommendations per risk tier
const FALLBACK_RECS_TE: Record<string, { worker?: string; parent: string; doctor?: string }> = {
  low: {
    parent:
      'ప్రతిరోజూ పిల్లతో మాట్లాడండి. కథలు చెప్పండి, పాటలు పాడండి, చిన్న ఆటలు ఆడండి. పిల్లను ప్రశ్నలు అడిగి సమాధానం చెప్పేలా ప్రోత్సహించండి.',
  },
  medium: {
    worker:
      'పిల్లతో নিয়মితంగా పరస్పర చర్యలున్న ఆటలు చేయండి. పజిల్స్/మ్యాచింగ్ గేమ్స్ ఆడించండి, చిన్న వీడియోలు చూపించండి, సులభమైన ప్రశ్నలు అడగండి. పాల్గొనేలా ప్రోత్సహించండి.',
    parent:
      'రోజంతా పిల్లతో మాట్లాడండి. పుస్తకాలు చదవండి, కథలు చెప్పండి, పాటలు పాడండి. ప్రశ్నలు అడిగి సమాధానం చెప్పేలా ప్రోత్సహించండి.',
  },
  high: {
    worker:
      'తక్షణమే సమీపంలోని PHC వైద్యుడిని సంప్రదించండి. CDPO కు సమాచారం ఇవ్వండి. ఒక వారంలో ఇంటి సందర్శన ఏర్పాటు చేయండి. ప్రతి రెండు వారాలకు స్క్రీనింగ్ చేయండి.',
    parent:
      'పిల్ల అభివృద్ధి విషయంలో వీలైనంత త్వరగా వైద్యుడిని సంప్రదించండి. ముందస్తు సహాయం పిల్లకు ఎంతో ఉపయోగపడుతుంది. వైద్యుడి సూచనలు అన్నీ పాటించండి.',
    doctor:
      'స్క్రీనింగ్ ఫలితాల ఆధారంగా పిల్లలో మాట్లాడటం/శ్రద్ధ/వినికిడి సంబంధిత అభివృద్ధి ఆందోళనల సూచనలు కనిపిస్తున్నాయి. ఇది తుది నిర్ధారణ కాదు; దయచేసి పూర్తి క్లినికల్ మూల్యాంకనం చేయండి.',
  },
};

function isLikelyTelugu(text?: string): boolean {
  if (!text) return false;
  return /[\u0C00-\u0C7F]/.test(text);
}

function teluguFallbackSummary(): string {
  return 'కొన్ని అభివృద్ధి సూచికలు శ్రద్ధ మరియు అనుసరణ అవసరం చేస్తున్నాయి.';
}

// Score bar helper
function scoreBar(label: string, value: number): string {
  const pct = Math.min(value, 100);
  const color = pct > 70 ? '#16a34a' : pct > 35 ? '#f59e0b' : '#ef4444';
  return `
    <div style="margin-bottom:12px">
      <div style="display:flex;justify-content:space-between;font-size:13px;margin-bottom:4px">
        <span style="font-weight:600">${label}</span>
        <span style="font-weight:700;color:${color}">${pct}%</span>
      </div>
      <div style="background:#e5e7eb;border-radius:6px;height:10px;overflow:hidden">
        <div style="width:${pct}%;height:100%;background:${color};border-radius:6px;transition:width 0.3s"></div>
      </div>
    </div>`;
}

// Recommendation block helper (Telugu only)
function recBlock(title: string, teluguText: string, color: string): string {
  const inner = `
      <div style="background:#f8fafc;border:1px solid #e2e8f0;padding:12px 14px;border-radius:8px">
        <p style="margin:0;font-size:13px;line-height:1.6;color:#1e293b;direction:auto">${teluguText}</p>
      </div>`;

  return `
    <div style="margin-bottom:18px">
      <h4 style="margin:0 0 8px;font-size:14px;color:${color};display:flex;align-items:center;gap:6px">
        ${title}
      </h4>
      ${inner}
    </div>`;
}

// Main report builder
function buildHTML(child: ReportChild, result: ScreeningResult): string {
  const risk = result.riskLevel;
  const riskStyle = RISK_COLORS[risk] || RISK_COLORS.low;
  const fallback = FALLBACK_RECS_TE[risk] || FALLBACK_RECS_TE.low;

  // Child details rows
  const childRows = [
    ['విద్యార్థి పేరు',        child.name],
    ['వయస్సు',                child.age],
    ['లింగం',                 child.gender === 'M' ? 'అబ్బాయి' : child.gender === 'F' ? 'అమ్మాయి' : child.gender],
    ['తల్లి/తండ్రి పేరు',      child.parentName],
    ['తల్లి/తండ్రి ఫోన్',      child.parentPhone],
    ['చిరునామా',              child.address],
  ]
    .filter(([, v]) => v)
    .map(
      ([label, value]) =>
        `<tr><td style="padding:7px 12px;font-weight:600;color:#475569;width:140px;border-bottom:1px solid #f1f5f9">${label}</td>
              <td style="padding:7px 12px;color:#1e293b;border-bottom:1px solid #f1f5f9">${value}</td></tr>`
    )
    .join('');

  // Observation bullets
  const rawObservations = result.reasons || [];
  const observations =
    rawObservations.length === 0
      ? '<li style="font-size:13px;color:#64748b">ప్రత్యేక పరిశీలనలు నమోదు కాలేదు.</li>'
      : rawObservations
          .map(
            (r) =>
              `<li style="margin-bottom:6px;font-size:13px;color:#374151">${r}</li>`
          )
          .join('');

  // Recommendation sections (risk-aware)
  let recsHTML = '';
  if (risk === 'low') {
    // Low risk: parent only
    recsHTML = recBlock('తల్లిదండ్రుల కోసం సూచనలు', result.recommendationsParent || fallback.parent, '#16a34a');
  } else if (risk === 'medium') {
    // Medium: worker (activities) + parent
    recsHTML =
      recBlock('వర్కర్ కోసం సూచనలు', result.recommendationsWorker || fallback.worker!, '#d97706') +
      recBlock('తల్లిదండ్రుల కోసం సూచనలు', result.recommendationsParent || fallback.parent, '#d97706');
  } else {
    // High: urgent worker referral + parent + doctor note
    recsHTML =
      recBlock('వర్కర్ కోసం సూచనలు (అత్యవసరం)', result.recommendationsWorker || fallback.worker!, '#dc2626') +
      recBlock('తల్లిదండ్రుల కోసం సూచనలు', result.recommendationsParent || fallback.parent, '#dc2626') +
      recBlock('డాక్టర్ కోసం సూచన', result.recommendationsDoctor || fallback.doctor!, '#dc2626');
  }

  return `<!DOCTYPE html>
<html lang="te">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width,initial-scale=1" />
<title>Baal Vikas – పూర్తి స్క్రీనింగ్ నివేదిక</title>
<style>
  @media print {
    body { margin: 0; padding: 20px; }
    .no-print { display: none !important; }
  }
  body {
    font-family: 'Nirmala UI', 'Noto Sans Telugu', 'Tiro Telugu', 'Segoe UI', system-ui, sans-serif;
    background: #fff;
    color: #1e293b;
    max-width: 680px;
    margin: 0 auto;
    padding: 28px 24px;
  }
</style>
</head>
<body>

<!-- Print button (hidden when printing) -->
<div class="no-print" style="text-align:center;margin-bottom:20px">
  <button onclick="window.print()" style="background:#3b82f6;color:#fff;border:none;padding:10px 28px;border-radius:8px;font-size:15px;cursor:pointer;font-weight:600">
    PDF గా డౌన్‌లోడ్ / ప్రింట్ చేయండి
  </button>
</div>

<!-- Header -->
<div style="text-align:center;margin-bottom:24px;padding-bottom:18px;border-bottom:2px solid #e2e8f0">
  <h1 style="margin:0;font-size:22px;color:#1e40af">Baal Vikas</h1>
  <p style="margin:4px 0 0;font-size:13px;color:#64748b">శిశు అభివృద్ధి స్క్రీనింగ్ – పూర్తి నివేదిక</p>
</div>

<!-- Risk badge -->
<div style="text-align:center;margin-bottom:22px">
  <span style="display:inline-block;background:${riskStyle.bg};color:${riskStyle.text};border:1px solid ${riskStyle.border};padding:6px 20px;border-radius:20px;font-weight:700;font-size:15px">
    ${RISK_LABELS[risk] || risk}
  </span>
  <p style="margin:6px 0 0;font-size:13px;color:#64748b">మొత్తం స్కోర్: <strong style="font-size:16px">${result.score}/100</strong></p>
  ${result.predictionMethod ? `<p style="margin:2px 0 0;font-size:12px;color:#64748b">Prediction Method: ${result.predictionMethod === 'ML_MODEL' ? 'ML Model' : 'Rule Based'}</p>` : ''}
  <p style="margin:2px 0 0;font-size:12px;color:#94a3b8">స్క్రీనింగ్ తేదీ: ${result.date}</p>
</div>

<!-- 1. Child Details -->
<div style="margin-bottom:22px">
  <h3 style="margin:0 0 10px;font-size:15px;color:#1e40af;border-bottom:2px solid #dbeafe;padding-bottom:6px">విద్యార్థి వివరాలు</h3>
  ${childRows ? `<table style="width:100%;border-collapse:collapse;background:#f8fafc;border-radius:8px;overflow:hidden">${childRows}</table>` : '<p style="font-size:13px;color:#94a3b8">పిల్ల వివరాలు అందుబాటులో లేవు.</p>'}
</div>

<!-- 2. Screening Scores -->
<div style="margin-bottom:22px">
  <h3 style="margin:0 0 10px;font-size:15px;color:#1e40af;border-bottom:2px solid #dbeafe;padding-bottom:6px">వివరణాత్మక స్కోర్లు</h3>
  <div style="display:grid;grid-template-columns:1fr 1fr;gap:0 24px">
    ${scoreBar('దృశ్య ట్రాకింగ్',  result.details.visualTracking)}
    ${scoreBar('మోటర్ నైపుణ్యాలు',  result.details.motorSkills)}
    ${scoreBar('సామాజిక స్పందన',  result.details.socialResponse)}
    ${scoreBar('భాషా నైపుణ్యాలు',  result.details.languageSkills)}
  </div>
  <div style="display:grid;grid-template-columns:1fr 1fr 1fr;gap:0 16px;margin-top:10px;padding-top:10px;border-top:1px solid #e5e7eb">
    ${scoreBar('మాట్లాడటం',    result.speechScore  ?? result.score)}
    ${scoreBar('శ్రద్ధ',        result.attentionScore ?? result.score)}
    ${scoreBar('వినికిడి',      result.hearingScore  ?? result.score)}
    ${typeof result.expressionScore === 'number' ? scoreBar('వ్యక్తీకరణ', result.expressionScore) : ''}
  </div>
</div>

<!-- 3. Key Observations -->
<div style="margin-bottom:22px">
  <h3 style="margin:0 0 10px;font-size:15px;color:#1e40af;border-bottom:2px solid #dbeafe;padding-bottom:6px">ప్రధాన పరిశీలనలు</h3>
  <ul style="margin:0;padding-left:20px">${observations}</ul>
</div>

<!-- 4. Summary -->
${result.summary ? `
<div style="margin-bottom:22px">
  <h3 style="margin:0 0 10px;font-size:15px;color:#1e40af;border-bottom:2px solid #dbeafe;padding-bottom:6px">సారాంశం</h3>
  <p style="margin:0;font-size:13px;line-height:1.6;color:#374151;direction:auto">${isLikelyTelugu(result.summary) ? result.summary : teluguFallbackSummary()}</p>
</div>` : ''}

<!-- 5. Recommendations -->
<div style="margin-bottom:22px">
  <h3 style="margin:0 0 12px;font-size:15px;color:#1e40af;border-bottom:2px solid #dbeafe;padding-bottom:6px">సూచనలు</h3>
  ${recsHTML}
</div>

<!-- 6. Location & Session -->
<div style="display:grid;grid-template-columns:1fr 1fr;gap:16px;margin-bottom:18px">
  ${result.location ? `
  <div style="background:#f8fafc;border:1px solid #e2e8f0;border-radius:8px;padding:12px">
    <p style="margin:0 0 4px;font-size:11px;font-weight:600;color:#64748b;text-transform:uppercase">స్క్రీనింగ్ స్థలం</p>
    <p style="margin:0;font-size:13px;color:#374151">${result.location}</p>
  </div>` : ''}
  <div style="background:#f8fafc;border:1px solid #e2e8f0;border-radius:8px;padding:12px">
    <p style="margin:0 0 4px;font-size:11px;font-weight:600;color:#64748b;text-transform:uppercase">సెషన్ ID</p>
    <p style="margin:0;font-size:11px;color:#64748b;word-break:break-all">${result.id}</p>
  </div>
</div>

<!-- Footer -->
<div style="text-align:center;padding-top:16px;border-top:1px solid #e2e8f0">
  <p style="margin:0;font-size:11px;color:#94a3b8">Baal Vikas · ఆంగన్వాడీ స్క్రీనింగ్ సిస్టమ్ · ఆంధ్రప్రదేశ్</p>
  <p style="margin:4px 0 0;font-size:10px;color:#cbd5e1">ఈ నివేదిక అనుసరణ కోసం మాత్రమే. ఇది వైద్య నిర్ధారణ కాదు.</p>
</div>

</body>
</html>`;
}

/**
 * Open a full screening report in a new window and trigger the print dialog.
 * The user can choose "Save as PDF" from the print dialog.
 */
export function downloadFullReport(child: ReportChild, result: ScreeningResult): void {
  const html  = buildHTML(child, result);
  const blob  = new Blob([html], { type: 'text/html;charset=utf-8' });
  const url   = URL.createObjectURL(blob);
  const win   = window.open(url, '_blank');

  if (win) {
    win.onload = () => {
      // Small delay so the page renders before print fires
      setTimeout(() => {
        try { win.print(); } catch (_) { /* user may have blocked */ }
        // Clean up the object-URL after a tick
        setTimeout(() => URL.revokeObjectURL(url), 2000);
      }, 600);
    };
  }
}
