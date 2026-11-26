"""Identificación por reglas (sin LLM) y verificación final en código.

`verify` se aplica SIEMPRE, venga la propuesta de las reglas o del agente:
descarta referencias que no existen y decide si la identidad está verificada.
Esa decisión tiene efectos (compartir datos de un siniestro, pagar a una
cuenta), así que nunca la toma el LLM.
"""

from ..domain.cases import Category, Email
from ..repository import InsuranceRepository
from .models import Identification
from .references import extract_references

# Categorías que hablan de un siniestro ya existente.
CLAIM_CATEGORIES = {Category.CLAIM_STATUS, Category.SEND_DOCUMENTS, Category.COMPLAINT}
# Gestiones que afectan al cliente en general (p. ej. su IBAN), no a una póliza concreta.
CUSTOMER_LEVEL = {Category.POLICY_ADMIN, Category.OTHER}


def verify(ident: Identification, email: Email, repo: InsuranceRepository) -> Identification:
    customer = repo.get_customer(ident.customer_id) if ident.customer_id else None
    policy = repo.get_policy(ident.policy_number) if ident.policy_number else None
    claim = repo.get_claim(ident.claim_number) if ident.claim_number else None

    # Referencias inventadas o mal escritas: fuera.
    out = ident.model_copy(update={
        "customer_id": customer.id if customer else None,
        "policy_number": policy.policy_number if policy else None,
        "claim_number": claim.claim_number if claim else None,
    })
    # Una póliza de otra persona no se asocia al caso; y si pregunta por el
    # siniestro de otra persona, el caso no trata sobre ninguna póliza suya.
    if customer and policy and policy.customer_id != customer.id:
        out.policy_number, policy = None, None
    if customer and claim and claim.customer_id != customer.id:
        out.policy_number, policy = None, None
    if policy:
        out.line = policy.line

    out.identity_verified = bool(
        customer
        and customer.email.lower() == email.sender.strip().lower()
        and (claim is None or claim.customer_id == customer.id)
    )
    return out


def identify_by_rules(email: Email, category: Category, line: str | None, repo: InsuranceRepository) -> Identification:
    refs = extract_references(f"{email.subject}\n{email.body}")
    customer = repo.find_customer_by_email(email.sender)

    policy = next((p for n in refs.policy_numbers if (p := repo.get_policy(n))), None)
    if not policy:
        policy = next((p for pl in refs.plates if (p := repo.find_policy_by_plate(pl))), None)
    claim = next((c for n in refs.claim_numbers if (c := repo.get_claim(n))), None)

    if customer is None:  # remitente desconocido: ¿da una referencia de algún cliente?
        owner_id = policy.customer_id if policy else claim.customer_id if claim else None
        customer = repo.get_customer(owner_id) if owner_id else None

    # Un siniestro nuevo no se asocia a uno antiguo aunque el email lo mencione de pasada.
    if category == Category.NEW_CLAIM:
        claim = None

    if customer and claim is None and category in CLAIM_CATEGORIES:
        claims = repo.claims_for_customer(customer.id)
        if line:
            claims = [c for c in claims if repo.get_policy(c.policy_number).line == line]
        if len(claims) == 1:
            claim = claims[0]

    if customer and policy is None:
        if claim and claim.customer_id == customer.id:
            policy = repo.get_policy(claim.policy_number)
        elif claim:
            pass  # pregunta por el siniestro de otra persona: no es sobre sus pólizas
        else:
            policies = repo.policies_for_customer(customer.id)
            if line:
                candidates = [p for p in policies if p.line == line]
            elif category not in CUSTOMER_LEVEL:
                candidates = policies
            else:
                candidates = []
            if len(candidates) == 1:
                policy = candidates[0]

    ident = Identification(
        customer_id=customer.id if customer else None,
        policy_number=policy.policy_number if policy else None,
        claim_number=claim.claim_number if claim else None,
        line=line,
        notes="reglas",
    )
    return verify(ident, email, repo)
