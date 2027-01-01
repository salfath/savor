export function extractOrderToken(raw: string, origin = 'https://savor.local'): string | null {
  const value = raw.trim()
  if (!value) return null
  try {
    const url = new URL(value, origin)
    const token = url.searchParams.get('t')
    if (token) return token
  } catch {
    // Not a URL — fall through and treat the payload as a raw token.
  }
  if (/^[A-Za-z0-9_-]+$/.test(value)) return value
  return null
}
