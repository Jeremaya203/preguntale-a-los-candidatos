import { NextRequest } from 'next/server';
const BACKEND_URL = process.env.BACKEND_URL || 'http://localhost:8000';
export const runtime = 'nodejs';
export const maxDuration = 60;
export async function POST(req: NextRequest) {
  const body = await req.json();
  try {
    const response = await fetch(`${BACKEND_URL}/api/viabilidad`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        // Secreto compartido: solo nuestro proxy puede llamar al backend público.
        ...(process.env.BACKEND_SHARED_SECRET
          ? { 'X-Internal-Secret': process.env.BACKEND_SHARED_SECRET }
          : {}),
      },
      body: JSON.stringify(body),
    });
    if (!response.ok) {
      console.error('viabilidad backend error:', response.status, await response.text());
      return new Response(JSON.stringify({ error: 'No se pudo procesar el análisis de viabilidad.' }), {
        status: response.status,
        headers: { 'Content-Type': 'application/json' },
      });
    }
    // El backend responde un JSON (AnalisisViabilidad); lo pasamos tal cual.
    return new Response(response.body, {
      headers: { 'Content-Type': 'application/json; charset=utf-8' },
    });
  } catch (e) {
    console.error('viabilidad proxy error:', e instanceof Error ? e.message : String(e));
    return new Response(JSON.stringify({ error: 'No se pudo conectar con el servidor.' }), {
      status: 502,
      headers: { 'Content-Type': 'application/json' },
    });
  }
}
