export function domainOf(url: string): string {
  try {
    return new URL(url).hostname.replace(/^www\./, '');
  } catch {
    return url;
  }
}

export function withoutProtocol(url: string): string {
  return url.replace(/^https?:\/\//, '');
}

const AVATAR_COLORS = [
  ['#dbeafe', '#1d4ed8'],
  ['#dcfce7', '#15803d'],
  ['#fae8ff', '#a21caf'],
  ['#ffedd5', '#c2410c'],
  ['#e0f2fe', '#0369a1'],
  ['#fef9c3', '#a16207'],
];

export function avatarColors(domain: string): { bg: string; fg: string } {
  let hash = 0;
  for (const ch of domain) {
    hash = (hash * 31 + ch.charCodeAt(0)) >>> 0;
  }
  const [bg, fg] = AVATAR_COLORS[hash % AVATAR_COLORS.length];
  return { bg, fg };
}
