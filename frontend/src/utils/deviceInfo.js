/** Leitet aus dem User-Agent eine kurze Gerätebezeichnung samt Icon ab. */
export function deviceInfo(ua) {
  const agent = ua || '';
  let browser = 'Unbekannter Browser';
  if (/edg/i.test(agent)) browser = 'Edge';
  else if (/opr|opera/i.test(agent)) browser = 'Opera';
  else if (/chrome|crios/i.test(agent)) browser = 'Chrome';
  else if (/firefox|fxios/i.test(agent)) browser = 'Firefox';
  else if (/safari/i.test(agent)) browser = 'Safari';

  let os = '';
  if (/windows/i.test(agent)) os = 'Windows';
  else if (/iphone|ipad|ipod/i.test(agent)) os = 'iOS';
  else if (/mac os x|macintosh/i.test(agent)) os = 'macOS';
  else if (/android/i.test(agent)) os = 'Android';
  else if (/linux/i.test(agent)) os = 'Linux';

  const isMobile = /mobile|iphone|android/i.test(agent);
  const icon = /ipad|tablet/i.test(agent)
    ? 'mdi-tablet'
    : isMobile
      ? 'mdi-cellphone'
      : 'mdi-monitor';

  return { label: os ? `${browser} · ${os}` : browser, icon };
}
