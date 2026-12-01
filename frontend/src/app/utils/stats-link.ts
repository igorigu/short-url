export function statsPageUrl(shortCode: string, statsKey: string): string {
  const params = new URLSearchParams({ key: statsKey });
  return `${window.location.origin}/stats/${encodeURIComponent(shortCode)}?${params}`;
}
