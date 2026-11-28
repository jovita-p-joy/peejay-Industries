let token = localStorage.getItem('pj_token') || ''
export const hasToken = () => !!token
export const setToken = t => {
  token = t
  t ? localStorage.setItem('pj_token', t) : localStorage.removeItem('pj_token')
}

async function req(method, path, body) {
  const r = await fetch('/api' + path, {
    method,
    headers: { 'Content-Type': 'application/json', ...(token ? { Authorization: 'Bearer ' + token } : {}) },
    body: body ? JSON.stringify(body) : undefined,
  })
  if (r.status === 401 && path !== '/login') { setToken(''); location.reload() }
  if (!r.ok) {
    const d = (await r.json().catch(() => ({}))).detail
    throw new Error(Array.isArray(d) ? d.map(x => x.msg).join(', ') : typeof d === 'string' ? d : 'Something went wrong')
  }
  return r.json()
}

export const api = {
  get: p => req('GET', p),
  post: (p, b) => req('POST', p, b),
  put: (p, b) => req('PUT', p, b),
  del: p => req('DELETE', p),
}
