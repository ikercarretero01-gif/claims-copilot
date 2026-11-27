# Panel del gestor

Interfaz en Next.js para revisar los casos que prepara el copiloto: bandeja, ficha del caso y decisión (aprobar, editar, rechazar o escalar).

El panel llama a `/api/...` y Next.js lo reenvía a la API de FastAPI (`API_URL`, por defecto `http://127.0.0.1:8000`), así el navegador solo habla con un origen.

```bash
npm install
npm run build && npm start     # http://localhost:3000 (más ligero que `npm run dev`)
```

La API debe estar arrancada: ver el README principal.
