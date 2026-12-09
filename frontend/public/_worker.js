const PLAN_PATH = '/api/routecast/plan'
const PLAN_UPSTREAM = `https://bakenz03.onrender.com${PLAN_PATH}`
const MAX_BODY_BYTES = 1024 * 1024

export default {
  async fetch(request, env) {
    if (new URL(request.url).pathname !== PLAN_PATH) {
      return env.ASSETS.fetch(request)
    }

    if (request.method !== 'POST') {
      return Response.json({ error: 'Use POST to plan a route.' }, {
        status: 405,
        headers: { Allow: 'POST', 'Cache-Control': 'no-store' },
      })
    }

    const headers = new Headers()
    for (const name of ['content-type', 'x-app-id']) {
      const value = request.headers.get(name)
      if (value !== null) headers.set(name, value)
    }

    if (Number(request.headers.get('Content-Length')) > MAX_BODY_BYTES) {
      return Response.json({ error: 'The request is too large.' }, { status: 413 })
    }
    const body = await request.arrayBuffer()
    if (body.byteLength > MAX_BODY_BYTES) {
      return Response.json({ error: 'The request is too large.' }, { status: 413 })
    }

    try {
      const upstream = await fetch(PLAN_UPSTREAM, {
        method: 'POST',
        headers,
        body,
        redirect: 'manual',
      })
      if (upstream.status >= 300 && upstream.status < 400) {
        throw new Error('The planning service returned an unexpected redirect.')
      }
      return new Response(upstream.body, {
        status: upstream.status,
        headers: {
          'Content-Type': upstream.headers.get('Content-Type') || 'text/plain',
          'Cache-Control': 'no-store',
        },
      })
    } catch (error) {
      console.error('RouteCast upstream request failed', error)
      return Response.json({ error: 'The RouteCast planning service could not be reached. Try again shortly.' }, {
        status: 502,
        headers: { 'Cache-Control': 'no-store' },
      })
    }
  },
}
