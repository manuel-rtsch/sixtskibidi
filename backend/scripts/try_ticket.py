"""Liest ein Flugticket-Bild mit dem echten Modell und zeigt, was die App daraus macht.

    cd backend
    read -rs -p "Gateway-Key: " SIXT_LLM_API_KEY; export SIXT_LLM_API_KEY; echo
    LLM_PROVIDER=gateway LLM_MODEL=gpt-4.1-mini LLM_JSON_MODE=1 LLM_TEMPERATURE=0 \
        .venv/bin/python scripts/try_ticket.py scripts/sample-ticket.png

Ein Aufruf beim Gateway. Der Key bleibt in der Umgebung und wird nicht ausgegeben.
"""
from __future__ import annotations

import base64
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.api.locations import get_location_service  # noqa: E402
from app.llm.factory import get_llm  # noqa: E402
from app.schemas_concierge import TicketRequest  # noqa: E402
from app.services.ticket import TicketUnreadable, ticket_search  # noqa: E402

MIME = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".webp": "image/webp"}


def main() -> int:
    if len(sys.argv) != 2 or Path(sys.argv[1]).suffix.lower() not in MIME:
        print("Usage: try_ticket.py <ticket.png|jpg|webp>")
        return 2
    path = Path(sys.argv[1])
    llm = get_llm()
    if llm is None:
        print("No model configured. Set LLM_PROVIDER=gateway, LLM_MODEL and the key (see the top of this file).")
        return 1
    request = TicketRequest(image_base64=base64.b64encode(path.read_bytes()).decode(), mime_type=MIME[path.suffix.lower()])
    try:
        answer = ticket_search(llm, request, get_location_service())
    except TicketUnreadable as exc:
        print("UNREADABLE:", exc)
        return 1
    print("model:  ", answer.model)
    print("reply:  ", answer.reply)
    print("ticket: ", json.dumps(answer.ticket.model_dump(mode="json"), ensure_ascii=False))
    print("search: ", json.dumps(answer.search.model_dump(mode="json", exclude_none=True)))
    print("place:  ", answer.location.title if answer.location else None)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
