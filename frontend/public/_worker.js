const PLAN_PATH = '/api/routecast/plan'
const PLAN_UPSTREAM = `https://bakenz03.onrender.com${PLAN_PATH}`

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

    try {
      const upstream = await fetch(PLAN_UPSTREAM, {
        method: 'POST',
        headers,
        body: request.body,
        redirect: 'error',
      })
      return new Response(upstream.body, {
        status: upstream.status,
        headers: {
          'Content-Type': upstream.headers.get('Content-Type') || 'text/plain',
          'Cache-Control': 'no-store',
        },
      })
    } catch {
      return Response.json({ error: 'The RouteCast planning service could not be reached. Try again shortly.' }, {
        status: 502,
        headers: { 'Cache-Control': 'no-store' },
      })
    }
  },
}
