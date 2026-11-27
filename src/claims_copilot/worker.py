"""Worker: procesa los casos de la cola de uno en uno.

    python -m claims_copilot.worker            # se queda escuchando
    python -m claims_copilot.worker --once     # vacía la cola y termina

Va separado de la API para que una petición web nunca espere a un LLM, y procesa
de uno en uno con una pausa entre casos para respetar el límite de la capa
gratuita de Gemini (15 peticiones por minuto; un caso hace unas 6-8).
"""

from __future__ import annotations

import argparse
import logging
import sys
import time

from .config import get_settings
from .runtime import build_service

log = logging.getLogger("worker")


def run(service, delay_s: float, once: bool, idle_poll_s: float = 3.0) -> int:
    recovered = service.store.requeue_stuck()
    if recovered:
        log.warning("%d caso(s) interrumpidos vuelven a la cola", recovered)
    processed = 0
    while True:
        email = service.store.claim_next()
        if email is None:
            if once:
                return processed
            time.sleep(idle_poll_s)
            continue
        t0 = time.perf_counter()
        status = service.process(email)
        processed += 1
        log.info("%s -> %s (%.1f s) · %s", email.id, status, time.perf_counter() - t0, email.subject[:50])
        time.sleep(delay_s)


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s", datefmt="%H:%M:%S")
    ap = argparse.ArgumentParser()
    ap.add_argument("--once", action="store_true", help="vacía la cola y termina")
    ap.add_argument("--delay", type=float, default=get_settings().worker_delay_s)
    args = ap.parse_args()
    n = run(build_service(), args.delay, args.once)
    log.info("Fin: %d caso(s) procesados", n)


if __name__ == "__main__":
    main()
