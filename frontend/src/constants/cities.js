export const CITIES = {
  dehradun: {
    name: 'Dehradun',
    prefix: '248',
    lat: 30.3165,
    lng: 78.0322,
  },
  chandigarh: {
    name: 'Chandigarh',
    prefix: '160',
    lat: 30.7333,
    lng: 76.7794,
  },
  bangalore: {
    name: 'Bangalore',
    prefix: '560',
    lat: 12.9716,
    lng: 77.5946,
  },
}

export const GEOFENCE_ERROR =
  'DabbaDrop is currently live only in Dehradun, Chandigarh & Bangalore'

export function isValidGeoPincode(pin) {
  return /^(248|160|560)\d{3}$/.test(String(pin || '').trim())
}

export function formatCountdown(ms) {
  if (ms <= 0) return '00:00:00'
  const s = Math.floor(ms / 1000)
  const hh = String(Math.floor(s / 3600)).padStart(2, '0')
  const mm = String(Math.floor((s % 3600) / 60)).padStart(2, '0')
  const ss = String(s % 60).padStart(2, '0')
  return `${hh}:${mm}:${ss}`
}
